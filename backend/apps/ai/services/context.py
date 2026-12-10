"""构造发给模型的上下文：只包含当前对话的历史与该条消息的附件。

硬性约束：这里不查询任务、日志、组织、员工或任何其他 Pandora 业务数据。
"""
import logging
from datetime import timedelta

from django.conf import settings
from django.db.models import Q
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.ai.models import AIMessage
from apps.ai.services import deepseek

logger = logging.getLogger(__name__)

CONTEXT_HEADER = (
    "你是 Pandora 企业工作 App 内的通用 AI 助手。只根据本对话中用户提供的文字和附件作答，"
    "不要声称能访问 Pandora 的任务、日志、组织或员工数据。"
)


class ContextTooLarge(ValidationError):
    """上下文超出模型预算；明确提示，不静默丢弃。"""


def _truncate(text, limit):
    if limit and len(text) > limit:
        return text[:limit]
    return text


def ensure_attachment_text(attachment):
    """取得附件在服务商侧的解析文本；引用过期时从 COS 原件重新上传。"""
    now = timezone.now()
    file_id = attachment.deepseek_file_id
    expired = (
        attachment.deepseek_file_expires_at is not None
        and attachment.deepseek_file_expires_at <= now
    )
    if file_id and not expired:
        try:
            return _truncate(deepseek.fetch_file_text(file_id), settings.AI_ATTACHMENT_TEXT_MAX_CHARS)
        except deepseek.DeepSeekFileExpired:
            logger.info("DeepSeek file reference expired, re-uploading attachment %s", attachment.pk)

    from apps.ai.services.attachments import download_object_bytes

    content = download_object_bytes(attachment)
    new_file_id = deepseek.upload_file(
        filename=attachment.original_name,
        content=content,
        mime_type=attachment.mime_type,
    )
    attachment.deepseek_file_id = new_file_id
    attachment.deepseek_file_expires_at = now + timedelta(seconds=settings.DEEPSEEK_FILE_TTL_SECONDS)
    attachment.save(update_fields=["deepseek_file_id", "deepseek_file_expires_at"])
    return _truncate(deepseek.fetch_file_text(new_file_id), settings.AI_ATTACHMENT_TEXT_MAX_CHARS)


def compose_user_content(message, attachments):
    """用户消息正文 + 附件解析文本；附件文本单独成块，便于模型区分来源。"""
    parts = []
    text = (message.content or "").strip()
    if text:
        parts.append(text)
    for attachment in attachments:
        extracted = ensure_attachment_text(attachment)
        parts.append(
            f"[用户上传的附件：{attachment.original_name}]\n{extracted}\n[附件结束：{attachment.original_name}]"
        )
    return "\n\n".join(parts)


def history_messages(conversation, *, before_message=None, excluded_reply_to=None):
    """当前对话中、本条消息之前、已完成或已停止且有内容的问答。"""
    queryset = AIMessage.objects.filter(
        conversation=conversation,
        status__in=[AIMessage.Status.COMPLETED, AIMessage.Status.STOPPED],
    ).exclude(content="")
    if before_message is not None:
        queryset = queryset.filter(
            Q(created_at__lt=before_message.created_at)
            | Q(created_at=before_message.created_at, pk__lt=before_message.pk)
        )
    if excluded_reply_to is not None:
        queryset = queryset.exclude(reply_to=excluded_reply_to)
    rows = list(queryset.order_by("created_at", "id"))
    return _apply_budget(rows)


def _apply_budget(rows):
    """从最新往回取，同时满足条数与字符数预算；不做静默丢弃的假象。"""
    kept = []
    used_chars = 0
    for row in reversed(rows):
        cost = len(row.content or "")
        if len(kept) >= settings.AI_CONTEXT_MAX_MESSAGES:
            break
        if kept and used_chars + cost > settings.AI_CONTEXT_MAX_CHARS:
            break
        if not kept and cost > settings.AI_CONTEXT_MAX_CHARS:
            raise ContextTooLarge("当前对话内容过长，请新建对话后继续。")
        kept.append(row)
        used_chars += cost
    return list(reversed(kept))


def build_chat_messages(*, conversation, user_message, attachments=None, excluded_reply_to=None):
    """组装 OpenAI 兼容的 messages 数组。"""
    messages = [{"role": "system", "content": CONTEXT_HEADER}]
    for row in history_messages(conversation, before_message=user_message, excluded_reply_to=excluded_reply_to):
        messages.append({"role": row.role, "content": row.content})
    if not deepseek.is_configured():
        raise deepseek.DeepSeekNotConfigured()
    content = compose_user_content(user_message, attachments or [])
    if not content.strip():
        raise ValidationError({"content": "消息内容不能为空。"})
    messages.append({"role": "user", "content": content})
    return messages
