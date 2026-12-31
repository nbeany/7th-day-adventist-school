from django.db import transaction
from django.http import HttpResponse
from django.utils import timezone
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from academics.models import Term
from audit.models import AuditLog
from core.csv_export import csv_response
from core.mixins import ProtectedDestroyMixin
from core.permissions import IsAdmin, IsAdminOrReadOnly, is_admin, user_role
from core.scoping import scope_to_user
from grades.report_cards import render_pdf, school_branding
from .models import FeeCategory, Invoice, Payment, StudentDiscount, StudentOptionalFee
from .serializers import (
    FeeCategorySerializer, InvoiceSerializer, PaymentSerializer, StudentDiscountSerializer, StudentOptionalFeeSerializer
)
from .services import generate_term_invoices, invoices_due_a_reminder, send_fee_reminders


def scope_finance(queryset, user, student_field):
    """Money is between the office and guardians: not teachers or students."""
    if is_admin(user):
        return queryset
    if user_role(user) == 'PARENT':
        return scope_to_user(queryset, user, student_field)
    return queryset.none()


def filter_id(queryset, value, lookup):
    if not value:
        return queryset
    if not value.isdigit():
        raise ValidationError({'error': 'Filters must be numeric ids.'})
    return queryset.filter(**{lookup: value})


class FeeCategoryViewSet(ProtectedDestroyMixin, viewsets.ModelViewSet):
    queryset = FeeCategory.objects.prefetch_related('rates__grade_level')
    serializer_class = FeeCategorySerializer
    permission_classes = [IsAdminOrReadOnly]


class StudentOptionalFeeViewSet(viewsets.ModelViewSet):
    queryset = StudentOptionalFee.objects.select_related('fee_category').order_by('id')
    serializer_class = StudentOptionalFeeSerializer
    permission_classes = [IsAdmin]

    def get_queryset(self):
        return filter_id(super().get_queryset(), self.request.query_params.get('student'), 'student_id')


class StudentDiscountViewSet(viewsets.ModelViewSet):
    queryset = StudentDiscount.objects.select_related('fee_category').order_by('id')
    serializer_class = StudentDiscountSerializer
    permission_classes = [IsAdmin]

    def get_queryset(self):
        return filter_id(super().get_queryset(), self.request.query_params.get('student'), 'student_id')


class GenerateInvoicesSerializer(serializers.Serializer):
    term_id = serializers.PrimaryKeyRelatedField(queryset=Term.objects.all())
    due_date = serializers.DateField()
    add_missing_fees = serializers.BooleanField(required=False, default=False)


class InvoiceViewSet(ProtectedDestroyMixin, viewsets.ModelViewSet):
    queryset = Invoice.objects.all().select_related('student__user', 'term').prefetch_related('items__fee_category', 'payments')
    serializer_class = InvoiceSerializer
    permission_classes = [IsAdminOrReadOnly]
    protected_hint = 'An invoice with payments on record has to stay.'

    def get_queryset(self):
        params = self.request.query_params
        queryset = scope_finance(super().get_queryset(), self.request.user, 'student')
        queryset = filter_id(queryset, params.get('student'), 'student_id')
        queryset = filter_id(queryset, params.get('term'), 'term_id')
        if params.get('status'):
            queryset = queryset.filter(status=params['status'])
        return queryset

    def perform_update(self, serializer):
        for name in ('student', 'term'):
            if name in serializer.validated_data and serializer.validated_data[name] != getattr(serializer.instance, name):
                raise ValidationError({name: "An invoice can't be moved. Delete it and create another."})
        serializer.save()

    @transaction.atomic
    def perform_destroy(self, instance):
        AuditLog.objects.log(self.request.user, 'invoice.delete', object_repr=str(instance), invoice_id=instance.id)
        instance.delete()

    @action(detail=False, methods=['get'])
    def export(self, request):
        rows = (
            [
                f"{inv.student.user.first_name} {inv.student.user.last_name}",
                inv.term.name,
                inv.status,
                inv.total_amount,
                inv.amount_paid,
                inv.balance,
                inv.due_date,
            ]
            for inv in self.get_queryset()
        )
        return csv_response(
            'invoices_export.csv',
            ['Student', 'Term', 'Status', 'Total', 'Paid', 'Balance', 'Due Date'],
            rows
        )

    @action(detail=False, methods=['post'])
    def generate_term_invoices(self, request):
        serializer = GenerateInvoicesSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(
                {"error": "term_id and due_date (YYYY-MM-DD) are required and must be valid."},
                status=status.HTTP_400_BAD_REQUEST
            )
        if not FeeCategory.objects.exists():
            return Response({"error": "No fee categories exist to bill."}, status=status.HTTP_400_BAD_REQUEST)
        data = serializer.validated_data
        term = data['term_id']
        created, updated = generate_term_invoices(term, data['due_date'], data['add_missing_fees'])
        AuditLog.objects.log(
            request.user, 'invoice.generate', object_repr=str(term), term_id=term.id, created=created, updated=updated
        )
        message = f"Generated {created} new invoices for term {term.name}."
        if data['add_missing_fees']:
            message += f" Added new fees to {updated} existing invoices."
        return Response({"message": message})

    @action(detail=False, methods=['post'])
    def send_reminders(self, request):
        """Reminds guardians about one invoice (`invoice_id`), or about every
        invoice that is overdue or due within a week."""
        invoice_id = request.data.get('invoice_id')
        if invoice_id:
            invoices = Invoice.objects.filter(id=invoice_id).exclude(status='PAID')
            if not invoices.exists():
                return Response({"error": "There is nothing left to pay on this invoice."}, status=status.HTTP_400_BAD_REQUEST)
        else:
            invoices = invoices_due_a_reminder()
        result = send_fee_reminders(invoices, request.user)
        message = f"Reminded guardians about {result['reminded']} invoice(s)."
        if result['emails_sent']:
            message += f" {result['emails_sent']} email(s) sent."
        if result['without_guardian']:
            message += f" {result['without_guardian']} student(s) have no guardian linked."
        return Response({"message": message, **result})


