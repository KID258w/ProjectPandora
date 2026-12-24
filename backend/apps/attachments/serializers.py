from rest_framework import serializers

from apps.accounts.api_serializers import StrictInputMixin

from .models import BusinessAttachment


class UploadIntentInputSerializer(StrictInputMixin, serializers.Serializer):
    purpose = serializers.ChoiceField(choices=BusinessAttachment.Purpose.choices)
    original_name = serializers.CharField(max_length=255, allow_blank=False, trim_whitespace=True)
    mime_type = serializers.CharField(max_length=120, allow_blank=True, required=False, default="")
    size_bytes = serializers.IntegerField(min_value=0)
    task_id = serializers.IntegerField(min_value=1, required=False, allow_null=True)


ADMIN_UPLOAD_PURPOSES = (BusinessAttachment.Purpose.COMPANY_ITEM, BusinessAttachment.Purpose.EMPLOYEE_CONTRACT)
APP_UPLOAD_PURPOSES = (BusinessAttachment.Purpose.TASK_DEFINITION, BusinessAttachment.Purpose.TASK_SUBMISSION)


class AdminUploadIntentInputSerializer(UploadIntentInputSerializer):
    purpose = serializers.ChoiceField(choices=ADMIN_UPLOAD_PURPOSES)


class AppUploadIntentInputSerializer(UploadIntentInputSerializer):
    purpose = serializers.ChoiceField(choices=APP_UPLOAD_PURPOSES)


class UploadIntentSerializer(serializers.Serializer):
    attachment_id = serializers.IntegerField()
    upload_url = serializers.URLField()
    headers = serializers.DictField(child=serializers.CharField())
    expires_at = serializers.DateTimeField()


class UploadCompleteSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    status = serializers.CharField()


class AttachmentMetadataSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    original_name = serializers.CharField()
    mime_type = serializers.CharField()
    size_bytes = serializers.IntegerField()


class AttachmentDownloadSerializer(serializers.Serializer):
    url = serializers.URLField()
    expires_at = serializers.DateTimeField()
