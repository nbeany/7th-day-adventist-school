from django.contrib import admin
from .models import FeeCategory, FeeRate, Invoice, InvoiceItem, Payment, StudentDiscount, StudentOptionalFee


class FeeRateInline(admin.TabularInline):
    model = FeeRate
    extra = 0

@admin.register(FeeCategory)
class FeeCategoryAdmin(admin.ModelAdmin):
    list_display = ('name', 'default_amount', 'is_optional')
    inlines = [FeeRateInline]

class InvoiceItemInline(admin.TabularInline):
    model = InvoiceItem
    extra = 0

@admin.register(Invoice)
class InvoiceAdmin(admin.ModelAdmin):
    list_display = ('__str__', 'status', 'total_amount', 'amount_paid', 'due_date')
    list_filter = ('term', 'status')
    search_fields = ('student__user__username', 'student__user__first_name', 'student__user__last_name')
    readonly_fields = ('status', 'total_amount', 'amount_paid')
    inlines = [InvoiceItemInline]

@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    """Read-only: payments are recorded and voided in the portal, which
    keeps balances and the audit log right."""
    list_display = ('__str__', 'payment_date', 'payment_method', 'reference_number', 'voided_at')
    list_filter = ('payment_method', 'payment_date')
    search_fields = ('invoice__student__user__username', 'reference_number')

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

@admin.register(StudentDiscount)
class StudentDiscountAdmin(admin.ModelAdmin):
    list_display = ('student', 'fee_category', 'kind', 'value', 'reason')

@admin.register(StudentOptionalFee)
class StudentOptionalFeeAdmin(admin.ModelAdmin):
    list_display = ('student', 'fee_category')
    list_filter = ('fee_category',)
