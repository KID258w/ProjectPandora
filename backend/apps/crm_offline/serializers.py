from django.utils import timezone
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.accounts.api_serializers import StrictInputMixin
from apps.crm.authorization import has_global_access

from .models import OfflineBusiness, OfflineBusinessCustomer


def id_field():
    return serializers.IntegerField(min_value=1, max_value=2**63 - 1)


class CustomerDetailFields(StrictInputMixin, serializers.Serializer):
    quantity = serializers.IntegerField(min_value=1, max_value=2**31 - 1)
    amount = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=0)
    note = serializers.CharField(required=False, allow_blank=True)


class CustomerDetailInput(CustomerDetailFields):
    customer_id = id_field()


class OfflineBusinessInput(StrictInputMixin, serializers.Serializer):
    business_type = serializers.ChoiceField(choices=OfflineBusiness.Type.choices)
    name = serializers.CharField(max_length=200)
    occurred_at = serializers.DateTimeField()
    primary_responsible_id = id_field()
    participant_ids = serializers.ListField(child=id_field(), required=False)
    description = serializers.CharField(required=False, allow_blank=True)
    customer_details = CustomerDetailInput(many=True, allow_empty=False)

    def validate_occurred_at(self, value):
        if value > timezone.now():
            raise serializers.ValidationError("发生时间不能晚于当前时间。")
        return value

    def validate_participant_ids(self, value):
        if len(value) != len(set(value)):
            raise serializers.ValidationError("参与员工不能重复。")
        return value

    def validate_customer_details(self, value):
        customer_ids = [detail["customer_id"] for detail in value]
        if len(customer_ids) != len(set(customer_ids)):
            raise serializers.ValidationError("客户不能重复。")
        return value


class OfflineBusinessPatch(OfflineBusinessInput):
    def get_fields(self):
        fields = super().get_fields()
        for field in fields.values():
            field.required = False
        return fields


class CustomerCandidateSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    source = serializers.CharField()
    mall_username = serializers.CharField(allow_null=True)
    manual_display_name = serializers.CharField(allow_null=True)
    real_name = serializers.CharField(allow_null=True)
    contact_phone = serializers.CharField(allow_null=True)
    display_name = serializers.CharField()
    membership_status = serializers.CharField()


class StaffReferenceSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    display_name = serializers.CharField()


class CreatorReferenceSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    display_name = serializers.CharField()


class CustomerReferenceSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    source = serializers.CharField()
    mall_username = serializers.CharField(allow_null=True)
    manual_display_name = serializers.CharField(allow_null=True)
    real_name = serializers.CharField(allow_null=True)
    display_name = serializers.CharField()


class CustomerDetailSerializer(serializers.Serializer):
    customer_id = serializers.IntegerField()
    customer = CustomerReferenceSerializer()
    quantity = serializers.IntegerField()
    amount = serializers.DecimalField(max_digits=12, decimal_places=2)
    note = serializers.CharField()


class OfflineBusinessSerializer(serializers.ModelSerializer):
    entry_source = serializers.CharField(read_only=True)
    primary_responsible_id = serializers.IntegerField(read_only=True)
    primary_responsible = StaffReferenceSerializer(read_only=True)
    participant_ids = serializers.SerializerMethodField()
    participants = serializers.SerializerMethodField()
    created_by = CreatorReferenceSerializer(allow_null=True, read_only=True)
    can_edit = serializers.SerializerMethodField()
    can_delete = serializers.SerializerMethodField()
    customer_count = serializers.IntegerField(read_only=True)
    customer_details = CustomerDetailSerializer(many=True, read_only=True)

    class Meta:
        model = OfflineBusiness
        fields = [
            "id", "business_type", "entry_source", "name", "occurred_at", "primary_responsible_id",
            "primary_responsible", "participant_ids", "participants", "created_by", "can_edit", "can_delete", "description",
            "customer_count", "customer_details", "created_at", "updated_at",
        ]

    def get_participant_ids(self, instance) -> list[int]:
        return [participant.user_id for participant in instance.participants.all()]

    @extend_schema_field(StaffReferenceSerializer(many=True))
    def get_participants(self, instance):
        users = [participant.user for participant in instance.participants.all()]
        return StaffReferenceSerializer(users, many=True).data

    def get_can_edit(self, instance) -> bool:
        user = self.context["request"].user
        return has_global_access(user) or instance.created_by_id == user.pk

    def get_can_delete(self, instance) -> bool:
        user = self.context["request"].user
        if has_global_access(user):
            return True
        total_count = OfflineBusinessCustomer.objects.filter(business_id=instance.pk).count()
        return instance.created_by_id == user.pk and total_count > 0 and total_count == instance.customer_count
