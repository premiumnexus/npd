# Gate notification emails

Email addresses come from each active Django user's **Хувийн мэдээлэл → Email address** (`auth_user.email`). Group membership and email addresses are read for every new notification event. Nothing is hardcoded by user ID or group ID. Each unique valid address receives one individual email per event; inactive users and missing/invalid addresses are excluded.

- Successful submission queues approval requests for the roles required by that gate. Validation failures, draft saves and duplicate submissions queue no emails.
- The existing policy requires NPD Product Manager, Fresh Food Manager and Head of Production at every stage. Merchandising Director is additionally required at Gate 2 and Gate 3.
- The final required approval queues a next-gate email to all active users with valid email addresses, including users without a group. Intermediate approvals queue no emails.
- The last approval at Gate 3 sends a process-completed message to all active users, since there is no next gate.
- Returning a gate does not send email. Resubmission creates fresh approval requests.

Emails include the product, process ID, stage and a link to the process. The normal sign-in and access rules apply to the link. Recipient addresses are captured at the time of the event, so later profile edits apply to future events. Queued messages describe that event even if the process subsequently changes.

## SMTP settings

Set the variables documented in `.env.example` in both the web application and the email worker's environment. Native Python runs do not automatically read `.env`; Docker Compose passes these variables to both services.

The existing CU Mongol PP service uses `smtp.office365.com`, port `587`, STARTTLS, and sender/login `noreply@cumongol.mn`. The local ignored `.env` (Compose) and `config/local_settings.py` (native Python) have been configured from that project's SMTP settings without adding its password to tracked files. Both files are excluded from Docker images. Production must receive the same settings through its environment or secret store. The application reads only the mail settings and application URL from `config/local_settings.py`; environment variables take precedence.

Connection, TLS and authentication with the existing PP credential were verified from this workspace on December 3, 2026. No message was sent during that check; inbox delivery still needs a workflow acceptance check after deployment.

```ini
EMAIL_NOTIFICATIONS_ENABLED=1
APPLICATION_BASE_URL=https://lime.cumongol.mn
EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
EMAIL_HOST=<your SMTP hostname>
EMAIL_PORT=587
EMAIL_HOST_USER=<SMTP username, if required>
EMAIL_HOST_PASSWORD=<SMTP password, if required>
EMAIL_USE_TLS=1
EMAIL_USE_SSL=0
EMAIL_TIMEOUT=10
DEFAULT_FROM_EMAIL=<sender email address authorized by your SMTP service>
```

For implicit SSL on port 465, set `EMAIL_USE_TLS=0` and `EMAIL_USE_SSL=1`. For an approved internal relay without encryption, set both to `0` and use its assigned port. Keep credentials out of source control. The email's Open process link is fixed to `https://lime.cumongol.mn/food/<process-id>/` and does not use `APPLICATION_BASE_URL`. Links in already queued emails are unchanged.

Notifications are disabled by default. Disabled events are not queued or backfilled when enabled later. Both the enabled flag and a running worker are required for delivery.

This workspace's private local configuration enables notifications. Restart the web application after configuring it and run the worker as described below. For tests that should not queue notifications, set `EMAIL_NOTIFICATIONS_ENABLED=0` in the test shell; email-specific tests override this setting themselves.

## Start delivery

Apply the new migration before restarting the web application and starting the worker:

```text
python manage.py migrate
python manage.py check
python manage.py process_email_notifications --watch
```

Run the last command as a separate supervised service with the same environment, working directory and database as the web app. It checks every 30 seconds by default. Alternatively, schedule `python manage.py process_email_notifications` once per minute. Use one worker for SQLite development; PostgreSQL supports overlapping workers with row locks.

For the local Docker setup, configure `.env`, build the image and run migrations before enabling the worker:

```text
docker compose build
docker compose run --rm web python manage.py migrate
docker compose --profile email up -d
```

The existing Compose setup is for local development; use the deployment's normal service supervisor on the production server.

## Delivery and verification

The outbox is stored in the database in the same transaction as the gate transition. The worker only sees committed events, so a rolled-back submission cannot send mail. Sending takes place outside the web request. SMTP failures remain queued with a retry delay of 5 minutes per attempt, capped at 60 minutes. Successfully sent recipients are not retried. Each run processes at most 100 emails by default (`--limit` changes this).

Administrators can inspect **Email notifications** in Django admin for sent time, attempt count, next attempt and error type. A missing-recipient event writes a warning to the application log. SMTP acceptance is recorded as sent; this does not confirm inbox delivery. Delivery is at least once: a worker crash after SMTP accepts an email but before the database commits can cause a duplicate on retry.

For a local preview, use `EMAIL_BACKEND=django.core.mail.backends.console.EmailBackend` with a valid sender address, enable notifications and run the worker. This prints messages without contacting SMTP. For a live acceptance check, configure the real SMTP host, ensure active users have email addresses and the approvers have the required groups, then submit a valid gate and approve each required role. Verify approvers receive requests and all active users receive the advance/completion message. Live SMTP delivery requires the actual server settings and has not been verified by automated tests.

SMTP configuration follows [Django's email documentation](https://docs.djangoproject.com/en/4.2/topics/email/).
