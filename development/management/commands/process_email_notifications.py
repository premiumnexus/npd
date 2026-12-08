import time

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.core.validators import validate_email
from django.core.exceptions import ValidationError
from django.db import close_old_connections

from development.notifications import deliver_pending_notifications


class Command(BaseCommand):
    help = 'Deliver queued gate emails, retrying failures after their retry delay.'

    def add_arguments(self, parser):
        parser.add_argument('--limit', type=int, default=100)
        parser.add_argument('--watch', action='store_true', help='Run continuously as a background service.')
        parser.add_argument('--interval', type=int, default=30, help='Seconds between batches in watch mode.')

    def handle(self, *args, **options):
        if options['limit'] < 1 or options['interval'] < 1:
            raise CommandError('Limit and interval must be positive.')
        if not settings.EMAIL_NOTIFICATIONS_ENABLED:
            raise CommandError('Set EMAIL_NOTIFICATIONS_ENABLED=1 before starting email delivery.')
        if settings.EMAIL_USE_TLS and settings.EMAIL_USE_SSL:
            raise CommandError('Enable either EMAIL_USE_TLS or EMAIL_USE_SSL, not both.')
        if settings.EMAIL_BACKEND == 'django.core.mail.backends.smtp.EmailBackend' and not settings.EMAIL_HOST:
            raise CommandError('Set EMAIL_HOST before starting SMTP delivery.')
        try:
            validate_email(settings.DEFAULT_FROM_EMAIL)
        except ValidationError:
            raise CommandError('Set DEFAULT_FROM_EMAIL to a valid sender address.')
        while True:
            close_old_connections()
            sent, failed = deliver_pending_notifications(options['limit'])
            self.stdout.write('Sent: %s; failed: %s' % (sent, failed))
            if not options['watch']:
                if failed:
                    raise CommandError('Failed messages remain queued for retry. See Email notifications in admin.')
                return
            time.sleep(options['interval'])
