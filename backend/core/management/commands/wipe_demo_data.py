from django.apps import apps
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from core.demo_data import SCHOOL_DATA, delete_school_data


class Command(BaseCommand):
    help = (
        "Deletes every non-superuser account and all academic/demo data "
        "(students, guardians, teachers, sections, terms, grades, "
        "attendance, invoices, announcements). Superuser accounts are kept. "
        "Run this once, before real users touch a database that was set up "
        "with seed_db.py/seed.py demo data - never against real data."
    )

    def add_arguments(self, parser):
        parser.add_argument('--yes', action='store_true', help='Skip the confirmation prompt.')

    def handle(self, *args, **options):
        User = get_user_model()
        non_superusers = User.objects.exclude(is_superuser=True)

        counts = {'Non-superuser accounts': non_superusers.count()}
        for label in SCHOOL_DATA:
            model = apps.get_model(label)
            counts[str(model._meta.verbose_name_plural)] = model.objects.count()

        self.stdout.write(self.style.WARNING('This will PERMANENTLY delete:'))
        for label, count in counts.items():
            self.stdout.write(f'  {label}: {count}')
        self.stdout.write(self.style.WARNING('Superuser accounts are kept as-is.'))

        if not options['yes']:
            confirm = input("\nType 'yes' to permanently delete the above: ")
            if confirm != 'yes':
                raise CommandError('Aborted - nothing was deleted.')

        delete_school_data()

        self.stdout.write(self.style.SUCCESS('Done. Only superuser accounts remain.'))
