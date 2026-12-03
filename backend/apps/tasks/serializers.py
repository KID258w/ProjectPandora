from rest_framework import serializers

from apps.accounts.api_serializers import StrictInputMixin
from apps.attachments.serializers import AttachmentMetadataSerializer
from apps.logs.serializers import TagBriefSerializer, AuthorBriefSerializer

from .models import TaskNotification


class TaskCreateInputSerializer(StrictInputMixin, serializers.Serializer):
    assignee_ids = serializers.ListField(child=serializers.IntegerField(min_value=1), required=False)
    # Deprecated compatibility fields for clients deployed before unified assignees.
    assignee_id = serializers.IntegerField(min_value=1, required=False)
    secondary_assignee_ids = serializers.ListField(child=serializers.IntegerField(min_value=1), required=False)
    title = serializers.CharField(max_length=200, allow_blank=False, trim_whitespace=True)
    description = serializers.CharField(allow_blank=False, trim_whitespace=True)
    required_materials = serializers.CharField(allow_blank=True, trim_whitespace=True, required=False)
    association_note = serializers.CharField(allow_blank=True, trim_whitespace=True, required=False)
    estimated_start_at = serializers.DateTimeField(required=False, allow_null=True)
    due_at = serializers.DateTimeField()
    tag_ids = serializers.ListField(child=serializers.IntegerField(min_value=1), required=False)
    attachment_ids = serializers.ListField(child=serializers.IntegerField(min_value=1), required=False, allow_empty=True)

    def validate(self, attrs):
        if "assignee_ids" in attrs and ("assignee_id" in attrs or "secondary_assignee_ids" in attrs):
            raise serializers.ValidationError({"assignee_ids": "请只提交负责人列表。"})
        if "assignee_ids" not in attrs and "assignee_id" not in attrs:
            raise serializers.ValidationError({"assignee_ids": "至少选择一名负责人。"})
        if "assignee_ids" in attrs and not attrs["assignee_ids"]:
            raise serializers.ValidationError({"assignee_ids": "至少选择一名负责人。"})
        estimated_start = attrs.get("estimated_start_at")
        due_at = attrs.get("due_at")
        if estimated_start is not None and due_at is not None and estimated_start > due_at:
            raise serializers.ValidationError({"estimated_start_at": "预计开始时间不能晚于截止时间。"})
        return attrs


class TaskInputSerializer(StrictInputMixin, serializers.Serializer):
    assignee_ids = serializers.ListField(child=serializers.IntegerField(min_value=1), required=False)
    # Deprecated compatibility fields for clients deployed before unified assignees.
    assignee_id = serializers.IntegerField(min_value=1, required=False)
    secondary_assignee_ids = serializers.ListField(child=serializers.IntegerField(min_value=1), required=False)
    title = serializers.CharField(max_length=200, allow_blank=False, trim_whitespace=True, required=False)
    description = serializers.CharField(allow_blank=False, trim_whitespace=True, required=False)
    required_materials = serializers.CharField(allow_blank=True, trim_whitespace=True, required=False)
    association_note = serializers.CharField(allow_blank=True, trim_whitespace=True, required=False)
    estimated_start_at = serializers.DateTimeField(required=False, allow_null=True)
    due_at = serializers.DateTimeField(required=False)
    tag_ids = serializers.ListField(child=serializers.IntegerField(min_value=1), required=False)
    attachment_ids = serializers.ListField(child=serializers.IntegerField(min_value=1), required=False, allow_empty=True)

    def validate(self, attrs):
        if "assignee_ids" in attrs and ("assignee_id" in attrs or "secondary_assignee_ids" in attrs):
            raise serializers.ValidationError({"assignee_ids": "请只提交负责人列表。"})
        if "assignee_ids" in attrs and not attrs["assignee_ids"]:
            raise serializers.ValidationError({"assignee_ids": "至少选择一名负责人。"})
        estimated_start = attrs.get("estimated_start_at")
        due_at = attrs.get("due_at")
        if estimated_start is not None and due_at is not None and estimated_start > due_at:
            raise serializers.ValidationError({"estimated_start_at": "预计开始时间不能晚于截止时间。"})
        return attrs


class DecisionInputSerializer(StrictInputMixin, serializers.Serializer):
    decision = serializers.ChoiceField(choices=["approved", "returned"])
    comment = serializers.CharField(allow_blank=True, trim_whitespace=True, required=False)

    def validate(self, attrs):
        if attrs["decision"] == "returned" and not attrs.get("comment", "").strip():
            raise serializers.ValidationError({"comment": "退回必须填写原因。"})
        return attrs


class ReviewInputSerializer(StrictInputMixin, serializers.Serializer):
    decision = serializers.ChoiceField(choices=["accepted", "returned"])
    comment = serializers.CharField(allow_blank=True, trim_whitespace=True, required=False)

    def validate(self, attrs):
        if attrs["decision"] == "returned" and not attrs.get("comment", "").strip():
            raise serializers.ValidationError({"comment": "退回必须填写原因。"})
        return attrs


class UpdateInputSerializer(StrictInputMixin, serializers.Serializer):
    content = serializers.CharField(allow_blank=False, trim_whitespace=True)


class SubmissionInputSerializer(StrictInputMixin, serializers.Serializer):
    completion_note = serializers.CharField(allow_blank=False, trim_whitespace=True)
    materials_note = serializers.CharField(allow_blank=True, trim_whitespace=True, required=False)
    attachment_ids = serializers.ListField(child=serializers.IntegerField(min_value=1), required=False, allow_empty=True)


