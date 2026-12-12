from rest_framework import serializers

from apps.ai.models import AIAttachment, AIMessage
from apps.ai.services.conversations import last_message_preview


class AIConsentSerializer(serializers.Serializer):
    has_consented = serializers.BooleanField()
    current_policy_version = serializers.CharField()
    consented_at = serializers.DateTimeField(allow_null=True)


class AIConsentInputSerializer(serializers.Serializer):
    policy_version = serializers.CharField(max_length=16)
    consent = serializers.BooleanField()


class AIConsentRecordedSerializer(serializers.Serializer):
    has_consented = serializers.BooleanField()
    policy_version = serializers.CharField()
    consented_at = serializers.DateTimeField(allow_null=True)


class AIConversationListSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    title = serializers.CharField(allow_null=True)
    title_is_edited = serializers.BooleanField()
    last_message_preview = serializers.SerializerMethodField()
    created_at = serializers.DateTimeField()
    updated_at = serializers.DateTimeField()

    def get_last_message_preview(self, conversation) -> str:
        return last_message_preview(conversation)


class AIConversationSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    title = serializers.CharField(allow_null=True)
    title_is_edited = serializers.BooleanField()
    created_at = serializers.DateTimeField()
    updated_at = serializers.DateTimeField()


class AIConversationPageSerializer(serializers.Serializer):
    count = serializers.IntegerField()
    next = serializers.URLField(allow_null=True)
    previous = serializers.URLField(allow_null=True)
    results = AIConversationListSerializer(many=True)


class AIConversationTitleSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    title = serializers.CharField(allow_null=True)
    title_is_edited = serializers.BooleanField()
    updated_at = serializers.DateTimeField()


class AIConversationTitleInputSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=120, allow_blank=False)


class AIAttachmentSerializer(serializers.ModelSerializer):
    class Meta:
        model = AIAttachment
        fields = ["id", "original_name", "mime_type", "size_bytes"]
        read_only_fields = fields


class AIMessageSerializer(serializers.ModelSerializer):
    attachments = AIAttachmentSerializer(many=True, read_only=True)
    reply_to_id = serializers.IntegerField(read_only=True, allow_null=True)
    regenerated_from_id = serializers.IntegerField(read_only=True, allow_null=True)

    class Meta:
        model = AIMessage
        fields = [
            "id", "role", "content", "status", "attachments",
            "reply_to_id", "regenerated_from_id", "error_message", "created_at",
        ]
        read_only_fields = fields


class AIMessagePageSerializer(serializers.Serializer):
    count = serializers.IntegerField()
    next = serializers.URLField(allow_null=True)
    previous = serializers.URLField(allow_null=True)
    results = AIMessageSerializer(many=True)


class AIMessageCreateInputSerializer(serializers.Serializer):
    content = serializers.CharField(required=False, allow_blank=True, default="")
    attachment_ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1), required=False, default=list,
    )


class AIUploadIntentInputSerializer(serializers.Serializer):
    original_name = serializers.CharField(max_length=255)
    mime_type = serializers.CharField(max_length=120, required=False, allow_blank=True, default="")
    size_bytes = serializers.IntegerField(min_value=1)


class AIUploadIntentSerializer(serializers.Serializer):
    attachment_id = serializers.IntegerField()
    upload_url = serializers.CharField()
    headers = serializers.DictField(child=serializers.CharField())
    expires_at = serializers.DateTimeField()


class AIUploadCompleteSerializer(serializers.Serializer):
    attachment_id = serializers.IntegerField()
    status = serializers.CharField()
    original_name = serializers.CharField()
    mime_type = serializers.CharField()
    size_bytes = serializers.IntegerField()


class AIConversationDeleteSerializer(serializers.Serializer):
    deleted = serializers.BooleanField()
    attachment_cleanup = serializers.CharField()
