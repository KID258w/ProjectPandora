from decimal import Decimal

from django.conf import settings
from rest_framework import serializers

from apps.accounts.api_serializers import StrictInputMixin

from .models import CrmAuthorization, Customer, CustomerFollowUp, OnlineOrder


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
    source = serializers.ChoiceField(choices=Customer.Source.choices)
    mall_username = serializers.CharField(allow_null=True)
    manual_display_name = serializers.CharField(allow_null=True)
    contact_phone = serializers.CharField(allow_null=True)
    profile_note = serializers.CharField(allow_null=True)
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


class CrmAccessSerializer(serializers.Serializer):
    has_access = serializers.BooleanField()
    global_access = serializers.BooleanField()
    customer_ids = serializers.ListField(child=serializers.IntegerField())
    can_manage_authorizations = serializers.BooleanField()


class CrmStaffSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    display_name = serializers.CharField()
    business_role = serializers.CharField()
    department_name = serializers.CharField(allow_null=True)
    team_name = serializers.CharField(allow_null=True)


class CrmAuthorizationCreateInputSerializer(StrictInputMixin, serializers.Serializer):
    employee_id = serializers.IntegerField(min_value=1)
    scope = serializers.ChoiceField(choices=CrmAuthorization.Scope.choices)
    customer_id = serializers.IntegerField(min_value=1, required=False)
    starts_at = serializers.DateTimeField(required=False)
    ends_at = serializers.DateTimeField(required=False)

    def validate(self, attrs):
        scope = attrs["scope"]
        if scope == CrmAuthorization.Scope.GLOBAL:
            if any(key in attrs for key in ("customer_id", "starts_at", "ends_at")):
                raise serializers.ValidationError("全局权限不填写客户和生效期限。")
        elif not all(key in attrs for key in ("customer_id", "starts_at", "ends_at")):
            raise serializers.ValidationError("单客户权限必须填写客户、生效时间和结束时间。")
        elif attrs["starts_at"] >= attrs["ends_at"]:
            raise serializers.ValidationError({"ends_at": "结束时间必须晚于生效时间。"})
        return attrs


class CrmAuthorizationSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    employee_id = serializers.IntegerField()
    employee_name = serializers.CharField()
    scope = serializers.ChoiceField(choices=CrmAuthorization.Scope.choices)
    customer_id = serializers.IntegerField(allow_null=True)
    customer_name = serializers.CharField(allow_null=True)
    starts_at = serializers.DateTimeField(allow_null=True)
    ends_at = serializers.DateTimeField(allow_null=True)
    status = serializers.ChoiceField(choices=("active", "pending"))
    created_at = serializers.DateTimeField()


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


class AppCustomerCreateInputSerializer(StrictInputMixin, serializers.Serializer):
    manual_display_name = serializers.CharField(max_length=100, allow_blank=False, trim_whitespace=True)
    contact_phone = NullableStringField(max_length=50)
    profile_note = NullableStringField()


class AppCustomerUpdateInputSerializer(StrictInputMixin, serializers.Serializer):
    manual_display_name = serializers.CharField(
        max_length=100, required=False, allow_blank=False, trim_whitespace=True,
    )
    contact_phone = NullableStringField(max_length=50)
    profile_note = NullableStringField()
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

    def validate(self, attrs):
        customer = self.context.get("customer")
        if customer is None:
            return attrs
        if customer.source == Customer.Source.APP_MANUAL:
            allowed = {"manual_display_name", "contact_phone", "profile_note"}
        else:
            allowed = {
                "real_name", "member_expires_on", "member_saved_amount",
                "member_activity_count", "member_unwon_count",
            }
        invalid = set(attrs) - allowed
        if invalid:
            field = sorted(invalid)[0]
            raise serializers.ValidationError({field: "此客户来源不允许编辑该字段。"})
        if "real_name" in attrs and attrs["real_name"] is not None:
            attrs["real_name"] = attrs["real_name"].strip() or None
        return attrs


class CrmStaffReferenceSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    display_name = serializers.CharField()


class CustomerFollowUpSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    customer_id = serializers.IntegerField()
    title = serializers.CharField()
    followed_up_at = serializers.DateTimeField()
    content = serializers.CharField()
    association_note = serializers.CharField(allow_null=True)
    followed_by = CrmStaffReferenceSerializer(source="created_by", read_only=True)
    created_at = serializers.DateTimeField()
    updated_at = serializers.DateTimeField()


class CustomerFollowUpCreateInputSerializer(StrictInputMixin, serializers.Serializer):
    title = serializers.CharField(max_length=200, allow_blank=False, trim_whitespace=True)
    followed_up_at = serializers.DateTimeField()
    content = serializers.CharField(allow_blank=False, trim_whitespace=True)
    association_note = NullableStringField()


class CustomerFollowUpUpdateInputSerializer(StrictInputMixin, serializers.Serializer):
    title = serializers.CharField(max_length=200, required=False, allow_blank=False, trim_whitespace=True)
    followed_up_at = serializers.DateTimeField(required=False)
    content = serializers.CharField(required=False, allow_blank=False, trim_whitespace=True)
    association_note = NullableStringField()


class OrderSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    customer_id = serializers.IntegerField()
    source = serializers.ChoiceField(choices=OnlineOrder.Source.choices)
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
    order_status = serializers.CharField(max_length=100, allow_blank=False, trim_whitespace=True)
    payment_status = serializers.CharField(max_length=100, allow_blank=False, trim_whitespace=True)
    ordered_at = serializers.DateTimeField()
    created_at = serializers.DateTimeField()
    updated_at = serializers.DateTimeField()

class AppOrderSerializer(OrderSerializer):
    """App-only order response includes the creator for scoped edit controls."""

    created_by = CrmStaffReferenceSerializer(allow_null=True, read_only=True)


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
    order_status = serializers.CharField(
        max_length=100, required=False, allow_blank=False, trim_whitespace=True,
    )
    payment_status = serializers.CharField(
        max_length=100, required=False, allow_blank=False, trim_whitespace=True,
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
    order_status = serializers.CharField(max_length=100, allow_blank=False, trim_whitespace=True)
    payment_status = serializers.CharField(max_length=100, allow_blank=False, trim_whitespace=True)
    ordered_at = serializers.DateTimeField()
    transaction_number = NullableStringField(max_length=128)
    recipient_name = NullableStringField(max_length=100)
    recipient_phone = NullableStringField(max_length=50)
    shipping_address = NullableStringField()
    courier_company = NullableStringField(max_length=100)
    tracking_number = NullableStringField(max_length=128)


class ImportRequestSerializer(StrictInputMixin, serializers.Serializer):
    file = serializers.FileField(
        help_text=(
            f".xlsx 文件，最大 {settings.CRM_IMPORT_MAX_FILE_BYTES // (1024 * 1024)} MiB；"
            "单次最多 50,000 条数据行。"
        ),
    )

    def validate_file(self, value):
        limit = settings.CRM_IMPORT_MAX_FILE_BYTES
        if value.size > limit:
            limit_mib = limit // (1024 * 1024)
            raise serializers.ValidationError(f"文件不能超过 {limit_mib} MiB。")
        return value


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
