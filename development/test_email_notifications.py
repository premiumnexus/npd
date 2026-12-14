from datetime import timedelta
from io import StringIO
from smtplib import SMTPAuthenticationError
from unittest.mock import patch

from django.contrib.auth.models import Group, User
from django.core import mail
from django.core.management import call_command, CommandError
from django.db import transaction
from django.test import TestCase, override_settings
from django.utils import timezone

from .models import EmailNotification, Food, STAGES
from .notifications import deliver_pending_notifications, queue_gate_notifications
from .workflow import APPROVAL_ROLES, DIRECTOR, required_approval_roles, transition


@override_settings(
    EMAIL_NOTIFICATIONS_ENABLED=True,
    EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
    DEFAULT_FROM_EMAIL='notifications@example.com',
    APPLICATION_BASE_URL='https://lime.cumongol.mn',
    EMAIL_USE_TLS=True,
    EMAIL_USE_SSL=False,
)
class EmailNotificationTests(TestCase):
    def setUp(self):
        self.editor = User.objects.create_user('editor', email='editor@example.com')
        self.approvers = {}
        for index, role in enumerate(APPROVAL_ROLES):
            user = User.objects.create_user('reviewer%s' % index, email='reviewer%s@example.com' % index)
            user.groups.add(Group.objects.get(name=role))
            self.approvers[role] = user
        self.food = Food.objects.create(name='Шинэ бүтээгдэхүүн', owner=self.editor)

    def submit(self):
        with patch('development.workflow.validate_gate', return_value=None):
            self.assertIsNone(transition(self.editor, self.food, 'submit', ''))

    def approve_all(self):
        with patch('development.workflow.validate_gate', return_value=None):
            for role in required_approval_roles(self.food.stage):
                self.assertIsNone(transition(self.approvers[role], self.food, 'approve', ''))

    def test_submissions_follow_required_role_matrix_at_every_stage(self):
        for stage, _ in STAGES:
            self.food = Food.objects.create(name='Stage %s' % stage, stage=stage, owner=self.editor)
            self.submit()
            messages = EmailNotification.objects.filter(event__food=self.food)
            self.assertEqual(set(messages.values_list('recipient', flat=True)), {
                self.approvers[role].email for role in required_approval_roles(stage)})
            self.assertIn('Your approval is required', messages.first().body)
            self.assertIn('https://lime.cumongol.mn/food/%s/' % self.food.pk, messages.first().body)
        self.assertFalse(hasattr(mail, 'outbox') and mail.outbox)

    def test_invalid_real_gate_submission_does_not_queue(self):
        self.assertIsNotNone(transition(self.editor, self.food, 'submit', ''))
        self.assertFalse(EmailNotification.objects.exists())

    def test_only_final_approval_notifies_all_active_users(self):
        spectator = User.objects.create_user('spectator', email='spectator@example.com')
        User.objects.create_user('inactive', email='inactive@example.com', is_active=False)
        self.submit()
        required = required_approval_roles(self.food.stage)
        with patch('development.workflow.validate_gate', return_value=None):
            for role in required[:-1]:
                self.assertIsNone(transition(self.approvers[role], self.food, 'approve', ''))
        self.assertEqual(EmailNotification.objects.count(), len(required))
        with patch('development.workflow.validate_gate', return_value=None):
            self.assertIsNone(transition(self.approvers[required[-1]], self.food, 'approve', ''))
        advanced = EmailNotification.objects.filter(event__action='approve')
        self.assertEqual(set(advanced.values_list('recipient', flat=True)), {
            self.editor.email, spectator.email, *(user.email for user in self.approvers.values())})
        self.assertEqual(self.food.stage, 'gate1')
        self.assertTrue(all('moved to Gate 1' in row.body for row in advanced))

    def test_final_gate_sends_completion_message(self):
        self.food.stage = 'gate3'
        self.food.save()
        self.submit()
        self.approve_all()
        self.assertTrue(self.food.completed)
        messages = EmailNotification.objects.filter(event__action='approve')
        self.assertEqual(messages.count(), 5)
        self.assertTrue(all('This process is complete.' in row.body for row in messages))

    def test_dynamic_email_membership_deduplication_and_invalid_addresses(self):
        role = required_approval_roles(self.food.stage)[0]
        changed = self.approvers[role]
        changed.email = ' NEW@example.com '
        changed.save()
        changed.groups.add(Group.objects.get(name=required_approval_roles(self.food.stage)[1]))
        duplicate = User.objects.create_user('duplicate', email='new@EXAMPLE.com')
        duplicate.groups.add(Group.objects.get(name=role))
        for username, address, active in [('blank', '', True), ('invalid', 'wrong', True),
                                           ('disabled', 'disabled@example.com', False)]:
            user = User.objects.create_user(username, email=address, is_active=active)
            user.groups.add(Group.objects.get(name=role))
        self.submit()
        recipients = set(EmailNotification.objects.values_list('recipient', flat=True))
        self.assertEqual(recipients, {'new@example.com', 'reviewer1@example.com', 'reviewer2@example.com'})
        event = self.food.gate_transitions.get(action='submit')
        queue_gate_notifications(event)
        self.assertEqual(EmailNotification.objects.count(), 3)

    def test_repeat_submit_and_return_resubmit(self):
        self.submit()
        original_count = EmailNotification.objects.count()
        self.assertIsNotNone(transition(self.editor, self.food, 'submit', ''))
        self.assertEqual(EmailNotification.objects.count(), original_count)
        role = required_approval_roles(self.food.stage)[0]
        self.assertIsNone(transition(self.approvers[role], self.food, 'return', 'Revise'))
        self.assertEqual(EmailNotification.objects.count(), original_count)
        self.submit()
        self.assertEqual(EmailNotification.objects.count(), original_count * 2)

    def test_rolled_back_workflow_does_not_leave_emails(self):
        with self.assertRaises(RuntimeError):
            with transaction.atomic():
                self.submit()
                raise RuntimeError('Rollback')
        self.food.refresh_from_db()
        self.assertEqual(self.food.review_status, 'draft')
        self.assertFalse(EmailNotification.objects.exists())

    @override_settings(EMAIL_NOTIFICATIONS_ENABLED=False)
    def test_disabled_notifications_do_not_queue(self):
        self.submit()
        self.assertFalse(EmailNotification.objects.exists())

    def test_worker_sends_private_messages_and_does_not_resend_successes(self):
        self.submit()
        self.assertEqual(deliver_pending_notifications(), (3, 0))
        self.assertEqual(len(mail.outbox), 3)
        for message in mail.outbox:
            self.assertEqual(len(message.to), 1)
            self.assertEqual(message.from_email, 'notifications@example.com')
        self.assertEqual(deliver_pending_notifications(), (0, 0))
        self.assertEqual(EmailNotification.objects.filter(sent_at__isnull=False, attempts=1).count(), 3)

    def test_worker_retries_failed_recipient_without_resending_success(self):
        self.submit()
        failed_recipient = 'reviewer0@example.com'
        original_send = mail.EmailMessage.send

        def send(message, *args, **kwargs):
            if message.to == [failed_recipient]:
                raise SMTPAuthenticationError(535, b'sensitive server response')
            return original_send(message, *args, **kwargs)

        with patch('development.notifications.EmailMessage.send', send):
            self.assertEqual(deliver_pending_notifications(), (2, 1))
        failed = EmailNotification.objects.get(recipient=failed_recipient)
        self.assertEqual(failed.last_error, 'SMTPAuthenticationError')
        self.assertGreater(failed.next_attempt_at, timezone.now())
        self.assertEqual(deliver_pending_notifications(), (0, 0))
        failed.next_attempt_at = timezone.now() - timedelta(seconds=1)
        failed.save()
        self.assertEqual(deliver_pending_notifications(), (1, 0))
        failed.refresh_from_db()
        self.assertEqual(failed.attempts, 2)
        self.assertEqual(failed.last_error, '')
        self.assertEqual(len(mail.outbox), 3)

    def test_zero_backend_result_remains_queued(self):
        self.submit()
        with patch('development.notifications.EmailMessage.send', return_value=0):
            self.assertEqual(deliver_pending_notifications(limit=1), (0, 1))
        self.assertFalse(EmailNotification.objects.filter(sent_at__isnull=False).exists())

    def test_command_delivers_and_validates_configuration(self):
        self.submit()
        output = StringIO()
        call_command('process_email_notifications', limit=1, stdout=output)
        self.assertIn('Sent: 1; failed: 0', output.getvalue())
        for values in [dict(EMAIL_NOTIFICATIONS_ENABLED=False),
                       dict(EMAIL_USE_SSL=True, EMAIL_USE_TLS=True),
                       dict(DEFAULT_FROM_EMAIL=''),
                       dict(EMAIL_BACKEND='django.core.mail.backends.smtp.EmailBackend', EMAIL_HOST='')]:
            with self.subTest(values=values), override_settings(**values), self.assertRaises(CommandError):
                call_command('process_email_notifications')

    def test_post_submission_and_approval_integration(self):
        self.client.force_login(self.editor)
        url = '/food/%s/' % self.food.pk
        with patch('development.workflow.validate_gate', return_value=None):
            self.assertEqual(self.client.post(url, {'action': 'submit'}).status_code, 302)
            self.assertEqual(EmailNotification.objects.count(), 3)
            for role in required_approval_roles('gate0'):
                self.client.force_login(self.approvers[role])
                self.assertEqual(self.client.post(url, {'action': 'approve', 'approval_role': role}).status_code, 302)
        self.food.refresh_from_db()
        self.assertEqual(self.food.stage, 'gate1')
        self.assertEqual(EmailNotification.objects.filter(event__action='approve').count(), 5)
