from django.contrib.auth.models import Permission, User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import Food, Gate0File, GateTransition


class DevelopmentAdminDeletionTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_superuser('delete-admin')
        self.food = Food.objects.create(name='Test development', owner=self.user)
        self.other = Food.objects.create(name='Keep development', owner=self.user)
        self.transition = GateTransition.objects.create(
            food=self.food, action='created', to_stage='gate0',
            occurred_at=timezone.now(), actor=self.user,
        )
        self.file = Gate0File.objects.create(
            development=self.food, slot_code='G0-F1',
            file='activities/test/evidence.pdf', original_filename='evidence.pdf',
        )
        self.url = reverse('admin:development_food_delete', args=[self.food.pk])
        self.client.force_login(self.user)

    def assert_deleted(self):
        self.assertFalse(Food.objects.filter(pk=self.food.pk).exists())
        self.assertFalse(GateTransition.objects.filter(pk=self.transition.pk).exists())
        self.assertFalse(Gate0File.objects.filter(pk=self.file.pk).exists())
        self.assertTrue(Food.objects.filter(pk=self.other.pk).exists())
        self.assertTrue(User.objects.filter(pk=self.user.pk).exists())

    def test_superuser_can_confirm_and_delete_development_with_history_and_files(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.context['perms_lacking'])
        self.assertTrue(Food.objects.filter(pk=self.food.pk).exists())
        response = self.client.post(self.url, {'post': 'yes'})
        self.assertEqual(response.status_code, 302)
        self.assert_deleted()

    def test_bulk_deletion_includes_related_history_and_files(self):
        url = reverse('admin:development_food_changelist')
        data = {'action': 'delete_selected', '_selected_action': [self.food.pk]}
        response = self.client.post(url, data)
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.context['perms_lacking'])
        response = self.client.post(url, {**data, 'post': 'yes'})
        self.assertEqual(response.status_code, 302)
        self.assert_deleted()

    def test_standalone_audit_and_file_deletion_remain_blocked(self):
        for model, pk in [('gatetransition', self.transition.pk), ('gate0file', self.file.pk)]:
            url = reverse('admin:development_%s_delete' % model, args=[pk])
            self.assertEqual(self.client.post(url, {'post': 'yes'}).status_code, 403)

    def test_staff_delete_permission_does_not_bypass_related_permissions(self):
        staff = User.objects.create_user('delete-staff', is_staff=True)
        staff.user_permissions.add(Permission.objects.get(codename='delete_food'))
        self.client.force_login(staff)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context['perms_lacking'])
        self.assertEqual(self.client.post(self.url, {'post': 'yes'}).status_code, 403)
        self.assertTrue(Food.objects.filter(pk=self.food.pk).exists())
