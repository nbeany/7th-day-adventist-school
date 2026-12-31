from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import F, Sum
from sis.models import StudentProfile
from academics.models import GradeLevel, Term

class FeeCategory(models.Model):
    name = models.CharField(max_length=100)
    description = models.TextField(blank=True)
    default_amount = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(0)])
    is_optional = models.BooleanField(
        default=False, help_text="Bill only the students who signed up for it (e.g. transport)."
    )

    class Meta:
        verbose_name_plural = "Fee Categories"
        ordering = ['name']

    def __str__(self):
        return self.name


class FeeRate(models.Model):
    """What one grade level pays, when it differs from the default amount.
    0 means the grade isn't charged this fee."""
    fee_category = models.ForeignKey(FeeCategory, on_delete=models.CASCADE, related_name='rates')
    grade_level = models.ForeignKey(GradeLevel, on_delete=models.CASCADE, related_name='fee_rates')
    amount = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(0)])

    class Meta:
        unique_together = ('fee_category', 'grade_level')

    def __str__(self):
        return f"{self.fee_category} - {self.grade_level}: {self.amount}"


class StudentOptionalFee(models.Model):
    """Signs a student up for an optional fee."""
    student = models.ForeignKey(StudentProfile, on_delete=models.CASCADE, related_name='optional_fees')
    fee_category = models.ForeignKey(FeeCategory, on_delete=models.CASCADE, related_name='subscriptions')

    class Meta:
        unique_together = ('student', 'fee_category')

    def __str__(self):
        return f"{self.student} - {self.fee_category}"


class StudentDiscount(models.Model):
    """A scholarship or discount, applied when invoices are generated."""
    KINDS = [('PERCENT', 'Percent'), ('FIXED', 'Fixed amount')]

    student = models.ForeignKey(StudentProfile, on_delete=models.CASCADE, related_name='discounts')
    fee_category = models.ForeignKey(
        FeeCategory, on_delete=models.CASCADE, null=True, blank=True, related_name='discounts',
        help_text="Empty: applies to every fee (percent discounts only)."
    )
    kind = models.CharField(max_length=10, choices=KINDS, default='PERCENT')
    value = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(0)])
    reason = models.CharField(max_length=200, blank=True)

    def __str__(self):
        return f"{self.student} - {self.value} {self.kind}"

    def amount_off(self, amount):
        if self.kind == 'PERCENT':
            return (amount * self.value / 100).quantize(amount)
        return self.value


class Invoice(models.Model):
    STATUS_CHOICES = [
        ('UNPAID', 'Unpaid'),
        ('PARTIAL', 'Partial'),
        ('PAID', 'Paid'),
    ]

    student = models.ForeignKey(StudentProfile, on_delete=models.PROTECT, related_name='invoices')
    term = models.ForeignKey(Term, on_delete=models.PROTECT, related_name='invoices')
    created_at = models.DateTimeField(auto_now_add=True)
    due_date = models.DateField()
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='UNPAID')
    total_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    amount_paid = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    last_reminder_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        unique_together = ('student', 'term')
        ordering = ['-created_at', '-id']

    def __str__(self):
        return f"INV-{self.id:04d} - {self.student.user.username} ({self.term.name})"

    @property
    def balance(self):
        return self.total_amount - self.amount_paid

    def update_balance(self):
        """Recalculates totals and status. Voided payments don't count."""
        self.amount_paid = self.payments.filter(voided_at__isnull=True).aggregate(total=Sum('amount'))['total'] or 0
        items = self.items.aggregate(total=Sum(F('amount') - F('discount')))['total']
        self.total_amount = items or 0

        # `items is not None`: a fully discounted invoice totals 0 and is settled.
        if items is not None and self.amount_paid >= self.total_amount:
            self.status = 'PAID'
        elif self.amount_paid > 0:
            self.status = 'PARTIAL'
        else:
            self.status = 'UNPAID'
        self.save()

class InvoiceItem(models.Model):
    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name='items')
    fee_category = models.ForeignKey(FeeCategory, on_delete=models.PROTECT)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    discount = models.DecimalField(max_digits=10, decimal_places=2, default=0)

    def __str__(self):
        return f"{self.fee_category.name} for {self.invoice}"

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        self.invoice.update_balance()

    def delete(self, *args, **kwargs):
        invoice = self.invoice
        result = super().delete(*args, **kwargs)
        invoice.update_balance()
        return result

class Payment(models.Model):
    """
    Payments are never deleted or re-priced: a mistake is voided (with who,
    when and why) and entered again, so the cash book always adds up.
    """
    PAYMENT_METHODS = [
        ('CASH', 'Cash'),
        ('BANK_TRANSFER', 'Bank Transfer'),
        ('CHEQUE', 'Cheque'),
    ]

    invoice = models.ForeignKey(Invoice, on_delete=models.PROTECT, related_name='payments')
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    payment_date = models.DateField(auto_now_add=True)
    payment_method = models.CharField(max_length=20, choices=PAYMENT_METHODS, default='CASH')
    reference_number = models.CharField(max_length=100, blank=True)
    notes = models.TextField(blank=True)
    voided_at = models.DateTimeField(null=True, blank=True)
    voided_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    void_reason = models.CharField(max_length=255, blank=True)

    def __str__(self):
        return f"PAY-{self.id:04d} - {self.invoice.student.user.username} - {self.amount}"

    @property
    def receipt_number(self):
        return f"RCT-{self.id:06d}"

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        self.invoice.update_balance()

    def delete(self, *args, **kwargs):
        invoice = self.invoice
        result = super().delete(*args, **kwargs)
        invoice.update_balance()
        return result
