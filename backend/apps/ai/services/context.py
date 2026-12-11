"""构造发给模型的上下文：只包含当前对话的历史与该条消息的附件。

硬性约束：这里不查询任务、日志、组织、员工或任何其他 Pandora 业务数据。

DeepSeek Files API（2026 版）在上传时就完成文档解析，对话中用
`{"type": "file", "file_id": ...}` 内容块引用；没有单独的“读取解析文本”接口。
"""
import logging
from datetime import datetime, timedelta
from datetime import timezone as dt_timezone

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


def _expiry_from_payload(uploaded):
    """上传响应里的 expires_at 是 Unix 时间戳；缺失时按本地 TTL 兜底。"""
    expires_at = uploaded.get("expires_at")
    if expires_at:
        try:
            return datetime.fromtimestamp(int(expires_at), tz=dt_timezone.utc)
        except (TypeError, ValueError, OSError):
            pass
    return timezone.now() + timedelta(seconds=settings.DEEPSEEK_FILE_TTL_SECONDS)


def ensure_attachment_file(attachment):
    """返回服务商文件 ID；引用缺失或过期时从 COS 原件重新上传。"""
    now = timezone.now()
    expires_at = attachment.deepseek_file_expires_at
    if attachment.deepseek_file_id and (expires_at is None or expires_at > now):
        return attachment.deepseek_file_id

    from apps.ai.services.attachments import download_object_bytes

    if attachment.deepseek_file_id:
        logger.info("DeepSeek file reference expired, re-uploading attachment %s", attachment.pk)
    content = download_object_bytes(attachment)
    uploaded = deepseek.upload_file(
        filename=attachment.original_name,
        content=content,
        mime_type=attachment.mime_type,
    )
    attachment.deepseek_file_id = uploaded["id"]
    attachment.deepseek_file_expires_at = _expiry_from_payload(uploaded)
    attachment.save(update_fields=["deepseek_file_id", "deepseek_file_expires_at"])
    return attachment.deepseek_file_id


def invalidate_attachment_file(attachment):
    """服务商拒绝文件引用时清空本地引用，下次请求重新上传。"""
    attachment.deepseek_file_id = ""
    attachment.deepseek_file_expires_at = None
    attachment.save(update_fields=["deepseek_file_id", "deepseek_file_expires_at"])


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
    """组装 OpenAI 兼容的 messages；有附件时使用 file 内容块。

    返回 `(messages, needs_file_model)`，由调用方决定是否切换到支持文件的模型。
    """
    messages = [{"role": "system", "content": CONTEXT_HEADER}]
    for row in history_messages(conversation, before_message=user_message, excluded_reply_to=excluded_reply_to):
        messages.append({"role": row.role, "content": row.content})
    if not deepseek.is_configured():
        raise deepseek.DeepSeekNotConfigured()

    text = (user_message.content or "").strip()
    file_ids = [ensure_attachment_file(attachment) for attachment in (attachments or [])]
    if not text and not file_ids:
        raise ValidationError({"content": "消息内容不能为空。"})
    if file_ids:
        blocks = [{"type": "text", "text": text}] if text else []
        blocks.extend({"type": "file", "file_id": file_id} for file_id in file_ids)
        messages.append({"role": "user", "content": blocks})
    else:
        messages.append({"role": "user", "content": text})
    return messages, bool(file_ids)
