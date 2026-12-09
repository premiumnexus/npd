import tempfile

from django.contrib.auth.models import User, Group
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase

from .models import Food, Gate3, Gate3File, LaunchCheckpoint
from .gate3 import Gate3Form, initial_brief, save_brief
from .gate3_typed import COMPLAINT_TYPES
from .test_gate0_pricing import FormNestingParser
from .workflow import APPROVAL_ROLES, transition
from .test_gate3_decision import REMOVE_DECISION

LESSONS=[{'kind':'continue','what':'Keep checks','why':'Consistent quality','tag':'issue'}]

class Gate3QualityTests(TestCase):
    def setUp(self):
        media=tempfile.TemporaryDirectory(); self.addCleanup(media.cleanup)
        override=self.settings(MEDIA_ROOT=media.name); override.enable(); self.addCleanup(override.disable)
        self.user=User.objects.create_user('quality-editor')
        self.food=Food.objects.create(name='Quality review',stage='gate3',owner=self.user)
        self.url='/food/%s/'%self.food.pk
        self.client.force_login(self.user)

    def test_section_numbering_order_and_external_forms(self):
        html=self.client.get(self.url).content.decode()
        section=html.split('<fieldset class="gate0-identity gate3-quality"',1)[1].split('</fieldset>',1)[0]
        self.assertIn('<legend>Чанар ба хэрэглэгч</legend>',section)
        self.assertIn('<small><em>Хэрэглэгчид сэтгэл ханамжтай байна уу?</em></small>',section)
        positions=[section.index('class="field-number">3.%s</span>'%n) for n in range(1,7)]
        self.assertEqual(positions,sorted(positions))
        for key in Gate3Form.quality_keys:
            self.assertEqual(html.count('name="%s"'%key),1)
        self.assertIn('name="complaint_types"',section)
        self.assertIn('multiple',section)
        self.assertIn('data-fixed-choices',section)
        self.assertIn('id="file-G3-F3"',section)
        self.assertEqual(html.count('id="file-G3-F3"'),1)
        self.assertNotIn('id="file-G3-F2"',html)
        self.assertNotIn('CSAT',html)
        self.assertNotIn('name="customer_feedback"',html)
        self.assertNotIn('name="shelf_samples_day7_day14"',html)
        self.assertNotIn('name="day14_sample_within_tolerance"',html)
        parser=FormNestingParser();parser.feed(html);self.assertFalse(parser.nested)
        for key in Gate3Form.quality_keys:
            self.assertIn('form="gate3-brief-form"',section)

    def test_drafts_allowed_count_required_on_submit_zero_valid(self):
        self.assertTrue(Gate3Form({},food=self.food).is_valid())
        form=Gate3Form({},food=self.food,submission=True)
        self.assertFalse(form.is_valid());self.assertIn('complaints',form.errors)
        self.assertTrue(Gate3Form({**REMOVE_DECISION,'complaints':'0','lesson_rows':LESSONS},food=self.food,submission=True).is_valid())
        self.assertIsNotNone(transition(self.user,self.food,'submit',''))
        save_brief(self.food,{**REMOVE_DECISION,'complaints':0,'lesson_rows':LESSONS})
        self.assertIsNone(transition(self.user,self.food,'submit',''))

    def test_positive_count_requires_types_and_closure_for_submit_and_approval(self):
        for missing in ('complaint_types','complaints_closed'):
            data={'complaints':'2','complaint_types':['taste'],'complaints_closed':'no'}
            data.pop(missing)
            form=Gate3Form(data,food=self.food,submission=True)
            self.assertFalse(form.is_valid());self.assertIn(missing,form.errors)
            self.assertTrue(Gate3Form(data,food=self.food).is_valid())
        save_brief(self.food,{'complaints':2})
        self.assertIsNotNone(transition(self.user,self.food,'submit',''))
        self.food.review_status='manager';self.food.save()
        self.user.groups.add(Group.objects.get(name=APPROVAL_ROLES[0]))
        self.assertIsNotNone(transition(self.user,self.food,'approve',''))
        self.assertFalse(self.food.gate_approvals.exists())
        save_brief(self.food,{**REMOVE_DECISION,'complaints':2,'complaint_types':['taste'],'complaints_closed':'no','lesson_rows':LESSONS})
        self.assertIsNone(transition(self.user,self.food,'approve',''))

    def test_multiselect_persists_and_rejects_unknown_values(self):
        response=self.client.post(self.url,{'action':'gate3_save','complaints':'2',
            'complaint_types':['taste','packaging','taste'],'complaints_closed':'yes','customer_comments':'Better pack'})
        self.assertEqual(response.status_code,302)
        saved=initial_brief(self.food)
        self.assertEqual(saved['complaint_types'],['taste','packaging'])
        self.assertEqual(saved['complaints_closed'],'yes')
        self.assertEqual(saved['customer_comments'],'Better pack')
        self.assertEqual(list(Gate3Form(food=self.food).fields['complaint_types'].choices),COMPLAINT_TYPES)
        invalid=Gate3Form({'complaints':'2','complaint_types':['invalid']},food=self.food)
        self.assertFalse(invalid.is_valid());self.assertIn('complaint_types',invalid.errors)

    def test_sample_results_copy_launch_statuses_and_ignore_posted_override(self):
        LaunchCheckpoint.objects.create(development=self.food,day=7,sample_result='conditional')
        LaunchCheckpoint.objects.create(development=self.food,day=14,sample_result='outside')
        LaunchCheckpoint.objects.create(development=self.food,day=30,sample_result='within')
        form=Gate3Form({'sample_results':'Forged'},food=self.food)
        self.assertTrue(form.is_valid(),form.errors)
        self.assertEqual(form.cleaned_data['sample_results'],'Day 7: Засвартай\nDay 14: Тэнцээгүй\nDay 30: Тэнцсэн')
        self.assertTrue(form.fields['sample_results'].disabled)
        self.assertContains(self.client.get(self.url),'Day 7, Day 14 ба Day 30 дээжийн үр дүн')
        self.assertContains(self.client.get(self.url),'Day 30: Тэнцсэн')

    def test_missing_day30_sample_is_shown_as_unrecorded(self):
        LaunchCheckpoint.objects.create(development=self.food,day=7,sample_result='within')
        form=Gate3Form(food=self.food)
        self.assertEqual(form.initial['sample_results'],'Day 7: Тэнцсэн\nDay 14: Бүртгэгдээгүй\nDay 30: Бүртгэгдээгүй')

    def test_retired_values_and_files_retained_and_register_upload_available(self):
        Gate3.objects.create(development=self.food,complaint_type='Old detailed notes',customer_feedback='4.5')
        old=Gate3File.objects.create(development=self.food,slot_code='G3-F2',file=SimpleUploadedFile('old.txt',b'old samples'),original_filename='old.txt')
        response=self.client.post(self.url,{'action':'gate3_save','complaints':'0'})
        self.assertEqual(response.status_code,302)
        record=Gate3.objects.get(development=self.food)
        self.assertEqual(str(record.customer_feedback),'4.50')
        self.assertEqual(record.complaint_type,'Old detailed notes')
        self.assertEqual(self.client.post(self.url,{'action':'slot_upload','slot':'G3-F2','slot_file':SimpleUploadedFile('blocked.txt',b'blocked')}).status_code,403)
        self.assertEqual(self.client.post(self.url,{'action':'slot_upload','slot':'G3-F3','slot_file':SimpleUploadedFile('complaints.txt',b'register')}).status_code,302)
        response=self.client.get(old.download_url)
        self.assertEqual(b''.join(response.streaming_content),b'old samples');response.close()

    def test_migration_copies_known_types_without_losing_original_notes(self):
        from importlib import import_module
        from types import SimpleNamespace
        from django.apps import apps
        from django.db import connection
        record=Gate3.objects.create(development=self.food,complaint_type='Амт · Савлагаа · Legacy note')
        migration=import_module('development.migrations.0021_gate3complainttype_and_more')
        for _ in range(2):
            migration.copy_known_complaint_types(apps,SimpleNamespace(connection=connection))
        self.assertEqual(list(record.complaint_types.values_list('value',flat=True)),['taste','packaging'])
        record.refresh_from_db()
        self.assertEqual(record.complaint_type,'Амт · Савлагаа · Legacy note')
