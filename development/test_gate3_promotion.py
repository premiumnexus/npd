from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase

from .models import Food, Gate3, GateDataArchive
from .gate2 import save_brief as save_gate2
from .gate3 import Gate3Form, initial_brief, save_brief
from .test_gate0_pricing import FormNestingParser


class Gate3PromotionTests(TestCase):
    def setUp(self):
        self.user=User.objects.create_user('promotion-editor')
        self.food=Food.objects.create(name='Promotion review',owner=self.user,stage='gate3')
        self.url='/food/%s/'%self.food.pk
        self.client.force_login(self.user)

    def promotion(self,budget='1000',flag='yes'):
        save_gate2(self.food,{'marketing_has_promotion':flag,'marketing_budget':budget})

    def test_section_only_appears_for_gate2_yes_in_correct_order(self):
        for flag in ('', 'no', 'yes'):
            self.promotion(flag=flag)
            html=self.client.get(self.url).content.decode()
            if flag != 'yes':
                self.assertNotIn('gate3-promotion',html)
                for key in Gate3Form.promotion_keys:
                    self.assertNotIn('name="%s"'%key,html)
                continue
            section=html.split('<fieldset class="gate0-identity gate3-promotion"',1)[1].split('</fieldset>',1)[0]
            self.assertIn('<legend>Урамшуулал</legend>',section)
            self.assertIn('<small><em>Урамшуулал үр дүнтэй байсан уу?</em></small>',section)
            positions=[section.index('class="field-number">4.%s</span>'%n) for n in range(1,4)]
            self.assertEqual(positions,sorted(positions))
            for key in Gate3Form.promotion_keys:
                self.assertEqual(html.count('name="%s"'%key),1)
            self.assertLess(html.index('gate3-quality'),html.index('gate3-promotion'))
            self.assertLess(html.index('gate3-promotion'),html.index('name="root_cause"'))
            parser=FormNestingParser();parser.feed(html);self.assertFalse(parser.nested)

    def test_budget_and_roi_are_derived_and_ignore_forged_values(self):
        self.promotion()
        response=self.client.post(self.url,{'action':'gate3_save','promotion_cost':'1',
            'promotion_incremental_profit':'1500','promotion_roi':'999'})
        self.assertEqual(response.status_code,302)
        record=Gate3.objects.get(development=self.food)
        self.assertEqual(record.promotion_cost,1000)
        self.assertEqual(record.promotion_incremental_profit,1500)
        self.assertEqual(record.promotion_roi,Decimal('1.5'))
        self.assertFalse(GateDataArchive.objects.filter(gate='gate3').exists())
        form=Gate3Form(initial=initial_brief(self.food),food=self.food)
        self.assertTrue(form.fields['promotion_cost'].disabled)
        self.assertTrue(form.fields['promotion_roi'].disabled)
        self.assertFalse(form.fields['promotion_incremental_profit'].disabled)

    def test_missing_zero_budget_and_profit_do_not_divide_by_zero(self):
        for budget in ('', '0'):
            self.promotion(budget=budget)
            form=Gate3Form({'promotion_incremental_profit':'1000'},food=self.food)
            self.assertTrue(form.is_valid(),form.errors)
            self.assertIsNone(form.cleaned_data['promotion_roi'])
        self.promotion()
        form=Gate3Form({},food=self.food)
        self.assertTrue(form.is_valid(),form.errors)
        self.assertIsNone(form.cleaned_data['promotion_roi'])
        for amount,expected in [('0','0'),('-500','-0.5'),('333.33','0.3333')]:
            form=Gate3Form({'promotion_incremental_profit':amount},food=self.food)
            self.assertTrue(form.is_valid(),form.errors)
            self.assertEqual(form.cleaned_data['promotion_roi'],Decimal(expected))

    def test_invalid_profit_is_rejected(self):
        self.promotion()
        for value in ('not-money','NaN','12.345'):
            form=Gate3Form({'promotion_incremental_profit':value},food=self.food)
            self.assertFalse(form.is_valid())
            self.assertIn('promotion_incremental_profit',form.errors)

    def test_visibility_cannot_be_forged_and_hidden_profit_is_preserved(self):
        self.promotion()
        save_brief(self.food,{'promotion_incremental_profit':'1500'})
        self.promotion(flag='no')
        response=self.client.post(self.url,{'action':'gate3_save','marketing_has_promotion':'yes',
            'promotion_incremental_profit':'9999','promotion_cost':'1','promotion_roi':'9999'})
        self.assertEqual(response.status_code,302)
        self.assertEqual(Gate3.objects.get(development=self.food).promotion_incremental_profit,1500)
        self.assertIsNone(initial_brief(self.food)['promotion_roi'])
        self.promotion()
        self.assertEqual(Decimal(initial_brief(self.food)['promotion_roi']),Decimal('1.5'))

    def test_source_budget_refreshes_and_recalculates_existing_roi(self):
        self.promotion()
        save_brief(self.food,{'promotion_incremental_profit':'1500'})
        self.promotion(budget='2000')
        saved=initial_brief(self.food)
        self.assertEqual(Decimal(saved['promotion_cost']),2000)
        self.assertEqual(Decimal(saved['promotion_roi']),Decimal('0.75'))
