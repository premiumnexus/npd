from itertools import permutations
from unittest.mock import patch

from django.contrib.auth.models import AnonymousUser, Group, User
from django.test import TestCase

from .models import Food, GateApproval, STAGES
from .workflow import APPROVAL_ROLES, CORE_APPROVAL_ROLES, DIRECTOR, context, transition
from .launch import CheckpointForm
from .test_gate3_decision import REMOVE_DECISION


class OpenGatePermissionsTests(TestCase):
    def setUp(self):
        self.editor = User.objects.create_user('editor')
        self.approvers = {}
        for index, role in enumerate(APPROVAL_ROLES):
            user = User.objects.create_user('approver%s' % index)
            user.groups.add(Group.objects.get(name=role))
            self.approvers[role] = user
        self.food = Food.objects.create(name='Open process', owner=self.editor)
        self.client.force_login(self.editor)

    def test_every_signed_in_user_can_edit_each_gate_including_review(self):
        for stage, _ in STAGES:
            for review in ('draft', 'qa', 'manager', 'director'):
                self.food.stage, self.food.review_status = stage, review
                self.food.save()
                rights = context(self.editor, self.food)
                self.assertTrue(rights['editable'])
                response = self.client.get('/food/%s/' % self.food.pk)
                self.assertEqual(response.status_code, 200)
                self.assertTrue(response.context['editable'])
                self.assertFalse(rights['can_decide'])

    def test_anonymous_and_completed_are_locked(self):
        self.assertFalse(context(AnonymousUser(), self.food)['editable'])
        self.food.completed = True
        self.assertFalse(context(self.editor, self.food)['editable'])

    @patch('development.workflow.validate_gate', return_value=None)
    def test_stage_specific_approvals_required_in_any_order(self, validation):
        for stage, _ in STAGES:
            required=CORE_APPROVAL_ROLES+((DIRECTOR,) if stage in ('gate2','gate3') else ())
            for order in permutations(required):
                food = Food.objects.create(name='Approval order', owner=self.editor, stage=stage)
                self.assertIsNone(transition(self.editor, food, 'submit', ''))
                self.assertEqual(food.stage, stage)
                for index, role in enumerate(order):
                    self.assertIsNone(transition(self.approvers[role], food, 'approve', 'Reviewed'))
                    if index < len(required)-1:
                        self.assertEqual(food.stage, stage)
                        self.assertFalse(food.completed)
                if stage == 'gate3':
                    self.assertTrue(food.completed)
                else:
                    self.assertEqual(food.stage, [key for key, _ in STAGES][[key for key, _ in STAGES].index(stage)+1])
                self.assertEqual(food.gate_approvals.filter(stage=stage).count(),len(required))

    @patch('development.workflow.validate_gate', return_value=None)
    def test_no_role_spoofing_duplicate_approval_or_superuser_bypass(self, validation):
        transition(self.editor, self.food, 'submit', '')
        admin = User.objects.create_superuser('admin')
        for user in (self.editor, admin):
            self.assertIsNotNone(transition(user, self.food, 'approve', '', role=APPROVAL_ROLES[0]))
        first = self.approvers[APPROVAL_ROLES[0]]
        self.assertIsNotNone(transition(first, self.food, 'approve', '', role=APPROVAL_ROLES[1]))
        self.assertIsNone(transition(first, self.food, 'approve', ''))
        self.assertIsNotNone(transition(first, self.food, 'approve', ''))
        self.assertEqual(self.food.gate_approvals.count(), 1)

    def test_save_during_review_clears_approvals_and_persists_fields(self):
        self.food.stage, self.food.review_status = 'gate3', 'manager'
        self.food.save()
        GateApproval.objects.create(food=self.food, stage='gate3', role=APPROVAL_ROLES[0], actor=self.approvers[APPROVAL_ROLES[0]])
        response = self.client.post('/food/%s/' % self.food.pk, {'action':'gate3_save','lesson_rows-TOTAL_FORMS':'1',
            'lesson_rows-0-kind':'continue','lesson_rows-0-what':'Updated lesson','lesson_rows-0-why':'Better quality','lesson_rows-0-tag':'issue'})
        self.assertEqual(response.status_code, 302)
        self.assertFalse(self.food.gate_approvals.exists())
        self.food.refresh_from_db()
        self.assertEqual(self.food.stage, 'gate3')
        from .gate3 import initial_brief
        self.assertEqual(initial_brief(self.food)['lesson_rows'][0]['what'], 'Updated lesson')

    def test_launch_fields_and_partial_saves_open_to_everyone(self):
        self.food.stage = 'launch'
        self.food.save()
        form = CheckpointForm({'actual_apsd':'12'}, day=7, food=self.food, user=self.editor)
        for key in ('checked_date','sample_weight_g','complaints_count','actual_apsd','report'):
            self.assertFalse(form.fields[key].disabled)
        self.assertTrue(form.is_valid(), form.errors)
        response = self.client.post('/food/%s/' % self.food.pk, {'action':'checkpoint_save','day':'7','actual_apsd':'12'})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.food.launch_checkpoints.get(day=7).sales_snapshot, 12)

    def test_real_validation_blocks_submission(self):
        self.assertIsNotNone(transition(self.editor, self.food, 'submit', ''))
        self.assertEqual(self.food.review_status, 'draft')

    def test_gate3_approval_buttons_and_completion_through_http(self):
        from .gate3 import save_brief
        save_brief(self.food,{**REMOVE_DECISION,'complaints':0,'lesson_rows':[{'kind':'continue','what':'Keep checks','why':'Better quality','tag':'issue'}]})
        self.food.stage = 'gate3'
        self.food.save()
        url = '/food/%s/' % self.food.pk
        self.assertEqual(self.client.post(url, {'action':'submit'}).status_code, 302)
        for index, role in enumerate(APPROVAL_ROLES):
            self.client.force_login(self.approvers[role])
            response = self.client.get(url)
            self.assertTrue(response.context['can_decide'])
            self.assertContains(response, 'name="approval_role"')
            self.assertEqual(self.client.post(url, {'action':'approve','approval_role':role}).status_code, 302)
            self.food.refresh_from_db()
            self.assertEqual(self.food.completed,index == len(APPROVAL_ROLES)-1)

    def test_multiple_roles_require_separate_explicit_approvals(self):
        from .gate3 import save_brief
        save_brief(self.food,{**REMOVE_DECISION,'complaints':0,'lesson_rows':[{'kind':'continue','what':'Keep checks','why':'Better quality','tag':'issue'}]})
        self.food.stage, self.food.review_status = 'gate3', 'manager'
        self.food.save()
        self.editor.groups.add(*(Group.objects.get(name=role) for role in APPROVAL_ROLES))
        self.assertIsNotNone(transition(self.editor, self.food, 'approve', ''))
        self.assertFalse(self.food.gate_approvals.exists())
        self.assertIsNone(transition(self.editor, self.food, 'approve', '', role=APPROVAL_ROLES[0]))
        self.assertEqual(self.food.gate_approvals.count(), 1)
        self.assertFalse(self.food.completed)

    @patch('development.workflow.validate_gate', return_value=None)
    def test_return_clears_approvals(self, validation):
        transition(self.editor, self.food, 'submit', '')
        first = self.approvers[APPROVAL_ROLES[0]]
        transition(first, self.food, 'approve', '')
        self.assertIsNotNone(transition(first, self.food, 'return', ''))
        self.assertIsNone(transition(first, self.food, 'return', 'Revise'))
        self.assertFalse(self.food.gate_approvals.exists())
        self.assertEqual(self.food.review_status, 'draft')
