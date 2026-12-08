"""Persistent workflow emails; no SMTP calls are made during gate changes."""
import logging
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.mail import EmailMessage
from django.core.validators import validate_email
from django.db import connection
from django.urls import reverse
from django.utils import timezone

from .db import write_transaction
from .models import EmailNotification, STAGES
from .workflow import required_approval_roles

logger = logging.getLogger(__name__)


def queue_gate_notifications(event):
    if not settings.EMAIL_NOTIFICATIONS_ENABLED:
        return
    users = get_user_model().objects.filter(is_active=True).exclude(email='')
    stage_labels = dict(STAGES)
    food = event.food
    if event.action == 'submit':
        roles = required_approval_roles(event.to_stage)
        users = users.filter(groups__name__in=roles)
        subject = 'Approval required: %s — %s' % (food.name, event.to_stage)
        message = ('The required fields have passed validation. Your approval is required.\n'
                   'Required roles: %s' % ', '.join(roles))
    elif event.action == 'approve' and (event.from_stage != event.to_stage or event.completed):
        if event.completed:
            subject = 'Process completed: %s' % food.name
            message = 'All required approvers approved the final gate. This process is complete.'
        else:
            subject = 'Next gate: %s — %s' % (food.name, event.to_stage)
            message = 'All required approvers approved %s. The process has moved to %s.' % (
                stage_labels[event.from_stage], stage_labels[event.to_stage])
    else:
        return
    url = settings.APPLICATION_BASE_URL + reverse('detail', args=[food.pk])
    body = 'Product: %s\nProcess ID: %s\nGate: %s\n\n%s\n\nOpen process: %s\n' % (
        food.name, food.pk, stage_labels[event.to_stage], message, url)
    # User.email is the email field under Django admin's personal information.
    # Resolve membership and addresses for each event, never from a static list.
    addresses = set()
    for address in users.values_list('email', flat=True):
        address = address.strip().lower()
        try:
            validate_email(address)
        except ValidationError:
            continue
        addresses.add(address)
    if not addresses:
        logger.warning('No eligible email recipients for gate event %s', event.pk)
    subject = ' '.join(subject.splitlines())[:255]
    for address in sorted(addresses):
        EmailNotification.objects.get_or_create(
            event=event, recipient=address, defaults={'subject': subject, 'body': body})


def deliver_pending_notifications(limit=100):
    """Send committed outbox rows; failed deliveries remain available for retry."""
    ids = list(EmailNotification.objects.filter(
        sent_at__isnull=True, next_attempt_at__lte=timezone.now()
    ).values_list('pk', flat=True)[:limit])
    sent = failed = 0
    for notification_id in ids:
        # Serialize delivery for each row even when multiple workers overlap.
        with write_transaction():
            rows = EmailNotification.objects.filter(
                pk=notification_id, sent_at__isnull=True, next_attempt_at__lte=timezone.now())
            rows = rows.select_for_update(skip_locked=True) if connection.features.has_select_for_update_skip_locked else rows.select_for_update()
            notification = rows.first()
            if notification is None:
                continue
            notification.attempts += 1
            try:
                result = EmailMessage(notification.subject, notification.body,
                                      settings.DEFAULT_FROM_EMAIL, [notification.recipient]).send()
                if result != 1:
                    raise RuntimeError('Email backend did not accept the message')
            except Exception as error:
                # SMTP errors may contain credentials or addresses. Store only the type.
                notification.last_error = type(error).__name__
                notification.next_attempt_at = timezone.now() + timedelta(
                    minutes=min(5 * notification.attempts, 60))
                logger.warning('Email notification %s failed (%s)', notification.pk, notification.last_error)
                failed += 1
            else:
                notification.sent_at = timezone.now()
                notification.last_error = ''
                sent += 1
            notification.save(update_fields=['attempts', 'sent_at', 'last_error', 'next_attempt_at'])
    return sent, failed
