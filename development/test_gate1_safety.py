import tempfile
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase

from .gate1 import Gate1Form,save_brief,file_slots
from .models import Food,Gate0,Gate1,PackagingType,Supplier,Ingredient,RecipeLine
from .test_gate0_pricing import FormNestingParser


class Gate1SafetySectionTests(TestCase):
    def setUp(self):
        self.media=tempfile.TemporaryDirectory();self.addCleanup(self.media.cleanup)
        override=self.settings(MEDIA_ROOT=self.media.name)
        override.enable();self.addCleanup(override.disable)
        self.user=User.objects.create_superuser('storage-safety-editor')
        self.client.force_login(self.user)
        PackagingType.objects.create(code='box',name='Box')
        self.food=Food.objects.create(name='Safety example',owner=self.user,stage='gate1')
        supplier=Supplier.objects.create(name='Supplier')
        ingredient=Ingredient.objects.create(name='Ingredient',supplier=supplier,unit='kg',price=1000)
        RecipeLine.objects.create(food=self.food,ingredient=ingredient,quantity='.1',yield_factor=1,unit_price=1000)
        self.url='/food/%s/'%self.food.pk
        self.complete={'taster_count':'5','tasting_score':'4','capacity_equipment_fit':'Line A',
            'capacity_units_day':'500','capacity_constraint':'no','packaging_label_concept':'box',
            'material_certificate':'yes','qa_requirements_issued':'yes','process_flow_ccp_issued':'yes',
            'fridge_check_72h':'pass','tested_in_actual_packaging':'yes','fridge_check_date':'2026-11-24',
            'first_food_safety_risk':['milk'],'high_risk_inputs':['rice']}

    def test_safety_uploads_are_excluded_from_bottom_even_without_inline_flags(self):
        slots=file_slots(self.food)
        for slot in slots:
            if slot['key'] in ('G1-F5','G1-F6'): slot['inline']=False
        with patch('development.views.gate1_file_slots',return_value=slots):
            html=self.client.get(self.url).content.decode()
        safety=html.split('<fieldset class="gate0-identity gate1-safety"',1)[1].split('</fieldset>',1)[0]
        bottom=html.split('<section class="gate0-file-slots"',1)[-1] if '<section class="gate0-file-slots"' in html else ''
        for key,number in [('G1-F5','6.6'),('G1-F6','6.10')]:
            self.assertEqual(html.count('id="file-%s"'%key),1)
            self.assertIn('id="file-%s"'%key,safety)
            self.assertIn('class="field-number">%s</span>'%number,safety)
            self.assertNotIn('id="file-%s"'%key,bottom)

    def test_section_layout_numbers_required_stars_and_moved_safety_fields(self):
        save_brief(self.food,{**self.complete,'shelf_life_hours':'36'})
        html=self.client.get(self.url).content.decode()
        group=html.split('<fieldset class="gate0-identity gate1-safety"',1)[1].split('</fieldset>',1)[0]
        self.assertIn('<legend>Хүнсний аюулгүй байдал ба хадгалалт</legend>',group)
        self.assertIn('<small><em>Аюулгүй, хугацаандаа хадгалагдах уу?</em></small>',group)
        self.assertLess(html.index('<legend>Савлагаа</legend>'),html.index('<legend>Хүнсний аюулгүй байдал ба хадгалалт</legend>'))
        self.assertEqual(group.count('class="required-star"'),7)
        positions=[group.index('class="field-number">6.%s</span>'%number) for number in range(1,16)]
        self.assertEqual(positions,sorted(positions))
        self.assertIn('Савлагаанд хадгалалтын үеийн чанарын шалгалт хийсэн эсэх',group)
        self.assertNotIn('Gate 0 6.3',group)
        for key in ('first_food_safety_risk','high_risk_inputs','shelf_life_hours','technical_risk_measure'):
            self.assertIn('name="%s"'%key,group)
            self.assertEqual(html.count('name="%s"'%key),1)
        for key in ('G1-F5','G1-F6'):
            self.assertEqual(html.count('id="file-%s"'%key),1)
            self.assertIn('id="file-%s"'%key,group)
            self.assertNotIn('id="file-%s"'%key,html.split('<section class="gate0-file-slots"',1)[-1] if '<section class="gate0-file-slots"' in html else '')
        parser=FormNestingParser();parser.feed(html);self.assertFalse(parser.nested)

    def test_storage_temperature_range_saves_and_reloads(self):
        for value in ('-18','0','4.5','60',''):
            with self.subTest(value=value):
                response=self.client.post(self.url,{'action':'gate1_save','storage_temperature_c':value})
                self.assertEqual(response.status_code,302)
                expected=Decimal(value) if value else None
                self.assertEqual(Gate1.objects.get(development=self.food).storage_temperature_c,expected)
                response=self.client.get(self.url)
                group=response.content.decode().split('<fieldset class="gate0-identity gate1-safety"',1)[1].split('</fieldset>',1)[0]
                self.assertIn('Хадгалах горим (°C)',group)
                self.assertIn('name="storage_temperature_c"',group)
                field=response.context['gate1form']['storage_temperature_c']
                self.assertIn('min="-18"',str(field))
                self.assertIn('max="60"',str(field))
                self.assertEqual(Decimal(field.value()) if field.value() is not None else None,expected)
        for value in ('-18.01','60.01','invalid'):
            with self.subTest(invalid=value):
                form=Gate1Form({'storage_temperature_c':value},food=self.food)
                self.assertFalse(form.is_valid())
                self.assertIn('storage_temperature_c',form.errors)

    def test_five_required_fields_block_submission_and_approval_while_drafts_remain_partial(self):
        self.assertTrue(Gate1Form(self.complete,food=self.food,submission=True).is_valid())
        for key in Gate1Form.safety_keys[:5]+('first_food_safety_risk','high_risk_inputs'):
            with self.subTest(field=key):
                incomplete={**self.complete,key:''}
                self.assertTrue(Gate1Form(incomplete,food=self.food).is_valid())
                form=Gate1Form(incomplete,food=self.food,submission=True)
                self.assertFalse(form.is_valid());self.assertIn(key,form.errors)
                self.food.review_status='draft';self.food.save();save_brief(self.food,incomplete)
                self.client.post(self.url,{'action':'submit'})
                self.food.refresh_from_db();self.assertEqual(self.food.review_status,'draft')
                self.food.review_status='manager';self.food.save()
                self.client.post(self.url,{'action':'approve'})
                self.food.refresh_from_db();self.assertEqual(self.food.stage,'gate1')
        self.food.review_status='draft';self.food.save();save_brief(self.food,self.complete)
        self.client.post(self.url,{'action':'submit'})
        self.food.refresh_from_db();self.assertEqual(self.food.review_status,'manager')

    def test_moved_hours_are_editable_in_gate1_and_optional_values_validate(self):
        valid=Gate1Form({**self.complete,'shelf_life_test_plan':'Lab','shelf_life_test_days':'3',
            'shelf_life_result_due':'2026-12-01','shelf_life_hours':'999'},food=self.food,submission=True)
        self.assertTrue(valid.is_valid(),valid.errors)
        save_brief(self.food,valid.cleaned_data)
        from .gate1 import initial_brief
        saved=initial_brief(self.food)
        self.assertEqual(saved['shelf_life_hours'],999)
        self.assertEqual(saved['first_food_safety_risk'],['milk'])
        for key,value in [('fridge_check_date','2026-02-30'),('shelf_life_test_days','0'),('shelf_life_result_due','invalid'),('shelf_life_hours','0'),('shelf_life_hours','1.5')]:
            form=Gate1Form({**self.complete,key:value},food=self.food)
            self.assertFalse(form.is_valid());self.assertIn(key,form.errors)

    def test_relocated_file_histories_and_readonly_downloads(self):
        for slot in ('G1-F5','G1-F6'):
            for version in range(2):
                self.assertEqual(self.client.post(self.url,{'action':'slot_upload','slot':slot,
                    'slot_file':SimpleUploadedFile('%s-%s.pdf'%(slot,version),b'safety evidence')}).status_code,302)
        self.food.completed=True;self.food.save()
        html=self.client.get(self.url).content.decode()
        group=html.split('<fieldset class="gate0-identity gate1-safety"',1)[1].split('</fieldset>',1)[0]
        for item in self.food.gate1_files.all():
            self.assertIn(item.original_filename,group)
            self.assertIn(item.download_url,group)
            response=self.client.get(item.download_url)
            self.assertEqual(b''.join(response.streaming_content),b'safety evidence')
        self.assertNotIn('name="slot_file"',group)
