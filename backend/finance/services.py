from datetime import timedelta
from decimal import Decimal
from smtplib import SMTPException

from django.conf import settings
from django.core.mail import EmailMessage, get_connection
from django.db import transaction
from django.utils import timezone
from audit.models import AuditLog
from notifications.services import notify
from schools.models import SchoolConfig
from sis.models import StudentEnrollment, StudentGuardianRelation
from .models import FeeCategory, FeeRate, Invoice, InvoiceItem, StudentDiscount, StudentOptionalFee

REMINDER_LEAD_DAYS = 7      # start reminding this long before the due date
REMINDER_INTERVAL_DAYS = 3  # and don't repeat sooner than this


@transaction.atomic
def generate_term_invoices(term, due_date, add_missing_fees=False):
    """
    Bills every student enrolled in `term`: each fee at their grade's rate,
    optional fees only for students signed up, minus their discounts.
    Existing invoices are left alone unless `add_missing_fees`, which adds
    fees created since. Returns (created, updated) counts.
    """
    grade_of = {}
    for student_id, grade_level_id in StudentEnrollment.objects.filter(
        term=term, status='ACTIVE'
    ).order_by('id').values_list('student_id', 'section__grade_level_id'):
        grade_of[student_id] = grade_level_id

    fees = list(FeeCategory.objects.all())
    rates = {(r.fee_category_id, r.grade_level_id): r.amount for r in FeeRate.objects.all()}
    signed_up = set(StudentOptionalFee.objects.values_list('student_id', 'fee_category_id'))
    discounts = {}
    for discount in StudentDiscount.objects.filter(student_id__in=grade_of):
        discounts.setdefault(discount.student_id, []).append(discount)

    invoices = {i.student_id: i for i in Invoice.objects.filter(term=term).prefetch_related('items')}
    new_students = set(grade_of) - set(invoices)
    Invoice.objects.bulk_create([Invoice(student_id=sid, term=term, due_date=due_date) for sid in new_students])
    invoices.update({i.student_id: i for i in Invoice.objects.filter(term=term, student_id__in=new_students)})

    items, touched = [], set()
    for student_id, grade_level_id in grade_of.items():
        invoice = invoices[student_id]
        is_new = student_id in new_students
        if not is_new and not add_missing_fees:
            continue
        billed = set() if is_new else {item.fee_category_id for item in invoice.items.all()}
        for fee in fees:
            if fee.id in billed or (fee.is_optional and (student_id, fee.id) not in signed_up):
                continue
            amount = rates.get((fee.id, grade_level_id), fee.default_amount)
            if amount <= 0:
                continue
            off = sum(
                (d.amount_off(amount) for d in discounts.get(student_id, []) if d.fee_category_id in (None, fee.id)),
                Decimal(0)
            )
            items.append(InvoiceItem(invoice=invoice, fee_category=fee, amount=amount, discount=min(off, amount)))
            touched.add(student_id)
    InvoiceItem.objects.bulk_create(items)
    for student_id in touched:
        invoices[student_id].update_balance()

    # Nothing to bill (e.g. every fee is optional): don't leave empty invoices.
    empty = new_students - touched
    Invoice.objects.filter(term=term, student_id__in=empty).delete()
    return len(new_students) - len(empty), len(touched - new_students)


def invoices_due_a_reminder():
    today = timezone.localdate()
    return Invoice.objects.exclude(status='PAID').filter(
        total_amount__gt=0, due_date__lte=today + timedelta(days=REMINDER_LEAD_DAYS)
    ).exclude(last_reminder_at__gt=timezone.now() - timedelta(days=REMINDER_INTERVAL_DAYS))


def send_fee_reminders(invoices, actor=None):
    """
    Tells each student's guardians, inside the portal and - when email is
    configured - by email, about the balance on `invoices`.
    """
    invoices = list(invoices.select_related('student__user', 'term'))
    guardians = {}
    for relation in StudentGuardianRelation.objects.filter(
        student_id__in=[i.student_id for i in invoices], guardian__user__is_active=True
    ).select_related('guardian__user'):
        guardians.setdefault(relation.student_id, []).append(relation.guardian.user)

    school = SchoolConfig.current().display_name
    today = timezone.localdate()
    emails, reminded, without_guardian = [], [], 0
    for invoice in invoices:
        users = guardians.get(invoice.student_id)
        if not users:
            without_guardian += 1
            continue
        name = invoice.student.user.get_full_name() or invoice.student.user.username
        due = 'was due' if invoice.due_date < today else 'is due'
        text = f"ETB {invoice.balance:,.2f} for {name} ({invoice.term.name}) {due} on {invoice.due_date:%d %B %Y}."
        notify(users, 'Fee payment reminder', text, '/invoices')
        emails += [
            EmailMessage(f'{school}: fee payment reminder', f'Dear parent or guardian,\n\n{text}\n\n{school}', to=[u.email])
            for u in users if u.email
        ]
        reminded.append(invoice.id)
    Invoice.objects.filter(id__in=reminded).update(last_reminder_at=timezone.now())

    emails_sent = 0
    if settings.EMAIL_HOST and emails:
        try:
            emails_sent = get_connection().send_messages(emails) or 0
        except (OSError, SMTPException):
            # The in-portal reminders above are already saved; report 0 sent.
            emails_sent = 0
    if reminded:
        AuditLog.objects.log(actor, 'invoice.reminders', object_repr=f'{len(reminded)} invoices', emails_sent=emails_sent)
    return {'reminded': len(reminded), 'without_guardian': without_guardian, 'emails_sent': emails_sent}
