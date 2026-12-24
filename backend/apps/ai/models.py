"""Pandora AI 助手：对话、消息、附件与数据处理同意记录。

设计约束（见 openspec/changes/ai-work-assistant）：
- 所有记录按用户隔离，不向 Web 管理端提供任何读取入口。
- 只保存用户在当前对话中主动发送的消息和附件，不关联任何业务数据。
- 附件原件保存在私有 COS；DeepSeek 文件引用只是可过期的临时引用。
"""
from django.conf import settings
from django.db import models


class AIConsentRecord(models.Model):
    """用户对某一版 AI 数据处理说明的明确同意记录。"""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="ai_consent_records",
    )
    policy_version = models.CharField(max_length=16)
    consented_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-consented_at", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "policy_version"], name="unique_ai_consent_per_version",
            ),
        ]
        indexes = [models.Index(fields=["user", "consented_at"], name="ai_consent_user_time")]

    def __str__(self):
        return f"{self.user_id}@{self.policy_version}"


class AIConversation(models.Model):
    """一个用户自己的 AI 对话；不同对话之间不共享任何上下文。"""

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="ai_conversations",
    )
    title = models.CharField(max_length=120, null=True, blank=True)
    # 用户手动改过标题后，自动标题不得再覆盖。
    title_is_edited = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at", "-id"]
        indexes = [models.Index(fields=["owner", "-updated_at"], name="ai_conversation_owner_time")]

    def __str__(self):
        return f"conversation {self.pk}"


class AIMessage(models.Model):
    class Role(models.TextChoices):
        USER = "user", "用户"
        ASSISTANT = "assistant", "助手"

    class Status(models.TextChoices):
        GENERATING = "generating", "生成中"
        COMPLETED = "completed", "已完成"
        FAILED = "failed", "失败"
        STOPPED = "stopped", "已停止"

    conversation = models.ForeignKey(AIConversation, on_delete=models.CASCADE, related_name="messages")
    role = models.CharField(max_length=12, choices=Role.choices)
    content = models.TextField(blank=True, default="")
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.COMPLETED)
    # 助手消息回答的那条用户消息；用于重新生成和上下文拼装。
    reply_to = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="answers",
    )
    # 重新生成时，指向被替代的旧回答；旧回答保留为历史记录。
    regenerated_from = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="regenerated_answers",
    )
    model_name = models.CharField(max_length=64, blank=True, default="")
    error_message = models.CharField(max_length=300, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["created_at", "id"]
        indexes = [
            models.Index(fields=["conversation", "created_at"], name="ai_message_conv_time"),
            models.Index(fields=["conversation", "role"], name="ai_message_conv_role"),
        ]

    def __str__(self):
        return f"message {self.pk} ({self.role}, {self.status})"


class AIAttachment(models.Model):
    """AI 聊天附件：原件在私有 COS，DeepSeek 侧只有可过期的文件引用。"""

    class Status(models.TextChoices):
        PENDING = "pending", "待确认上传"
        READY = "ready", "可关联"
        LINKED = "linked", "已关联"
        DELETE_PENDING = "delete_pending", "待删除"

    uploader = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT,
        related_name="ai_attachments",
    )
    # 删除对话时保留附件行用于重试 COS 清理，因此这里使用 SET_NULL。
    conversation = models.ForeignKey(
        AIConversation, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="attachments",
    )
    message = models.ForeignKey(
        AIMessage, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="attachments",
    )
    object_key = models.CharField(max_length=512, unique=True)
    original_name = models.CharField(max_length=255)
    mime_type = models.CharField(max_length=120)
    size_bytes = models.PositiveBigIntegerField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    created_at = models.DateTimeField(auto_now_add=True)
    intent_expires_at = models.DateTimeField(null=True, blank=True)
    orphan_expires_at = models.DateTimeField(null=True, blank=True)
    uploaded_at = models.DateTimeField(null=True, blank=True)
    # DeepSeek Files API 的临时引用；为空或已过期时需要重新上传。
    deepseek_file_id = models.CharField(max_length=120, blank=True, default="")
    deepseek_file_expires_at = models.DateTimeField(null=True, blank=True)
    delete_attempts = models.PositiveIntegerField(default=0)
    last_delete_error = models.CharField(max_length=500, blank=True, default="")

    class Meta:
        ordering = ["created_at", "id"]
        indexes = [
            models.Index(fields=["status", "orphan_expires_at"], name="ai_attachment_orphan"),
            models.Index(fields=["uploader", "status"], name="ai_attachment_owner_state"),
            models.Index(fields=["message", "created_at"], name="ai_attachment_message"),
        ]

    def __str__(self):
        return f"attachment {self.pk} ({self.original_name})"
