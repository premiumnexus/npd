from django import forms
from django.contrib.auth.models import User
from django.test import TestCase, TransactionTestCase
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.urls import reverse

from .gate0 import Gate0Form, initial_brief, save_brief
from .models import Food, Supplier, Gate0Producer
from .tests import valid_gate0


class Gate0ProducerTests(TestCase):
    def setUp(self):
        self.user=User.objects.create_user('producer-editor')
        self.food=Food.objects.create(name='Producer test',owner=self.user)
        self.supplier=Supplier.objects.create(name='Other manufacturer')
        self.client.force_login(self.user)

    def test_multi_select_saves_reloads_and_keeps_required_behavior(self):
        values=['central_foods','supplier:%s'%self.supplier.pk]
        form=Gate0Form({**valid_gate0(),'producer':values},food=self.food,submission=True)
        self.assertTrue(form.is_valid(),form.errors)
        self.assertIsInstance(form.fields['producer'],forms.MultipleChoiceField)
        self.assertTrue(form.fields['producer'].widget.attrs['data-multiselect'])
        save_brief(self.food,form.cleaned_data)
        self.assertEqual(initial_brief(self.food)['producer'],values)
        self.assertEqual(list(Gate0Producer.objects.filter(gate_id=self.food.pk).values_list('value',flat=True)),values)
        self.assertEqual(Gate0Form(initial=initial_brief(self.food),food=self.food)['producer'].value(),values)
        form=Gate0Form({**valid_gate0(),'producer':[]},food=self.food,submission=True)
        self.assertFalse(form.is_valid())
        self.assertIn('producer',form.errors)
        self.assertTrue(Gate0Form({'producer':[]},food=self.food).is_valid())

    def test_added_option_can_be_selected_together_with_existing_options(self):
        response=self.client.post(reverse('add_dropdown_option'),
            {'stage':'gate0','field':'producer','scope':'','food':self.food.pk,'label':'New manufacturer'},
            content_type='application/json')
        self.assertEqual(response.status_code,201)
        values=['central_foods',response.json()['value']]
        form=Gate0Form({'producer':values},food=self.food)
        self.assertTrue(form.is_valid(),form.errors)
        self.assertIn('+ Нэмэх',str(form['producer']))
        save_brief(self.food,form.cleaned_data)
        self.assertEqual(initial_brief(self.food)['producer'],values)

    def test_legacy_single_value_is_saved_as_one_selection(self):
        form=Gate0Form({'producer':'central_foods'},food=self.food)
        self.assertTrue(form.is_valid(),form.errors)
        self.assertEqual(form.cleaned_data['producer'],['central_foods'])
        save_brief(self.food,{'producer':'central_foods'})
        self.assertEqual(initial_brief(self.food)['producer'],['central_foods'])


class Gate0ProducerMigrationTests(TransactionTestCase):
    def test_existing_manufacturer_becomes_first_selection(self):
        user=User.objects.create_user('legacy-producer')
        food=Food.objects.create(name='Legacy producer',owner=user)
        old=[('development','0029_analog_apsd_text')]
        current=[('development','0031_gate1_food_safety')]
        executor=MigrationExecutor(connection)
        try:
            executor.migrate(old)
            registry=executor.loader.project_state(old).apps
            registry.get_model('development','Gate0').objects.update_or_create(development_id=food.pk,defaults={'producer':'central_foods'})
        finally:
            MigrationExecutor(connection).migrate(current)
        self.assertEqual(initial_brief(food)['producer'],['central_foods'])
