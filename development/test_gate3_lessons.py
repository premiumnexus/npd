import tempfile
from importlib import import_module
from types import SimpleNamespace

from django.apps import apps
from django.contrib.auth.models import User
from django.db import connection
from django.test import TestCase

from .models import Food,Gate3,LaunchCheckpoint
from .gate0 import save_brief as save_gate0
from .gate2 import save_brief as save_gate2
from .gate3 import Gate3Form,initial_brief,save_brief
from .gate3_typed import ROOT_CAUSES
from .test_gate0_pricing import FormNestingParser
from .test_gate3_decision import REMOVE_DECISION

LESSON={'kind':'continue','what':'Keep the format','why':'Customers liked it','tag':'format'}


class Gate3LessonsTests(TestCase):
    def setUp(self):
        self.user=User.objects.create_user('lesson-editor')
        self.food=Food.objects.create(name='Lesson review',stage='gate3',owner=self.user)
        self.url='/food/%s/'%self.food.pk
        self.client.force_login(self.user)
        save_gate2(self.food,{'day45_units_store_day':'10','day45_writeoff_percent':'5'})

    def test_section_layout_rows_and_numbering(self):
        html=self.client.get(self.url).content.decode()
        section=html.split('<fieldset class="gate0-identity gate3-lessons"',1)[1].split('</fieldset>',1)[0]
        self.assertIn('<legend>Шалтгаан ба сургамж</legend>',section)
        self.assertIn('Яагаад ийм үр дүн гарсан, дараа нь юуг өөрөөр хийх вэ?',section)
        for number in ('5.1','5.2','5.3','5.4'):
            self.assertIn('class="field-number">'+number+'</span>',section)
        for column in ('kind','what','why','tag'):
            self.assertIn('name="lesson_rows-0-'+column+'"',section)
        self.assertIn('data-add-row',section)
        self.assertIn('name="cause_rows-0-cause"',section)
        self.assertIn('name="cause_rows-__prefix__-evidence"',section)
        self.assertNotIn('name="lesson_card"',html)
        self.assertNotIn('name="lesson_stop"',html)
        self.assertNotIn('name="lesson_change"',html)
        self.assertEqual(list(Gate3Form(food=self.food).fields['root_cause'].choices),[('','---------')]+ROOT_CAUSES)
        parser=FormNestingParser();parser.feed(html);self.assertFalse(parser.nested)

    def test_lesson_minimum_and_complete_rows_on_review_but_partial_drafts_allowed(self):
        self.assertTrue(Gate3Form({'complaints':'0'},food=self.food).is_valid())
        form=Gate3Form({'complaints':'0'},food=self.food,submission=True)
        self.assertFalse(form.is_valid());self.assertIn('lesson_rows',form.errors)
        for column in LESSON:
            incomplete={**LESSON,column:''}
            form=Gate3Form({'complaints':'0','lesson_rows':[incomplete]},food=self.food,submission=True)
            self.assertFalse(form.is_valid(),column)
            self.assertTrue(Gate3Form({'lesson_rows':[incomplete]},food=self.food).is_valid())
        self.assertTrue(Gate3Form({**REMOVE_DECISION,'complaints':'0','lesson_rows':[LESSON]},food=self.food,submission=True).is_valid())

    def test_diagnosis_visibility_and_evidence_follow_gate3_status(self):
        for actual,visible in [('10',False),('8',True),('7',True),('',False)]:
            form=Gate3Form({'sales_vs_target':actual},food=self.food)
            self.assertEqual(form.has_diagnosis_issue,visible)
            self.assertEqual(form.fields['root_cause'].frontend_hidden,not visible)
        form=Gate3Form({'complaints':'0','sales_vs_target':'8','root_cause':'demand','lesson_rows':[LESSON]},food=self.food,submission=True)
        self.assertFalse(form.is_valid());self.assertIn('root_cause_evidence',form.errors)
        form=Gate3Form({**REMOVE_DECISION,'complaints':'0','sales_vs_target':'8','root_cause':'demand','root_cause_evidence':'Lower sales','lesson_rows':[LESSON]},food=self.food,submission=True)
        self.assertTrue(form.is_valid(),form.errors)

    def test_prior_gate2_amber_and_red_trigger_diagnosis(self):
        save_gate0(self.food,{'target_shelf_price':'1100','cu_margin':'30','vendor_margin':'20','vendor_rebate':'0'})
        for price in ('720','900'):
            save_gate2(self.food,{'vendor_invoice_price':price,'day45_units_store_day':'10'})
            form=Gate3Form({'sales_vs_target':'10'},food=self.food)
            self.assertTrue(form.has_prior_status_issue,price)
            self.assertTrue(form.has_diagnosis_issue)

    def test_launch_sales_writeoff_and_sample_issues_trigger_diagnosis(self):
        for values in ({'sales_snapshot':'8'},{'actual_writeoff_percent':'6'},{'sample_result':'conditional'},{'sample_result':'outside'}):
            checkpoint=LaunchCheckpoint.objects.create(development=self.food,day=7,**values)
            self.assertTrue(Gate3Form({'sales_vs_target':'10'},food=self.food).has_prior_status_issue,values)
            checkpoint.delete()
        LaunchCheckpoint.objects.create(development=self.food,day=14,sales_snapshot='10',actual_writeoff_percent='4',sample_result='within')
        self.assertFalse(Gate3Form({'sales_vs_target':'10'},food=self.food).has_prior_status_issue)

    def test_rows_add_edit_delete_and_publish_to_lessons_library(self):
        payload={'action':'gate3_save','lesson_rows-TOTAL_FORMS':'2'}
        for index,row in enumerate([LESSON,{**LESSON,'kind':'change','what':'Improve packaging'}]):
            payload.update({'lesson_rows-%s-%s'%(index,key):value for key,value in row.items()})
        self.assertEqual(self.client.post(self.url,payload).status_code,302)
        self.assertEqual(len(initial_brief(self.food)['lesson_rows']),2)
        self.assertContains(self.client.get('/lessons/'),'Improve packaging')
        self.assertContains(self.client.get('/lessons/'),'Customers liked it')
        payload.update({'lesson_rows-0-DELETE':'1','lesson_rows-1-what':'Use stronger packaging'})
        self.assertEqual(self.client.post(self.url,payload).status_code,302)
        rows=initial_brief(self.food)['lesson_rows']
        self.assertEqual(len(rows),1);self.assertEqual(rows[0]['what'],'Use stronger packaging')

    def test_cause_rows_save_edit_delete_and_validate(self):
        payload={'action':'gate3_save','cause_rows-TOTAL_FORMS':'2',
                 'cause_rows-0-cause':'Supply delay','cause_rows-0-evidence':'Delivery logs',
                 'cause_rows-1-cause':'Demand','cause_rows-1-evidence':'Sales data'}
        self.assertEqual(self.client.post(self.url,payload).status_code,302)
        self.assertEqual(initial_brief(self.food)['cause_rows'],[
            {'cause':'Supply delay','evidence':'Delivery logs'},{'cause':'Demand','evidence':'Sales data'}])
        payload.update({'cause_rows-0-DELETE':'on','cause_rows-1-evidence':'Updated sales data'})
        self.assertEqual(self.client.post(self.url,payload).status_code,302)
        self.assertEqual(initial_brief(self.food)['cause_rows'],[{'cause':'Demand','evidence':'Updated sales data'}])
        self.assertEqual(Gate3.objects.get(pk=self.food.pk).cause_rows.get().position,0)
        partial={'cause_rows':[{'cause':'Draft cause'}]}
        self.assertTrue(Gate3Form(partial,food=self.food).is_valid())
        form=Gate3Form(partial,food=self.food,submission=True)
        self.assertFalse(form.is_valid());self.assertIn('cause_rows',form.errors)

    def test_legacy_lessons_migrate_without_losing_original_text(self):
        record=Gate3.objects.create(development=self.food,lesson_card='Keep this',lesson_stop='Stop that')
        migration=import_module('development.migrations.0023_gate3lessonrow')
        for _ in range(2): migration.copy_legacy_lessons(apps,SimpleNamespace(connection=connection))
        self.assertEqual(list(record.lesson_rows.values_list('kind','what')),[('continue','Keep this'),('stop','Stop that')])
        save_brief(self.food,{'lesson_rows':[LESSON]})
        record.refresh_from_db();self.assertEqual(record.lesson_card,'Keep this')
