import tempfile
from decimal import Decimal

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase

from .gate0 import save_brief as save_gate0
from .gate2 import save_brief as save_gate2
from .gate3 import Gate3Form, initial_brief, save_brief, FILE_SLOTS
from .models import Food, Gate3, Gate3File, GateDataArchive
from .test_gate0_pricing import FormNestingParser


class Gate3SalesTests(TestCase):
    def setUp(self):
        media = tempfile.TemporaryDirectory()
        self.addCleanup(media.cleanup)
        override = self.settings(MEDIA_ROOT=media.name)
        override.enable()
        self.addCleanup(override.disable)
        self.user = User.objects.create_user('gate3-sales-editor')
        self.food = Food.objects.create(name='45-day review', owner=self.user, stage='gate3', packaging=Decimal('7'))
        self.client.force_login(self.user)
        self.url = '/food/%s/' % self.food.pk
        # Gate 2 2.8 = 30%; Gate 0 3.9 = 37% including the 10% rebate.
        save_gate0(self.food, {'target_shelf_price':'1100','cu_margin':'30','vendor_rebate':'10',
                              'vendor_margin':'20','target_units_store_day':'999',
                              'day45_writeoff_percent':'99','day45_margin_percent':'99'})
        save_gate2(self.food, {'vendor_invoice_price':'700','day45_units_store_day':'10',
                              'day45_writeoff_percent':'5','day45_margin_percent':'25'})

    def test_section_has_exactly_nine_fields_in_order(self):
        html = self.client.get(self.url).content.decode()
        section = html.split('<fieldset class="gate0-identity gate3-sales"',1)[1].split('</fieldset>',1)[0]
        self.assertIn('<legend>Борлуулалт ба ашиг</legend>', section)
        self.assertIn('<small><em>Зорилтоо биелүүлсэн үү?</em></small>', section)
        self.assertIn('Gate 0 3.9 − Gate 3 2.4', section)
        positions = [section.index('class="field-number">2.%s</span>' % n) for n in range(1,10)]
        self.assertEqual(positions, sorted(positions))
        for index,key in enumerate(Gate3Form.sales_keys,1):
            self.assertEqual(html.count('name="%s"' % key),1)
            self.assertEqual(Gate3Form(food=self.food).fields[key].gate_number,'2.%s' % index)
        self.assertNotIn('name="sales_difference"', html)
        self.assertNotIn('name="margin_difference"', html)
        self.assertNotIn('name="writeoff_difference"', html)
        self.assertLess(html.index('<legend>Хугацаа</legend>'), html.index('<legend>Борлуулалт ба ашиг</legend>'))
        self.assertLess(html.index('<legend>Борлуулалт ба ашиг</legend>'), html.index('name="complaints"'))
        parser = FormNestingParser(); parser.feed(html)
        self.assertFalse(parser.nested)

    def test_actual_store_count_saves_edits_and_validates(self):
        for value in ('35','0',''):
            response=self.client.post(self.url,{'action':'gate3_save','actual_store_count':value})
            self.assertEqual(response.status_code,302)
            self.assertEqual(Gate3.objects.get(pk=self.food.pk).actual_store_count,int(value) if value else None)
            self.assertEqual(initial_brief(self.food)['actual_store_count'],int(value) if value else None)
        for value in ('-1','2.5','text','2147483648'):
            form=Gate3Form({'actual_store_count':value},food=self.food)
            self.assertFalse(form.is_valid())
            self.assertIn('actual_store_count',form.errors)

    def test_gate2_targets_and_calculated_profit_ignore_posted_overrides(self):
        payload = {'sales_vs_target':'12','writeoff_percent_of_cost':'7','availability':'4.5',
                   'sales_target':'999','writeoff_target':'999','margin_target':'999',
                   'margin_after_writeoff':'999','sales_performance':'Forged',
                   'sales_difference':'999','sales_attainment_percent':'999','sales_status':'Red'}
        response = self.client.post(self.url, {**payload,'action':'gate3_save'})
        self.assertEqual(response.status_code,302)
        saved = initial_brief(self.food)
        for key,expected in [('sales_target',10),('writeoff_target',5),('margin_target',25),
                             ('margin_after_writeoff',30),('sales_difference',2),('sales_attainment_percent',120),
                             ('availability',Decimal('4.5'))]:
            self.assertEqual(Decimal(saved[key]),expected,key)
        self.assertEqual(saved['sales_status'],'Green')
        self.assertIn('120.00%', saved['sales_performance'])
        self.assertFalse(GateDataArchive.objects.filter(gate='gate3').exists())
        record = Gate3.objects.get(pk=self.food.pk)
        self.assertEqual(record.margin_after_writeoff,30)
        self.assertEqual(record.sales_vs_target,12)
        form = Gate3Form(initial=saved,food=self.food)
        for key in ('sales_target','sales_performance','writeoff_target','margin_after_writeoff','margin_target'):
            self.assertTrue(form.fields[key].disabled,key)

    def test_status_boundaries_and_zero_target(self):
        for actual,status in [('12','Green'),('10','Green'),('9.99','Amber'),('8','Amber'),('7.99','Red'),('0','Red'),('', 'Pending')]:
            form = Gate3Form({'sales_vs_target':actual},food=self.food)
            self.assertTrue(form.is_valid(),form.errors)
            self.assertEqual(form.cleaned_data['sales_status'],status,actual)
        save_gate2(self.food, {'day45_units_store_day':'0'})
        form = Gate3Form({'sales_vs_target':'5'},food=self.food)
        self.assertTrue(form.is_valid(),form.errors)
        self.assertEqual(form.cleaned_data['sales_target'],0)
        self.assertEqual(form.cleaned_data['sales_difference'],5)
        self.assertIsNone(form.cleaned_data['sales_attainment_percent'])
        self.assertEqual(form.cleaned_data['sales_status'],'Pending')

    def test_drafts_missing_sources_and_negative_profit(self):
        form = Gate3Form({},food=self.food)
        self.assertTrue(form.is_valid(),form.errors)
        self.assertIsNone(form.cleaned_data['margin_after_writeoff'])
        save_gate2(self.food, {'vendor_invoice_price':'800'})
        form = Gate3Form({'writeoff_percent_of_cost':'40'},food=self.food)
        self.assertTrue(form.is_valid(),form.errors)
        self.assertEqual(form.cleaned_data['margin_after_writeoff'],-3)
        save_gate2(self.food, {'day45_units_store_day':'10'})
        form = Gate3Form({'writeoff_percent_of_cost':'7','margin_after_writeoff':'99'},food=self.food)
        self.assertTrue(form.is_valid(),form.errors)
        self.assertEqual(form.cleaned_data['margin_after_writeoff'],30)

    def test_gate3_writeoff_changes_profit_and_cogs_do_not(self):
        for writeoff,expected in (('',None),('0',37),('50',-13),('100',-63)):
            form=Gate3Form({'writeoff_percent_of_cost':writeoff},food=self.food)
            self.assertTrue(form.is_valid(),form.errors)
            self.assertEqual(form.cleaned_data['margin_after_writeoff'],expected)
        save_brief(self.food,{'writeoff_percent_of_cost':'7'})
        self.food.packaging=Decimal('12')
        self.food.save()
        self.assertEqual(Decimal(initial_brief(self.food)['margin_after_writeoff']),30)

    def test_requested_example(self):
        save_gate0(self.food,{'cu_margin':'30','vendor_rebate':'5'})
        form=Gate3Form({'writeoff_percent_of_cost':'11'},food=self.food)
        self.assertTrue(form.is_valid(),form.errors)
        self.assertEqual(form.cleaned_data['margin_after_writeoff'],Decimal('22.50'))

    def test_supplied_values_are_validated(self):
        for key,value in [('sales_vs_target','-1'),('writeoff_percent_of_cost','-1'),
                          ('writeoff_percent_of_cost','100.01'),('availability','x'*201)]:
            form = Gate3Form({key:value},food=self.food)
            self.assertFalse(form.is_valid(),(key,value))
            self.assertIn(key,form.errors)

    def test_availability_short_text_saves_numbers_and_text(self):
        for value in ('4.5','100.01','4.5% — 3 дэлгүүр','Мэдээлэл хүлээгдэж байна',''):
            response=self.client.post(self.url,{'action':'gate3_save','availability':value})
            self.assertEqual(response.status_code,302)
            self.assertEqual(Gate3.objects.get(pk=self.food.pk).availability,value)
            self.assertEqual(initial_brief(self.food)['availability'],value)
        form=Gate3Form(food=self.food)
        self.assertEqual(form.fields['availability'].widget.input_type,'text')
        self.assertEqual(form.fields['availability'].gate_number,'2.8')

    def test_sources_refresh_on_read_and_helper_saves_recalculate_profit(self):
        save_brief(self.food, {'sales_vs_target':'12','writeoff_percent_of_cost':'7','margin_after_writeoff':'99'})
        self.assertEqual(Gate3.objects.get(pk=self.food.pk).margin_after_writeoff,30)
        save_gate2(self.food, {'vendor_invoice_price':'600','day45_units_store_day':'20',
                              'day45_writeoff_percent':'4','day45_margin_percent':'35'})
        saved = initial_brief(self.food)
        self.assertEqual(Decimal(saved['margin_after_writeoff']),30)
        self.assertEqual(Decimal(saved['sales_target']),20)
        self.assertEqual(Decimal(saved['writeoff_target']),4)
        self.assertEqual(Decimal(saved['margin_target']),35)
        self.assertEqual(saved['sales_status'],'Red')

    def test_gate0_total_margin_refreshes_and_missing_source_stays_blank(self):
        save_brief(self.food, {'writeoff_percent_of_cost':'7'})
        save_gate0(self.food, {'target_shelf_price':'1100','cu_margin':'20','vendor_rebate':'10'})
        self.assertEqual(Decimal(initial_brief(self.food)['margin_after_writeoff']),21)
        save_brief(self.food, {'writeoff_percent_of_cost':'7','margin_after_writeoff':'999'})
        self.assertEqual(Gate3.objects.get(pk=self.food.pk).margin_after_writeoff,21)
        save_gate0(self.food, {'target_shelf_price':'1100','cu_margin':'0','vendor_rebate':'0'})
        self.assertEqual(Decimal(initial_brief(self.food)['margin_after_writeoff']),-7)
        save_gate0(self.food, {'target_shelf_price':'1100','cu_margin':'20'})
        form = Gate3Form({'margin_after_writeoff':'999'},food=self.food)
        self.assertTrue(form.is_valid(),form.errors)
        self.assertIsNone(form.cleaned_data['margin_after_writeoff'])

    def test_retired_extract_slot_hidden_and_rejected_but_old_file_downloads(self):
        old = Gate3File.objects.create(development=self.food,slot_code='G3-F1',
                                      file=SimpleUploadedFile('old.csv',b'old extract'),original_filename='old.csv')
        html = self.client.get(self.url).content.decode()
        self.assertNotIn('id="file-G3-F1"',html)
        self.assertEqual([key for key,label in FILE_SLOTS],['G3-F3','G3-F4'])
        response = self.client.post(self.url, {'action':'slot_upload','slot':'G3-F1',
                                             'slot_file':SimpleUploadedFile('new.csv',b'new extract')})
        self.assertEqual(response.status_code,403)
        response = self.client.get(old.download_url)
        self.assertEqual(b''.join(response.streaming_content),b'old extract')
        response.close()
