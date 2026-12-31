from django.db import transaction
from rest_framework import serializers
from .models import FeeCategory, FeeRate, Invoice, InvoiceItem, Payment, StudentDiscount, StudentOptionalFee

class FeeRateSerializer(serializers.ModelSerializer):
    grade_level_name = serializers.CharField(source='grade_level.name', read_only=True)

    class Meta:
        model = FeeRate
        fields = ['grade_level', 'grade_level_name', 'amount']

class FeeCategorySerializer(serializers.ModelSerializer):
    # Sending `rates` replaces the whole list.
    rates = FeeRateSerializer(many=True, required=False)

    class Meta:
        model = FeeCategory
        fields = '__all__'

    def validate_rates(self, rates):
        grades = [r['grade_level'].id for r in rates]
        if len(grades) != len(set(grades)):
            raise serializers.ValidationError('Each grade level can have only one amount.')
        return rates

    @transaction.atomic
    def _save(self, instance, validated_data):
        rates = validated_data.pop('rates', None)
        instance = super().update(instance, validated_data) if instance else super().create(validated_data)
        if rates is not None:
            instance.rates.all().delete()
            FeeRate.objects.bulk_create([FeeRate(fee_category=instance, **r) for r in rates])
        return instance

    def create(self, validated_data):
        return self._save(None, validated_data)

    def update(self, instance, validated_data):
        return self._save(instance, validated_data)

class StudentOptionalFeeSerializer(serializers.ModelSerializer):
    fee_category_name = serializers.CharField(source='fee_category.name', read_only=True)

    class Meta:
        model = StudentOptionalFee
        fields = '__all__'

    def validate_fee_category(self, value):
        if not value.is_optional:
            raise serializers.ValidationError('This fee is already billed to every student.')
        return value

class StudentDiscountSerializer(serializers.ModelSerializer):
    fee_category_name = serializers.CharField(source='fee_category.name', read_only=True, default=None)

    class Meta:
        model = StudentDiscount
        fields = '__all__'

    def validate(self, attrs):
        def value(name):
            return attrs.get(name, getattr(self.instance, name, None))

        if value('value') <= 0:
            raise serializers.ValidationError({'value': 'Must be more than 0.'})
        if (value('kind') or 'PERCENT') == 'PERCENT':
            if value('value') > 100:
                raise serializers.ValidationError({'value': "A percentage can't be more than 100."})
        elif value('fee_category') is None:
            raise serializers.ValidationError({'fee_category': 'Choose which fee a fixed discount applies to.'})
        return attrs

class InvoiceItemSerializer(serializers.ModelSerializer):
    fee_category_name = serializers.CharField(source='fee_category.name', read_only=True)

    class Meta:
        model = InvoiceItem
        fields = '__all__'

class PaymentSerializer(serializers.ModelSerializer):
    receipt_number = serializers.CharField(read_only=True)

    class Meta:
        model = Payment
        fields = '__all__'
        read_only_fields = ['voided_at', 'voided_by', 'void_reason']

    def validate_amount(self, value):
        if value <= 0:
            raise serializers.ValidationError('The amount must be more than 0.')
        return value

    def validate(self, attrs):
        if self.instance:
            for name in ('amount', 'invoice'):
                if name in attrs and attrs[name] != getattr(self.instance, name):
                    raise serializers.ValidationError(
                        {name: "This can't be changed after recording. Void the payment and enter it again."}
                    )
            if self.instance.voided_at:
                raise serializers.ValidationError({'error': "A voided payment can't be edited."})
        return attrs

class InvoiceSerializer(serializers.ModelSerializer):
    student_name = serializers.SerializerMethodField()
    term_name = serializers.CharField(source='term.name', read_only=True)
    items = InvoiceItemSerializer(many=True, read_only=True)
    payments = PaymentSerializer(many=True, read_only=True)

    class Meta:
        model = Invoice
        fields = '__all__'
        # Always derived from the items and payments.
        read_only_fields = ['status', 'total_amount', 'amount_paid', 'last_reminder_at']

    def get_student_name(self, obj):
        return f"{obj.student.user.first_name} {obj.student.user.last_name}"
