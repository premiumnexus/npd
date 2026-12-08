import tempfile
from decimal import Decimal

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase

from .gate2 import save_brief
from .launch import CheckpointForm
from .models import Food,LaunchCheckpoint,LaunchDecision
from .test_launch_day7 import COMPLETE


class LaunchDay30Tests(TestCase):
    def setUp(self):
        media=tempfile.TemporaryDirectory();self.addCleanup(media.cleanup)
        override=self.settings(MEDIA_ROOT=media.name);override.enable();self.addCleanup(override.disable)
        self.user=User.objects.create_superuser('day30-editor');self.client.force_login(self.user)
        self.food=Food.objects.create(name='Day 30 example',stage='launch',owner=self.user)
        LaunchDecision.objects.create(development=self.food,decision='continue')
        save_brief(self.food,{'day45_units_store_day':'10','day45_writeoff_percent':'5'})
        self.url='/food/%s/'%self.food.pk

    def save(self,**data):
        return self.client.post(self.url,{**COMPLETE,'action':'checkpoint_save','day':30,**data})

    def test_layout_matches_day14_and_follows_it(self):
        page=self.client.get(self.url);html=page.content.decode()
        self.assertEqual([card['day'] for card in page.context['checkpoint_cards']],[7,14,30])
        self.assertLess(html.index('Day 14 –'),html.index('Day 30 – 30 дэх өдрийн шалгалт'))
        self.assertLess(html.index('Day 30 –'),html.index('<legend>Шийдвэр</legend>'))
        section=html.split('Day 30 –',1)[1].split('</section>',1)[0]
        forms=[card['form'] for card in page.context['checkpoint_cards']]
        self.assertEqual(list(forms[1].fields),list(forms[2].fields))
        for number,key in enumerate(forms[2].fields,1):
            self.assertIn('class="field-number">3.%s</span>'%number,section)
            self.assertEqual(section.count('name="%s"'%key),0 if key=='achievement_percent' else 1)

    def test_save_edit_calculations_and_upload_are_independent(self):
        for day in (7,14):
            LaunchCheckpoint.objects.create(development=self.food,day=day,sample_weight_g=100)
        self.assertEqual(self.save(actual_apsd='8',actual_writeoff_percent='6',promotion_period='yes',
                                   report=SimpleUploadedFile('day30.pdf',b'quality')).status_code,302)
        record=self.food.launch_checkpoints.get(day=30)
        self.assertEqual(record.sample_weight_g,Decimal('150.125'))
        self.assertEqual(record.sales_snapshot,8)
        self.assertEqual(record.actual_writeoff_percent,6)
        self.assertEqual(record.complaints_count,0)
        self.assertEqual(record.promotion_period,'yes')
        for day in (7,14):
            self.assertEqual(self.food.launch_checkpoints.get(day=day).sample_weight_g,100)
        page=self.client.get(self.url);card=page.context['checkpoint_cards'][2]
        self.assertEqual(card['form'].achievement['percent'],80)
        self.assertEqual(card['form'].writeoff_status,'Red')
        self.assertEqual(card['upload_fields'][0]['files'][0].attachment_name,'day30.pdf')
        self.assertEqual(self.save(sample_weight_g='160').status_code,302)
        record.refresh_from_db();self.assertEqual(record.sample_weight_g,160)
        self.assertEqual(self.food.launch_checkpoints.count(),3)

    def test_validation_and_historical_read_only(self):
        for key,value in [('sample_weight_g','-1'),('actual_writeoff_percent','101'),('complaints_count','-1'),
                          ('promotion_period','unknown'),('sample_result','unknown')]:
            response=self.save(**{key:value})
            self.assertEqual(response.status_code,200)
            self.assertIn(key,response.context['checkpoint_cards'][2]['form'].errors)
        response=self.save(sample_result='outside',action_plan=' ')
        self.assertIn('action_plan',response.context['checkpoint_cards'][2]['form'].errors)
        self.assertEqual(self.save(sample_result='outside',action_plan='Replace batch').status_code,302)
        self.food.stage='gate3';self.food.save()
        self.assertEqual(self.save().status_code,403)
        form=self.client.get(self.url+'?gate=launch').context['checkpoint_cards'][2]['form']
        self.assertTrue(all(field.disabled for field in form.fields.values()))

    def test_day30_required_before_launch_can_finish(self):
        from .workflow import validate_gate
        for day in (7,14):
            LaunchCheckpoint.objects.create(development=self.food,day=day,**COMPLETE)
        self.assertIn('Day 30:',validate_gate(self.user,self.food))
        for key in COMPLETE:
            self.assertEqual(self.save(**{key:''}).status_code,302)
            self.assertIn(key,CheckpointForm({},day=30,food=self.food,user=self.user,submission=True).errors)
        self.assertEqual(self.save().status_code,302)
        self.assertIsNone(validate_gate(self.user,self.food))

    def test_nps_on_each_day_saves_validates_and_precedes_upload(self):
        for day,value in [(7,'-100'),(14,'0'),(30,'100')]:
            payload={**COMPLETE,'action':'checkpoint_save','day':day,'nps_percent':value}
            self.assertEqual(self.client.post(self.url,payload).status_code,302)
            self.assertEqual(self.food.launch_checkpoints.get(day=day).nps_percent,Decimal(value))
            page=self.client.get(self.url)
            card=next(card for card in page.context['checkpoint_cards'] if card['day']==day)
            self.assertEqual(card['form'].initial['nps_percent'],Decimal(value))
            html=page.content.decode()
            self.assertLess(html.index('id_day%s_nps_percent'%day),html.index('id_day%s_report'%day))
            for invalid in ('-100.01','100.01','invalid'):
                response=self.client.post(self.url,{**payload,'nps_percent':invalid})
                self.assertEqual(response.status_code,200)
                card=next(card for card in response.context['checkpoint_cards'] if card['day']==day)
                self.assertIn('nps_percent',card['form'].errors)
        self.assertEqual(self.save(nps_percent='42.25').status_code,302)
        self.assertEqual(self.food.launch_checkpoints.get(day=30).nps_percent,Decimal('42.25'))
        self.assertEqual(self.save(nps_percent='').status_code,302)
        self.assertIsNone(self.food.launch_checkpoints.get(day=30).nps_percent)
