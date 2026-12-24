from django.utils import timezone
from django.utils.functional import cached_property
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.attachments.models import EmployeeContractAttachmentLink
from apps.attachments.serializers import AttachmentMetadataSerializer

from .api_serializers import StrictInputMixin, UserSerializer
from .contracts import CONTRACT_PURPOSE, CONTRACT_STATUS_CHOICES, CONTRACT_ZONE, contract_timeline


class ContractSummarySerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=CONTRACT_STATUS_CHOICES)
    expiring_soon = serializers.BooleanField()


class AdminEmployeeListSerializer(UserSerializer):
    contract_summary = serializers.SerializerMethodField()

    class Meta(UserSerializer.Meta):
        fields = UserSerializer.Meta.fields + ["contract_summary"]

    @cached_property
    def contract_today(self):
        return timezone.localdate(timezone=CONTRACT_ZONE)

    @extend_schema_field(ContractSummarySerializer)
    def get_contract_summary(self, obj):
        summary, _, _, _ = contract_timeline(obj.employee_contracts.all(), self.contract_today)
        return summary


class ContractFileSerializer(AttachmentMetadataSerializer):
    purpose = serializers.ChoiceField(choices=[CONTRACT_PURPOSE])
    role = serializers.ChoiceField(choices=EmployeeContractAttachmentLink.Role.choices)
    can_preview = serializers.BooleanField()


class ContractSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    employee_id = serializers.IntegerField()
    signed_date = serializers.DateField()
    start_date = serializers.DateField()
    end_date = serializers.DateField()
    main_attachment = ContractFileSerializer(allow_null=True)
    supplement_attachments = ContractFileSerializer(many=True)
    created_at = serializers.DateTimeField()
    updated_at = serializers.DateTimeField()


class ContractArchiveSerializer(ContractSummarySerializer):
    employee_id = serializers.IntegerField()
    display_name = serializers.CharField()
    current_contract = ContractSerializer(allow_null=True)
    pending_contracts = ContractSerializer(many=True)
    history = ContractSerializer(many=True)


class ContractInputSerializer(StrictInputMixin, serializers.Serializer):
    signed_date = serializers.DateField()
    start_date = serializers.DateField()
    end_date = serializers.DateField()
    main_attachment_id = serializers.IntegerField(min_value=1)
    supplement_attachment_ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1), required=False, max_length=9,
    )


class ContractRecognitionRequestSerializer(StrictInputMixin, serializers.Serializer):
    file = serializers.FileField(write_only=True)
    employee_id = serializers.IntegerField(min_value=1, required=False, allow_null=True)


class ContractRecognizedFieldsSerializer(serializers.Serializer):
    display_name = serializers.CharField(allow_null=True)
    id_number = serializers.CharField(allow_null=True)
    username = serializers.CharField(allow_null=True)
    signed_date = serializers.DateField(allow_null=True)
    start_date = serializers.DateField(allow_null=True)
    end_date = serializers.DateField(allow_null=True)


class ContractRecognitionResponseSerializer(serializers.Serializer):
    recognized_fields = ContractRecognizedFieldsSerializer()
    identity_mismatch_fields = serializers.ListField(
        child=serializers.ChoiceField(choices=["display_name", "id_number", "username"]),
    )
