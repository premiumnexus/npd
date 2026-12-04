from importlib import import_module
from types import SimpleNamespace

from django.apps import apps
from django.contrib.auth.models import User
from django.db import connection
from django.test import TestCase

from .gate0 import save_brief as save_gate0
from .gate1 import initial_brief, Gate1Form, save_brief
from .models import Food, Gate1, SharedDropdownOption


class Gate1SafetyMigrationTests(TestCase):
    def test_existing_safety_values_and_added_choices_move_to_gate1(self):
        food=Food.objects.create(name='Moved safety',owner=User.objects.create_user('safety-migration'))
        save_gate0(food,{'shelf_life_days':2,'technical_risk_measure':'Check temperature',
                        'first_food_safety_risk':['milk','Custom allergen'],'high_risk_inputs':['rice']})
        Gate1.objects.create(development=food,qa_requirements_issued='yes')
        SharedDropdownOption.objects.create(stage='gate0',field='first_food_safety_risk',
            label='Custom allergen',label_key='custom-allergen')
        migration=import_module('development.migrations.0031_gate1_food_safety')
        migration.move_safety(apps,SimpleNamespace(connection=connection))
        saved=initial_brief(food)
        self.assertEqual(saved['shelf_life_hours'],48)
        self.assertEqual(saved['technical_risk_measure'],'Check temperature')
        self.assertEqual(saved['first_food_safety_risk'],['milk','Custom allergen'])
        self.assertEqual(saved['high_risk_inputs'],['rice'])
        self.assertEqual(saved['qa_requirements_issued'],'yes')
        form=Gate1Form(initial=saved,food=food)
        self.assertEqual(form['first_food_safety_risk'].value(),['milk','Custom allergen'])
        self.assertIn(('Custom allergen','Custom allergen'),form.fields['first_food_safety_risk'].choices)
        save_brief(food,{'shelf_life_hours':36,'first_food_safety_risk':['milk'],'high_risk_inputs':['rice']})
        self.assertEqual(initial_brief(food)['shelf_life_hours'],36)
        save_gate0(food,{'product_name':'Renamed'})
        self.assertEqual(initial_brief(food)['shelf_life_hours'],36)
