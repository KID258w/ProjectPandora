from django.conf import settings
from django.db import models


class BusinessAttachment(models.Model):
    class Purpose(models.TextChoices):
        COMPANY_ITEM = "company_item", "公司事项"
        TASK_DEFINITION = "task_definition", "任务定义"
        TASK_SUBMISSION = "task_submission", "任务成果"
        EMPLOYEE_CONTRACT = "employee_contract", "员工合同"

    class Status(models.TextChoices):
        PENDING = "pending", "待确认上传"
        READY = "ready", "可关联"
        LINKED = "linked", "已关联"
        DELETE_PENDING = "delete_pending", "待删除"

    uploader = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT,
        related_name="business_attachments",
    )
    legacy_source = models.OneToOneField(
        "content.CompanyItemAttachment", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="migrated_attachment",
    )
    purpose = models.CharField(max_length=24, choices=Purpose.choices)
    object_key = models.CharField(max_length=512, unique=True)
    original_name = models.CharField(max_length=255)
    mime_type = models.CharField(max_length=120)
    size_bytes = models.PositiveBigIntegerField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    created_at = models.DateTimeField(auto_now_add=True)
    intent_expires_at = models.DateTimeField(null=True, blank=True)
    orphan_expires_at = models.DateTimeField(null=True, blank=True)
    uploaded_at = models.DateTimeField(null=True, blank=True)
    delete_attempts = models.PositiveIntegerField(default=0)
    last_delete_error = models.CharField(max_length=500, blank=True, default="")

    class Meta:
        ordering = ["created_at", "id"]
        indexes = [
            models.Index(fields=["purpose", "status"], name="attachment_purpose_state"),
            models.Index(fields=["status", "orphan_expires_at"], name="attachment_orphan_expiry"),
        ]


class CompanyItemAttachmentLink(models.Model):
    item = models.ForeignKey(
        "content.CompanyImportantItem", on_delete=models.CASCADE, related_name="attachment_links",
    )
    attachment = models.OneToOneField(
        BusinessAttachment, on_delete=models.CASCADE, related_name="company_item_link",
    )
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "id"]
        constraints = [
            models.UniqueConstraint(fields=["item", "attachment"], name="unique_item_attachment_link"),
        ]


class TaskAttachmentLink(models.Model):
    task = models.ForeignKey("tasks.Task", on_delete=models.CASCADE, related_name="attachment_links")
    attachment = models.OneToOneField(
        BusinessAttachment, on_delete=models.CASCADE, related_name="task_link",
    )
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "id"]
        constraints = [
            models.UniqueConstraint(fields=["task", "attachment"], name="unique_task_attachment_link"),
        ]


class TaskSubmissionAttachmentLink(models.Model):
    submission = models.ForeignKey(
        "tasks.TaskSubmission", on_delete=models.CASCADE, related_name="attachment_links",
    )
    attachment = models.OneToOneField(
        BusinessAttachment, on_delete=models.CASCADE, related_name="submission_link",
    )
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["submission", "attachment"], name="unique_submission_attachment_link",
            ),
        ]


class EmployeeContractAttachmentLink(models.Model):
    class Role(models.TextChoices):
        MAIN = "main", "主合同"
        SUPPLEMENT = "supplement", "补充材料"

    contract = models.ForeignKey(
        "accounts.EmployeeContract", on_delete=models.PROTECT, related_name="file_links",
    )
    attachment = models.OneToOneField(
        BusinessAttachment, on_delete=models.PROTECT, related_name="employee_contract_link",
    )
    role = models.CharField(max_length=12, choices=Role.choices)
    sort_order = models.PositiveSmallIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["sort_order", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["contract"], condition=models.Q(role="main"), name="one_main_file_per_contract",
            ),
        ]