class PaymentViewSet(mixins.CreateModelMixin, mixins.RetrieveModelMixin, mixins.UpdateModelMixin,
                     mixins.ListModelMixin, viewsets.GenericViewSet):
    """No delete: a wrong payment is voided, which keeps the record."""
    queryset = Payment.objects.all().select_related('invoice__student__user', 'invoice__term').order_by('-payment_date', '-id')
    serializer_class = PaymentSerializer
    permission_classes = [IsAdminOrReadOnly]

    def get_queryset(self):
        queryset = scope_finance(super().get_queryset(), self.request.user, 'invoice__student')
        return filter_id(queryset, self.request.query_params.get('invoice'), 'invoice_id')

    @transaction.atomic
    def perform_create(self, serializer):
        # Locked, so two payments entered at once can't both pass the check.
        invoice = Invoice.objects.select_for_update().get(pk=serializer.validated_data['invoice'].pk)
        if serializer.validated_data['amount'] > invoice.balance:
            raise ValidationError({'amount': f'Only ETB {invoice.balance:.2f} is left to pay on this invoice.'})
        payment = serializer.save(invoice=invoice)
        AuditLog.objects.log(
            self.request.user, 'payment.create', object_repr=str(payment),
            invoice_id=payment.invoice_id, amount=str(payment.amount), method=payment.payment_method
        )

    def perform_update(self, serializer):
        payment = serializer.save()
        AuditLog.objects.log(
            self.request.user, 'payment.update', object_repr=str(payment), invoice_id=payment.invoice_id
        )

    @action(detail=True, methods=['post'])
    def void(self, request, pk=None):
        reason = str(request.data.get('reason') or '').strip()
        if not reason:
            return Response({"error": "Give a reason for voiding this payment."}, status=status.HTTP_400_BAD_REQUEST)
        with transaction.atomic():
            payment = Payment.objects.select_for_update().get(pk=self.get_object().pk)
            if payment.voided_at:
                return Response({"error": "This payment is already voided."}, status=status.HTTP_400_BAD_REQUEST)
            payment.voided_at = timezone.now()
            payment.voided_by = request.user
            payment.void_reason = reason[:255]
            payment.save()
            AuditLog.objects.log(
                request.user, 'payment.void', object_repr=str(payment),
                invoice_id=payment.invoice_id, amount=str(payment.amount), reason=reason
            )
        return Response(self.get_serializer(payment).data)

    @action(detail=True, methods=['get'])
    def receipt(self, request, pk=None):
        payment = self.get_object()
        pdf = render_pdf('finance/receipt.html', {
            **school_branding(), 'payment': payment, 'invoice': payment.invoice, 'student': payment.invoice.student
        })
        response = HttpResponse(pdf, content_type='application/pdf')
        response['Content-Disposition'] = f'attachment; filename="{payment.receipt_number}.pdf"'
        return response
