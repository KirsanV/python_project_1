from django.core.management.base import BaseCommand
from django.utils import timezone
from mes.models import Mailing
from mes.services import send_mailing


class Command(BaseCommand):
    help = 'Send scheduled mailings'

    def handle(self, *args, **options):
        now = timezone.now()

        mailings = Mailing.objects.filter(
            start_time__lte=now,
            end_time__gte=now,
            status__in=['created', 'started']
        )

        for mailing in mailings:
            self.stdout.write(f'Sending mailing {mailing.id}')
            success_count, error_count = send_mailing(mailing)
            self.stdout.write(
                self.style.SUCCESS(
                    f'Mailing {mailing.id}: Success: {success_count}, Errors: {error_count}'
                )
            )
