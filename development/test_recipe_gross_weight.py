from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase

from .forms import Gate1LineForm
from .gate1_typed import cost_comparison
from .gate2_typed import derived_values
from .models import Food, Ingredient, RecipeLine, Supplier


class RecipeGrossWeightTests(TestCase):
    def setUp(self):
        self.user=User.objects.create_superuser('gross-weight-editor')
        self.client.force_login(self.user)
        self.food=Food.objects.create(name='Gross weight recipe',owner=self.user,stage='gate1',packaging=100,label_price=25)
        self.ingredient=Ingredient.objects.create(name='Ingredient',supplier=Supplier.objects.create(name='Supplier'),unit='kg',price=16000)
        self.line=RecipeLine.objects.create(food=self.food,ingredient=self.ingredient,quantity=Decimal('.120'),yield_factor=Decimal('.7'),unit_price=16000)
        self.url='/food/%s/'%self.food.pk

    def test_legacy_yield_is_ignored_by_cost_cogs_api_and_export(self):
        self.assertEqual(self.line.cost,Decimal('1920'))
        self.assertEqual(self.line.gross_grams,120)
        self.assertEqual(self.food.unit_cost,Decimal('2045'))
        self.assertEqual(cost_comparison(self.food,None)['estimated_cogs_vs_limit'],Decimal('2045'))
        self.assertEqual(derived_values(self.food,None,None)['final_cogs_invoice_price'],Decimal('2045'))
        self.assertEqual(self.client.get('/api/foods/%s/cost/'%self.food.pk).json()['unit_cost'],'2045.00')
        self.assertIn('1920',self.client.get(self.url+'?export=csv').content.decode())
        self.assertNotIn('yield_factor',Gate1LineForm().fields)

    def test_gate1_and_gate2_show_gross_weight_and_save_without_yield(self):
        for stage in ('gate1','gate2'):
            self.food.stage=stage;self.food.save()
            page=self.client.get(self.url)
            self.assertContains(page,'Бохир жин (г)')
            self.assertNotContains(page,'Цэвэр жин')
            self.assertNotContains(page,'name="yield_factor"')
            self.assertNotContains(page,'Гарц (0.01–1.00)')
            response=self.client.post(self.url,{'action':stage+'_line_update','line':self.line.pk,
                'ingredient':self.ingredient.pk,'gross_grams':'200','unit_price':'16000','yield_factor':'0'})
            self.assertEqual(response.status_code,302)
            self.line.refresh_from_db()
            self.assertEqual(self.line.quantity,Decimal('.2'))
            self.assertEqual(self.line.cost,Decimal('3200'))
            self.assertEqual(self.food.unit_cost,Decimal('3325'))

    def test_gross_weight_validation_and_legacy_quantity_inputs(self):
        for key,value in (('gross_grams','120'),('net_grams','120'),('quantity','.12')):
            form=Gate1LineForm({'ingredient':self.ingredient.pk,key:value})
            self.assertTrue(form.is_valid(),form.errors)
            self.assertEqual(form.instance.quantity,Decimal('.12'))
            self.assertEqual(form.cleaned_data['unit_price'],16000)
        for value in ('-1','NaN','invalid'):
            form=Gate1LineForm({'ingredient':self.ingredient.pk,'gross_grams':value,'net_grams':'120'})
            self.assertFalse(form.is_valid())
            self.assertIn('gross_grams',form.errors)
