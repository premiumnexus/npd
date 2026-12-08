import tempfile

from django.contrib.auth.models import User,Group
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase

from .models import Food,Gate3,Gate3File
from .gate3 import Gate3Form,initial_brief,save_brief,save_slot_file
from .gate3_typed import DECISIONS
from .workflow import transition,APPROVAL_ROLES
from .test_gate0_pricing import FormNestingParser

REMOVE_DECISION={'decision':'remove','discontinue_date':'2026-12-15','remaining_stock_plan':'Return unused materials and packaging'}
LESSONS=[{'kind':'continue','what':'Keep checks','why':'Consistent quality','tag':'issue'}]


class Gate3DecisionTests(TestCase):
    def setUp(self):
        media=tempfile.TemporaryDirectory();self.addCleanup(media.cleanup)
        override=self.settings(MEDIA_ROOT=media.name);override.enable();self.addCleanup(override.disable)
        self.user=User.objects.create_user('decision-editor')
        self.food=Food.objects.create(name='Decision review',owner=self.user,stage='gate3')
        self.url='/food/%s/'%self.food.pk
        self.client.force_login(self.user)

    def form(self,data):
        return Gate3Form({'complaints':'0','lesson_rows':LESSONS,**data},food=self.food,submission=True)

    def handover_file(self):
        return save_slot_file(self.food,self.user,'G3-F4',SimpleUploadedFile('form13.pdf',b'package'))

    def test_section_order_numbering_and_existing_checks(self):
        html=self.client.get(self.url).content.decode()
        section=html.split('<fieldset class="gate0-identity gate3-decision"',1)[1].split('</fieldset>',1)[0]
        self.assertIn('<legend>Шийдвэр ба шилжүүлэлт</legend>',section)
        self.assertIn('<small><em>Цаашид юу хийх вэ?</em></small>',section)
        positions=[section.index('class="field-number">6.%s</span>'%n) for n in range(1,14)]
        self.assertEqual(positions,sorted(positions))
        self.assertNotIn('3.11',html)
        for number in range(1,14):
            self.assertEqual(section.count('class="field-number">6.%s</span>'%number),1)
        self.assertEqual(html.count('id="file-G3-F4"'),1)
        self.assertNotIn('id="file-G3-F3"',section)
        self.assertLess(html.index('class="gate0-identity gate3-lessons"'),html.index('class="gate0-identity gate3-decision"'))
        form=Gate3Form(food=self.food)
        self.assertEqual(list(form.fields['decision'].choices),[('','---------')]+DECISIONS)
        for number,key in enumerate(Gate3Form.handover_keys,2):
            self.assertTrue(form.fields[key].disabled)
            self.assertEqual(form.fields[key].gate_number,'6.%s'%number)
        parser=FormNestingParser();parser.feed(html);self.assertFalse(parser.nested)

    def test_decision_required_for_review_but_partial_drafts_allowed(self):
        self.assertTrue(Gate3Form({},food=self.food).is_valid())
        form=self.form({})
        self.assertFalse(form.is_valid());self.assertIn('decision',form.errors)
        form=self.form({'decision':'unknown'})
        self.assertFalse(form.is_valid());self.assertIn('decision',form.errors)

    def test_expansion_requires_count_date_and_handover(self):
        self.handover_file()
        data={'decision':'expand','expansion_store_count':'12','expansion_date':'2026-12-12','handover_package':'Form 13 package'}
        self.assertTrue(self.form(data).is_valid())
        for key in ('expansion_store_count','expansion_date','handover_package'):
            incomplete={**data};incomplete.pop(key)
            form=self.form(incomplete)
            self.assertFalse(form.is_valid());self.assertIn(key,form.errors)
        form=self.form({**data,'expansion_store_count':'0'})
        self.assertFalse(form.is_valid());self.assertIn('expansion_store_count',form.errors)

    def test_improvement_requires_at_least_one_complete_action(self):
        self.handover_file()
        base={'decision':'improve','handover_package':'Form 13 package'}
        row={'what':'Improve sealing','who':'QA','when':'2026-12-12'}
        form=self.form(base)
        self.assertFalse(form.is_valid());self.assertIn('improvement_actions',form.errors)
        for key in row:
            incomplete={**row};incomplete.pop(key)
            form=self.form({**base,'improvement_actions':[incomplete]})
            self.assertFalse(form.is_valid());self.assertIn('improvement_actions',form.errors)
        self.assertTrue(self.form({**base,'improvement_actions':[row]}).is_valid())

    def test_removal_requires_date_and_stock_plan_but_no_handover(self):
        form=self.form(REMOVE_DECISION)
        self.assertTrue(form.is_valid(),form.errors)
        for key in ('discontinue_date','remaining_stock_plan'):
            incomplete={**REMOVE_DECISION};incomplete.pop(key)
            form=self.form(incomplete)
            self.assertFalse(form.is_valid());self.assertIn(key,form.errors)

    def test_continue_requires_description_and_own_handover_file(self):
        data={'decision':'continue','handover_package':'Form 13 package'}
        save_slot_file(self.food,self.user,'G3-F3',SimpleUploadedFile('complaints.txt',b'register'))
        self.assertFalse(self.form(data).is_valid())
        other=Food.objects.create(name='Other process',owner=self.user,stage='gate3')
        save_slot_file(other,self.user,'G3-F4',SimpleUploadedFile('other.pdf',b'other package'))
        self.assertFalse(self.form(data).is_valid())
        file=self.handover_file();file.full_clean()
        self.assertTrue(self.form(data).is_valid())
        self.assertFalse(self.form({'decision':'continue'}).is_valid())

    def test_action_rows_save_edit_and_remove_without_completing_process(self):
        data={'action':'gate3_save','decision':'improve','improvement_actions-TOTAL_FORMS':'2',
              'improvement_actions-0-what':'Seal better','improvement_actions-0-who':'QA','improvement_actions-0-when':'2026-12-12',
              'improvement_actions-1-what':'Check labels','improvement_actions-1-who':'NPD','improvement_actions-1-when':'2026-12-13'}
        self.assertEqual(self.client.post(self.url,data).status_code,302)
        self.assertEqual(len(initial_brief(self.food)['improvement_actions']),2)
        data.update({'improvement_actions-0-DELETE':'1','improvement_actions-1-who':'Marketing'})
        self.assertEqual(self.client.post(self.url,data).status_code,302)
        rows=initial_brief(self.food)['improvement_actions']
        self.assertEqual(len(rows),1);self.assertEqual(rows[0]['who'],'Marketing')
        self.food.refresh_from_db();self.assertFalse(self.food.completed)

    def test_inactive_branch_values_are_preserved_and_cannot_be_overwritten(self):
        save_brief(self.food,{'decision':'expand','expansion_store_count':12,'expansion_date':'2026-12-12'})
        response=self.client.post(self.url,{'action':'gate3_save',**REMOVE_DECISION,'expansion_store_count':'999'})
        self.assertEqual(response.status_code,302)
        self.assertEqual(Gate3.objects.get(development=self.food).expansion_store_count,12)

    def test_approval_rechecks_handover_file(self):
        save_brief(self.food,{'decision':'continue','handover_package':'Form 13','complaints':0,'lesson_rows':LESSONS})
        self.assertIsNotNone(transition(self.user,self.food,'submit',''))
        self.handover_file()
        self.assertIsNone(transition(self.user,self.food,'submit',''))
        self.food.gate3_files.filter(slot_code='G3-F4').delete()
        self.user.groups.add(Group.objects.get(name=APPROVAL_ROLES[0]))
        self.assertIsNotNone(transition(self.user,self.food,'approve',''))
        self.assertFalse(self.food.gate_approvals.exists())

    def test_handover_file_upload_and_authenticated_download(self):
        response=self.client.post(self.url,{'action':'slot_upload','slot':'G3-F4',
            'slot_file':SimpleUploadedFile('form13.pdf',b'handover package')})
        self.assertEqual(response.status_code,302)
        record=self.food.gate3_files.get(slot_code='G3-F4')
        record.full_clean()
        response=self.client.get(record.download_url)
        self.assertEqual(b''.join(response.streaming_content),b'handover package')
        response.close()
        self.client.logout()
        self.assertEqual(self.client.get(record.download_url).status_code,302)
