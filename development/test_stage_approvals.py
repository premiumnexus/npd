from datetime import date
from unittest.mock import patch

from django.contrib.auth.models import Group,User
from django.test import TestCase

from .models import Food,GateApproval,LaunchCheckpoint,LaunchDecision,STAGES
from .workflow import (NPD_MANAGER,MANAGER,HEAD_OF_PRODUCTION,DIRECTOR,
                       approval_status,context,required_approval_roles,transition)


EXPECTED={
    'gate0':(NPD_MANAGER,MANAGER,HEAD_OF_PRODUCTION),
    'gate1':(NPD_MANAGER,MANAGER,HEAD_OF_PRODUCTION),
    'gate2':(NPD_MANAGER,MANAGER,HEAD_OF_PRODUCTION,DIRECTOR),
    'launch':(NPD_MANAGER,MANAGER,HEAD_OF_PRODUCTION),
    'gate3':(NPD_MANAGER,MANAGER,HEAD_OF_PRODUCTION,DIRECTOR),
}


class StageApprovalTests(TestCase):
    def setUp(self):
        self.editor=User.objects.create_user('stage-editor')
        self.users={}
        for index,role in enumerate((NPD_MANAGER,MANAGER,HEAD_OF_PRODUCTION,DIRECTOR)):
            user=User.objects.create_user('stage-reviewer-%s'%index)
            user.groups.add(Group.objects.get(name=role))
            self.users[role]=user

    def food(self,stage):
        return Food.objects.create(name='Stage approvals',owner=self.editor,stage=stage,review_status='manager')

    def test_exact_matrix_and_approval_panels_for_all_stages(self):
        for stage,_ in STAGES:
            food=self.food(stage)
            self.assertEqual(required_approval_roles(stage),EXPECTED[stage])
            self.assertEqual(tuple(row['role'] for row in approval_status(food)),EXPECTED[stage])
            self.client.force_login(self.users[HEAD_OF_PRODUCTION])
            response=self.client.get('/food/%s/'%food.pk)
            self.assertTrue(response.context['can_decide'])
            self.assertEqual(response.context['required_approval_count'],len(EXPECTED[stage]))
            self.assertContains(response,'Waiting for %s approvals'%len(EXPECTED[stage]))
            self.assertContains(response,'Head of Production: Pending')
            director=context(self.users[DIRECTOR],food)
            self.assertEqual(director['can_decide'],stage in ('gate2','gate3'))
            self.assertEqual(director['can_return'],stage in ('gate2','gate3'))

    @patch('development.workflow.validate_gate',return_value=None)
    def test_director_cannot_approve_or_return_gate0_gate1_or_launch(self,validation):
        for stage in ('gate0','gate1','launch'):
            food=self.food(stage)
            self.assertIsNotNone(transition(self.users[DIRECTOR],food,'approve','',role=DIRECTOR))
            self.assertIsNotNone(transition(self.users[DIRECTOR],food,'return','Revise'))
            self.assertEqual(food.stage,stage)
            self.assertFalse(food.gate_approvals.exists())
            self.assertTrue(context(self.users[DIRECTOR],food)['editable'])

    @patch('development.workflow.validate_gate',return_value=None)
    def test_existing_director_approval_does_not_replace_production_approval(self,validation):
        for stage in ('gate0','gate1','gate2','launch','gate3'):
            food=self.food(stage)
            # These approvals could exist from the previous policy.
            for role in (NPD_MANAGER,MANAGER,DIRECTOR):
                GateApproval.objects.create(food=food,stage=stage,role=role,actor=self.users[role])
            status=approval_status(food)
            self.assertEqual([row['role'] for row in status if not row['approved']],[HEAD_OF_PRODUCTION])
            self.assertIsNone(transition(self.users[HEAD_OF_PRODUCTION],food,'approve',''))
            if stage=='gate3': self.assertTrue(food.completed)
            else: self.assertNotEqual(food.stage,stage)

    @patch('development.workflow.validate_gate',return_value=None)
    def test_gate2_and_gate3_cannot_finish_without_director(self,validation):
        for stage in ('gate2','gate3'):
            food=self.food(stage)
            for role in (NPD_MANAGER,MANAGER,HEAD_OF_PRODUCTION):
                self.assertIsNone(transition(self.users[role],food,'approve',''))
            self.assertEqual(food.stage,stage)
            self.assertFalse(food.completed)
            self.assertIsNone(transition(self.users[DIRECTOR],food,'approve',''))
            self.assertTrue(food.completed if stage=='gate3' else food.stage=='launch')

    def test_launch_moves_to_gate3_with_three_core_roles_without_director(self):
        food=self.food('launch')
        food.review_status='draft';food.save()
        for day in (7,14,30):
            LaunchCheckpoint.objects.create(development=food,day=day,checked_date=date(2026,11,30),
                                            sample_weight_g=100,sample_result='within',complaints_count=0)
        LaunchDecision.objects.create(development=food,decision='continue')
        self.client.force_login(self.editor)
        url='/food/%s/'%food.pk
        self.assertEqual(self.client.post(url,{'action':'submit'}).status_code,302)
        food.refresh_from_db();self.assertEqual(food.review_status,'manager')
        for index,role in enumerate((NPD_MANAGER,MANAGER,HEAD_OF_PRODUCTION)):
            self.client.force_login(self.users[role])
            self.assertEqual(self.client.post(url,{'action':'approve','approval_role':role}).status_code,302)
            food.refresh_from_db()
            self.assertEqual(food.stage,'gate3' if index==2 else 'launch')
        self.assertEqual(food.gate_approvals.filter(stage='launch').count(),3)
        self.assertFalse(food.gate_approvals.filter(stage='launch',role=DIRECTOR).exists())
