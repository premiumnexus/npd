from importlib import import_module
from types import SimpleNamespace

from django.apps import apps
from django.contrib.auth.models import User
from django.db import connection
from django.test import TestCase

from .gate0 import Gate0Form,initial_brief,save_brief
from .models import Food,Gate0
from .tests import valid_gate0


class Gate0SafetyTests(TestCase):
    def setUp(self):
        self.user=User.objects.create_superuser('safety-editor')
        self.client.force_login(self.user)
        self.food=Food.objects.create(name='Safety example',owner=self.user)

    def test_safety_section_and_fields_are_removed_from_gate0(self):
        for url in ['/food/new/','/food/%s/'%self.food.pk]:
            html=self.client.get(url).content.decode()
            self.assertNotIn('gate0-safety',html)
            for key in ('first_food_safety_risk','high_risk_inputs','shelf_life_hours','technical_risk_measure'):
                self.assertNotIn('name="%s"'%key,html)
                self.assertNotIn(key,Gate0Form().fields)

    def test_gate0_submission_no_longer_requires_safety_selections(self):
        payload=valid_gate0()
        payload.pop('first_food_safety_risk')
        payload.pop('high_risk_inputs')
        form=Gate0Form(payload,submission=True)
        self.assertTrue(form.is_valid(),form.errors)
        save_brief(self.food,form.cleaned_data)
        self.client.post('/food/%s/'%self.food.pk,{'action':'submit'})
        self.food.refresh_from_db()
        self.assertEqual(self.food.review_status,'manager')

    def test_existing_day_values_convert_to_hours_without_overwriting_explicit_hours(self):
        save_brief(self.food,{'shelf_life_days':2})
        self.assertEqual(initial_brief(self.food)['shelf_life_hours'],48)
        other=Food.objects.create(name='Hours already entered',owner=self.user)
        save_brief(other,{'shelf_life_days':3,'shelf_life_hours':36})
        migration=import_module('development.migrations.0005_shelf_life_hours')
        migration.copy_shelf_life_hours(apps,SimpleNamespace(connection=connection))
        self.assertEqual(Gate0.objects.get(development=self.food).shelf_life_hours,48)
        self.assertEqual(Gate0.objects.get(development=other).shelf_life_hours,36)
