from django.core.mail import send_mail
from django.utils import timezone
from .models import MailingAttempt


def send_mailing(mailing):
    success_count = 0
    error_count = 0

    for client in mailing.clients.all():
        try:
            send_mail(
                subject=mailing.message.subject,
                message=mailing.message.body,
                from_email=None,
                recipient_list=[client.email],
                fail_silently=False,
            )

            MailingAttempt.objects.create(
                mailing=mailing,
                status='success',
                server_response='Письмо успешно отправлено'
            )
            success_count += 1

        except Exception as e:
            MailingAttempt.objects.create(
                mailing=mailing,
                status='failed',
                server_response=str(e)
            )
            error_count += 1

    if success_count > 0 and mailing.status != 'started':
        mailing.status = 'started'
        mailing.save()

    if mailing.end_time <= timezone.now():
        mailing.status = 'completed'
        mailing.save()

    return success_count, error_count
