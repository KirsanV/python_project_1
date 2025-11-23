from django.core.management.base import BaseCommand
from django.contrib.auth.models import Group, Permission
from django.contrib.contenttypes.models import ContentType
from mes.models import Client, Message, Mailing


class Command(BaseCommand):
    help = 'Create Managers group with appropriate permissions'

    def handle(self, *args, **options):
        managers_group, created = Group.objects.get_or_create(name='Managers')

        if created:
            self.stdout.write(self.style.SUCCESS('Группа Managers создана'))
        else:
            self.stdout.write('Группа Managers уже существует')

        models = [Client, Message, Mailing]
        permissions_added = 0

        for model in models:
            content_type = ContentType.objects.get_for_model(model)

            view_permission, v_created = Permission.objects.get_or_create(
                content_type=content_type,
                codename=f'view_{model.__name__.lower()}',
                defaults={'name': f'Can view {model.__name__.lower()}'}
            )
            managers_group.permissions.add(view_permission)
            permissions_added += 1

            if v_created:
                self.stdout.write(f'Создано право: view_{model.__name__.lower()}')

        managers_group.save()
        self.stdout.write(
            self.style.SUCCESS(
                f'Группа Managers настроена. Добавлено прав: {permissions_added}'
            )
        )