class CancelInputSerializer(StrictInputMixin, serializers.Serializer):
    reason = serializers.CharField(allow_blank=False, trim_whitespace=True)


class MarkReadInputSerializer(StrictInputMixin, serializers.Serializer):
    notification_ids = serializers.ListField(child=serializers.IntegerField(min_value=1), allow_empty=True)


class TaskSummarySerializer(serializers.Serializer):
    id = serializers.IntegerField()
    title = serializers.CharField()
    creator_id = serializers.IntegerField()
    assignee_id = serializers.IntegerField()
    creator_name = serializers.CharField()
    assignee_name = serializers.CharField()
    assignee_ids = serializers.ListField(child=serializers.IntegerField())
    assignee_names = serializers.CharField()
    approval_status = serializers.CharField()
    completion_status = serializers.CharField()
    lifecycle_status = serializers.CharField()
    estimated_start_at = serializers.DateTimeField(allow_null=True)
    due_at = serializers.DateTimeField()


class TaskApprovalSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    round = serializers.IntegerField()
    approver = AuthorBriefSerializer()
    decision = serializers.CharField()
    comment = serializers.CharField()
    submitted_at = serializers.DateTimeField()
    decided_at = serializers.DateTimeField(allow_null=True)


class TaskUpdateSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    author = AuthorBriefSerializer()
    content = serializers.CharField()
    created_at = serializers.DateTimeField()


class TaskSubmissionSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    submitted_by = AuthorBriefSerializer()
    completion_note = serializers.CharField()
    materials_note = serializers.CharField()
    review_status = serializers.CharField()
    reviewed_by = AuthorBriefSerializer(allow_null=True)
    review_comment = serializers.CharField()
    submitted_at = serializers.DateTimeField()
    reviewed_at = serializers.DateTimeField(allow_null=True)
    attachments = AttachmentMetadataSerializer(many=True)


class TaskDetailSerializer(TaskSummarySerializer):
    creator = AuthorBriefSerializer()
    assignee = AuthorBriefSerializer()
    assignees = AuthorBriefSerializer(many=True)
    secondary_assignees = AuthorBriefSerializer(many=True)
    description = serializers.CharField()
    required_materials = serializers.CharField()
    association_note = serializers.CharField()
    creator_department_id = serializers.IntegerField(allow_null=True)
    assignee_department_id = serializers.IntegerField(allow_null=True)
    completed_at = serializers.DateTimeField(allow_null=True)
    cancelled_at = serializers.DateTimeField(allow_null=True)
    cancellation_reason = serializers.CharField()
    created_at = serializers.DateTimeField()
    updated_at = serializers.DateTimeField()
    tags = TagBriefSerializer(many=True)
    attachments = AttachmentMetadataSerializer(many=True)
    approval_history = TaskApprovalSerializer(many=True)
    updates = TaskUpdateSerializer(many=True)
    submissions = TaskSubmissionSerializer(many=True)


class QueueItemSerializer(serializers.Serializer):
    task_id = serializers.IntegerField()
    title = serializers.CharField()
    creator = AuthorBriefSerializer()
    assignee = AuthorBriefSerializer()
    assignees = AuthorBriefSerializer(many=True)
    approver = AuthorBriefSerializer()
    approval_status = serializers.CharField()
    submitted_at = serializers.DateTimeField()


class HistoryItemSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    change_type = serializers.CharField()
    actor = AuthorBriefSerializer()
    changes = serializers.JSONField()
    created_at = serializers.DateTimeField()


class NotificationSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    notification_type = serializers.ChoiceField(choices=TaskNotification.Type.choices)
    approval_round = serializers.IntegerField(allow_null=True)
    approval_decision = serializers.CharField(allow_null=True)
    task_id = serializers.IntegerField()
    task_title = serializers.CharField()
    task_lifecycle_status = serializers.CharField()
    task_approval_status = serializers.CharField()
    task_completion_status = serializers.CharField()
    submission_id = serializers.IntegerField(allow_null=True)
    summary = serializers.CharField(allow_blank=True)
    is_read = serializers.BooleanField()
    resolved_at = serializers.DateTimeField(allow_null=True)
    created_at = serializers.DateTimeField()
    read_at = serializers.DateTimeField(allow_null=True)


class PersonSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    display_name = serializers.CharField()
    business_role = serializers.CharField()
    department_name = serializers.CharField(allow_null=True)
    team_name = serializers.CharField(allow_null=True)


class OrganizationTreeNodeSerializer(serializers.Serializer):
    node_type = serializers.ChoiceField(choices=["person", "department", "team"])
    id = serializers.IntegerField()
    name = serializers.CharField(required=False)
    display_name = serializers.CharField(required=False)
    business_role = serializers.CharField(required=False)
    department_name = serializers.CharField(required=False, allow_null=True)
    team_name = serializers.CharField(required=False, allow_null=True)
    children = serializers.SerializerMethodField()

    def get_children(self, obj) -> list[dict]:
        return OrganizationTreeNodeSerializer(obj.get("children", []), many=True).data


class OrganizationTreeSerializer(serializers.Serializer):
    scope = serializers.ChoiceField(choices=["company", "department", "team"])
    roots = OrganizationTreeNodeSerializer(many=True)


class OrganizationMemberProfileSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    is_self = serializers.BooleanField()
    can_view_tasks = serializers.BooleanField()
    can_view_work_views = serializers.BooleanField()
    can_view_logs = serializers.BooleanField()
    display_name = serializers.CharField()
    phone = serializers.CharField()
    business_role = serializers.CharField()
    department_name = serializers.CharField(allow_null=True)
    team_name = serializers.CharField(allow_null=True)
