from datetime import date

from django.contrib.auth.models import User
from django.test import TestCase
from django.template.loader import render_to_string

from .gate0 import Gate0Form, initial_brief, save_brief
from .models import Food, Gate0
from .tests import valid_gate0


class Gate0LtoTests(TestCase):
    def setUp(self):
        self.food = Food.objects.create(name='LTO', owner=User.objects.create_user('lto-editor'))

    def test_dates_save_reload_and_appear_after_role(self):
        payload = {**valid_gate0(), 'product_role':'lto',
                   'lto_start_date':'2027-01-01', 'lto_end_date':'2027-02-01'}
        form = Gate0Form(payload, food=self.food, submission=True)
        self.assertTrue(form.is_valid(), form.errors)
        save_brief(self.food, form.cleaned_data)
        record = Gate0.objects.get(pk=self.food.pk)
        self.assertEqual(record.lto_start_date, date(2027,1,1))
        self.assertEqual(record.lto_end_date, date(2027,2,1))
        form = Gate0Form(initial=initial_brief(self.food), food=self.food)
        self.assertFalse(form.fields['lto_start_date'].frontend_hidden)
        self.assertEqual(form['lto_start_date'].value(), '2027-01-01')
        fields = [field.name for field in form.identity_fields]
        self.assertEqual(fields[4:7], ['product_role','lto_start_date','lto_end_date'])
        html = render_to_string('gate0_fields.html', {'form':form})
        for key in form.lto_keys:
            self.assertEqual(html.count('name="%s"' % key),1)
        self.assertEqual(form.fields['planned_launch_date'].gate_number,'1.6')

    def test_other_roles_hide_dates_and_clear_stale_values(self):
        form = Gate0Form({'product_role':'core', 'lto_start_date':'invalid',
                          'lto_end_date':'2027-01-01'}, food=self.food)
        self.assertTrue(form.is_valid(), form.errors)
        for key in form.lto_keys:
            self.assertTrue(form.fields[key].frontend_hidden)
            self.assertTrue(form.fields[key].disabled)
            self.assertIsNone(form.cleaned_data[key])
        save_brief(self.food, form.cleaned_data)
        self.assertIsNone(Gate0.objects.get(pk=self.food.pk).lto_end_date)

    def test_optional_dates_and_date_validation(self):
        form = Gate0Form({'product_role':'lto'},food=self.food)
        self.assertTrue(form.is_valid(),form.errors)
        for start,end in [('invalid','2027-01-01'),('2027-02-01','2027-01-01')]:
            form = Gate0Form({'product_role':'lto','lto_start_date':start,
                              'lto_end_date':end},food=self.food)
            self.assertFalse(form.is_valid())
        form = Gate0Form({'product_role':'lto','lto_start_date':'2027-01-01',
                          'lto_end_date':'2027-01-01'},food=self.food)
        self.assertTrue(form.is_valid(),form.errors)
