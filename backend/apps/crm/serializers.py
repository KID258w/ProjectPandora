from decimal import Decimal

from rest_framework import serializers

from apps.accounts.api_serializers import StrictInputMixin

from .models import OnlineOrder


class NullableStringField(serializers.CharField):
    """Optional text field: blank input is normalized to null."""

    def __init__(self, **kwargs):
        kwargs.setdefault("required", False)
        kwargs.setdefault("allow_blank", True)
        kwargs.setdefault("allow_null", True)
        kwargs.setdefault("trim_whitespace", True)
        super().__init__(**kwargs)

    def run_validation(self, data=serializers.empty):
        value = super().run_validation(data)
        if value is serializers.empty or value is None:
            return value
        value = value.strip()
        return value or None


class CustomerSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    mall_username = serializers.CharField()
    real_name = serializers.CharField(allow_null=True)
    display_name = serializers.CharField()
    member_expires_on = serializers.DateField(allow_null=True)
    member_saved_amount = serializers.DecimalField(
        max_digits=12, decimal_places=2, allow_null=True,
    )
    member_activity_count = serializers.IntegerField(allow_null=True)
    member_unwon_count = serializers.IntegerField(allow_null=True)
    membership_status = serializers.CharField()
    profile_imported_at = serializers.DateTimeField(allow_null=True)
    created_at = serializers.DateTimeField()
    updated_at = serializers.DateTimeField()


class CustomerUpdateInputSerializer(StrictInputMixin, serializers.Serializer):
    real_name = serializers.CharField(
        max_length=100, required=False, allow_blank=True, allow_null=True, trim_whitespace=True,
    )
    member_expires_on = serializers.DateField(required=False, allow_null=True)
    member_saved_amount = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=Decimal("0"), required=False, allow_null=True,
    )
    member_activity_count = serializers.IntegerField(
        min_value=0, max_value=2147483647, required=False, allow_null=True,
    )
    member_unwon_count = serializers.IntegerField(
        min_value=0, max_value=2147483647, required=False, allow_null=True,
    )

    def validate_real_name(self, value):
        if value is None:
            return None
        value = value.strip()
        return value or None


class OrderSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    customer_id = serializers.IntegerField()
    order_number = serializers.CharField()
    recipient_name = serializers.CharField(allow_null=True)
    recipient_phone = serializers.CharField(allow_null=True)
    shipping_address = serializers.CharField(allow_null=True)
    transaction_number = serializers.CharField(allow_null=True)
    courier_company = serializers.CharField(allow_null=True)
    tracking_number = serializers.CharField(allow_null=True)
    goods_info = serializers.CharField()
    order_amount = serializers.DecimalField(max_digits=12, decimal_places=2)
    paid_amount = serializers.DecimalField(max_digits=12, decimal_places=2)
    order_status = serializers.ChoiceField(choices=OnlineOrder.OrderStatus.choices)
    payment_status = serializers.ChoiceField(choices=OnlineOrder.PaymentStatus.choices)
    ordered_at = serializers.DateTimeField()
    created_at = serializers.DateTimeField()
    updated_at = serializers.DateTimeField()


class OrderUpdateInputSerializer(StrictInputMixin, serializers.Serializer):
    order_number = serializers.CharField(
        max_length=128, required=False, allow_blank=False, trim_whitespace=True,
    )
    goods_info = serializers.CharField(required=False, allow_blank=False, trim_whitespace=True)
    order_amount = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=Decimal("0"), required=False,
    )
    paid_amount = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=Decimal("0"), required=False,
    )
    order_status = serializers.ChoiceField(
        choices=OnlineOrder.OrderStatus.choices, required=False,
    )
    payment_status = serializers.ChoiceField(
        choices=OnlineOrder.PaymentStatus.choices, required=False,
    )
    ordered_at = serializers.DateTimeField(required=False)
    transaction_number = NullableStringField(max_length=128)
    recipient_name = NullableStringField(max_length=100)
    recipient_phone = NullableStringField(max_length=50)
    shipping_address = NullableStringField()
    courier_company = NullableStringField(max_length=100)
    tracking_number = NullableStringField(max_length=128)

    def validate_order_number(self, value):
        queryset = OnlineOrder.objects.filter(order_number=value)
        if self.instance is not None:
            queryset = queryset.exclude(pk=self.instance.pk)
        if queryset.exists():
            raise serializers.ValidationError("订单编号已存在。")
        return value


class AppOrderCreateInputSerializer(StrictInputMixin, serializers.Serializer):
    order_number = serializers.CharField(
        max_length=128, allow_blank=False, trim_whitespace=True,
    )
    goods_info = serializers.CharField(allow_blank=False, trim_whitespace=True)
    order_amount = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=Decimal("0"),
    )
    paid_amount = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=Decimal("0"),
    )
    order_status = serializers.ChoiceField(choices=OnlineOrder.OrderStatus.choices)
    payment_status = serializers.ChoiceField(choices=OnlineOrder.PaymentStatus.choices)
    ordered_at = serializers.DateTimeField()
    transaction_number = NullableStringField(max_length=128)
    recipient_name = NullableStringField(max_length=100)
    recipient_phone = NullableStringField(max_length=50)
    shipping_address = NullableStringField()
    courier_company = NullableStringField(max_length=100)
    tracking_number = NullableStringField(max_length=128)


class ImportRequestSerializer(StrictInputMixin, serializers.Serializer):
    file = serializers.FileField()


class ImportRowErrorSerializer(serializers.Serializer):
    row = serializers.IntegerField()
    order_number = serializers.CharField(allow_null=True)
    field = serializers.CharField()
    message = serializers.CharField()


class ImportResultSerializer(serializers.Serializer):
    total_rows = serializers.IntegerField()
    created_customers = serializers.IntegerField()
    updated_customers = serializers.IntegerField()
    created_orders = serializers.IntegerField()
    updated_orders = serializers.IntegerField()
    skipped_rows = serializers.IntegerField()
    row_errors = ImportRowErrorSerializer(many=True)


class DeletedResultSerializer(serializers.Serializer):
    deleted = serializers.BooleanField()
    id = serializers.IntegerField()
