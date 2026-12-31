from django.core.management.base import BaseCommand
from finance.services import invoices_due_a_reminder, send_fee_reminders
from schools.models import SchoolConfig


class Command(BaseCommand):
    help = "Daily job: reminds guardians about invoices due soon or overdue, if the school turned this on in Settings."

    def handle(self, *args, **options):
        if not SchoolConfig.current().auto_fee_reminders:
            self.stdout.write('Automatic fee reminders are turned off in Settings.')
            return
        result = send_fee_reminders(invoices_due_a_reminder())
        self.stdout.write(
            f"Reminded guardians about {result['reminded']} invoice(s); {result['emails_sent']} email(s) sent; "
            f"{result['without_guardian']} student(s) have no guardian linked."
        )
