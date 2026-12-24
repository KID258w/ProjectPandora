"""AI 聊天附件的私有 COS 存取：短时签名上传、完成校验、清理重试。"""
import uuid
from datetime import timedelta
from pathlib import PurePosixPath
from urllib.parse import quote

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import APIException, NotFound, ValidationError

from apps.ai.models import AIAttachment
from apps.attachments.storage import get_cos_client

# 首版支持常见图片、PDF、Word、Excel、PowerPoint 和 TXT。
MIME_BY_EXTENSION = {
    ".pdf": "application/pdf",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".webp": "image/webp",
    ".txt": "text/plain",
    ".doc": "application/msword",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".xls": "application/vnd.ms-excel",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".ppt": "application/vnd.ms-powerpoint",
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
}


class AIStorageUnavailable(APIException):
    status_code = 503
    default_detail = "对象存储暂时不可用，请稍后重试。"
    default_code = "ai_storage_unavailable"


def _cos_client():
    try:
        return get_cos_client()
    except ImproperlyConfigured as exc:
        raise AIStorageUnavailable("服务器尚未完成 COS 配置。") from exc
    except Exception as exc:
        raise AIStorageUnavailable() from exc


def _normalize_filename(value):
    name = str(value or "").replace("\\", "/").split("/")[-1]
    name = "".join(ch for ch in name if ord(ch) >= 32 and ord(ch) != 127).strip()
    if name in {"", ".", ".."}:
        raise ValidationError({"original_name": "请提供有效的文件名。"})
    return name[:255]


def validate_upload_metadata(original_name, mime_type, size_bytes):
    """校验单个文件：类型白名单 + 20 MiB 上限。服务端校验是最终依据。"""
    name = _normalize_filename(original_name)
    limit = settings.AI_ATTACHMENT_MAX_BYTES
    if size_bytes is None:
        raise ValidationError({"size_bytes": "请提供文件大小。"})
    if size_bytes > limit:
        limit_mb = max(1, limit // (1024 * 1024))
        raise ValidationError({"size_bytes": f"单个附件不能超过 {limit_mb} MB。"})
    if size_bytes <= 0:
        raise ValidationError({"size_bytes": "文件大小必须大于 0。"})
    expected_type = MIME_BY_EXTENSION.get(PurePosixPath(name).suffix.lower())
    if expected_type is None or expected_type not in settings.AI_ATTACHMENT_MIME_TYPES:
        raise ValidationError({
            "original_name": "仅支持图片、PDF、Word、Excel、PowerPoint 和 TXT 文件。",
        })
    supplied_type = (mime_type or "").lower().split(";")[0].strip()
    if supplied_type and supplied_type != "application/octet-stream" and supplied_type != expected_type:
        raise ValidationError({"mime_type": "文件扩展名与 MIME 类型不匹配。"})
    return name, expected_type


def _new_object_key():
    return f"ai-attachments/{uuid.uuid4().hex}"


def issue_upload_intent(*, actor, conversation, original_name, mime_type, size_bytes):
    name, canonical_mime = validate_upload_metadata(original_name, mime_type, size_bytes)
    client = _cos_client()
    now = timezone.now()
    expires_at = now + timedelta(seconds=settings.COS_UPLOAD_URL_TTL_SECONDS)
    attachment = AIAttachment.objects.create(
        uploader=actor,
        conversation=conversation,
        object_key=_new_object_key(),
        original_name=name,
        mime_type=canonical_mime,
        size_bytes=size_bytes,
        status=AIAttachment.Status.PENDING,
        intent_expires_at=expires_at,
        orphan_expires_at=now + timedelta(hours=settings.AI_ATTACHMENT_ORPHAN_TTL_HOURS),
    )
    try:
        upload_url = client.get_presigned_url(
            Bucket=settings.COS_BUCKET,
            Key=attachment.object_key,
            Method="PUT",
            Expired=settings.COS_UPLOAD_URL_TTL_SECONDS,
            Headers={"Content-Type": canonical_mime},
        )
    except Exception as exc:
        mark_delete_pending(attachment, "上传地址签发失败")
        raise AIStorageUnavailable() from exc
    return {
        "attachment_id": attachment.pk,
        "upload_url": upload_url,
        "headers": {"Content-Type": canonical_mime},
        "expires_at": expires_at,
    }


def _head_value(response, target):
    target = target.lower()
    for key, value in response.items():
        if str(key).lower() == target:
            return value
    return None


def mark_delete_pending(attachment, reason=""):
    attachment.status = AIAttachment.Status.DELETE_PENDING
    attachment.last_delete_error = str(reason)[:500]
    attachment.save(update_fields=["status", "last_delete_error"])


def confirm_upload(*, attachment_id, actor):
    attachment = AIAttachment.objects.filter(pk=attachment_id, uploader=actor).first()
    if attachment is None:
        raise NotFound("附件上传记录不存在。")
    if attachment.status in (AIAttachment.Status.READY, AIAttachment.Status.LINKED):
        return attachment
    if attachment.status != AIAttachment.Status.PENDING:
        raise ValidationError("该上传记录已失效，请重新选择文件。")
    if attachment.intent_expires_at is None or attachment.intent_expires_at <= timezone.now():
        mark_delete_pending(attachment, "上传地址已过期")
        raise ValidationError("上传地址已过期，请重新选择文件。")

    client = _cos_client()
    try:
        head = client.head_object(Bucket=settings.COS_BUCKET, Key=attachment.object_key)
    except Exception as exc:
        raise AIStorageUnavailable("COS 中暂时无法确认文件，请检查上传是否完成后重试。") from exc
    try:
        actual_size = int(_head_value(head, "Content-Length"))
    except (TypeError, ValueError):
        actual_size = -1
    actual_mime = str(_head_value(head, "Content-Type") or "").lower().split(";")[0].strip()
    if actual_size != attachment.size_bytes or actual_size > settings.AI_ATTACHMENT_MAX_BYTES:
        mark_delete_pending(attachment, "COS 对象大小与上传申请不一致")
        raise ValidationError({"attachment_id": "上传文件大小校验失败；该文件已进入清理队列。"})
    if actual_mime != attachment.mime_type:
        mark_delete_pending(attachment, "COS 对象类型与上传申请不一致")
        raise ValidationError({"attachment_id": "上传文件类型校验失败；该文件已进入清理队列。"})

    with transaction.atomic():
        locked = AIAttachment.objects.select_for_update().get(pk=attachment.pk)
        if locked.status == AIAttachment.Status.PENDING:
            locked.status = AIAttachment.Status.READY
            locked.uploaded_at = timezone.now()
            locked.save(update_fields=["status", "uploaded_at"])
        elif locked.status not in (AIAttachment.Status.READY, AIAttachment.Status.LINKED):
            raise ValidationError("该上传记录已失效，请重新选择文件。")
    return locked


def attachment_metadata(attachment):
    return {
        "id": attachment.pk,
        "original_name": attachment.original_name,
        "mime_type": attachment.mime_type,
        "size_bytes": attachment.size_bytes,
    }


def select_sendable_attachments(*, conversation, actor, attachment_ids):
    """按发送顺序取回附件：必须属于当前用户、当前对话，且已完成上传。"""
    ids = list(attachment_ids or [])
    limit = settings.AI_ATTACHMENTS_PER_MESSAGE
    if len(ids) > limit:
        raise ValidationError({"attachment_ids": f"每条消息最多附带 {limit} 个附件。"})
    if len(set(ids)) != len(ids):
        raise ValidationError({"attachment_ids": "附件 ID 不能重复。"})
    if not ids:
        return []
    rows = {
        row.pk: row
        for row in AIAttachment.objects.select_for_update().filter(pk__in=ids).order_by("created_at", "id")
    }
    missing = [attachment_id for attachment_id in ids if attachment_id not in rows]
    if missing:
        raise ValidationError({"attachment_ids": "有附件不存在或已过期，请重新上传。"})
    now = timezone.now()
    selected = []
    for attachment_id in ids:
        attachment = rows[attachment_id]
        if attachment.uploader_id != actor.pk or attachment.conversation_id != conversation.pk:
            raise ValidationError({"attachment_ids": "只能使用本人在当前对话中上传的附件。"})
        if attachment.status != AIAttachment.Status.READY:
            raise ValidationError({"attachment_ids": "附件尚未完成上传，或已关联到其他消息，请重新选择。"})
        if attachment.orphan_expires_at is None or attachment.orphan_expires_at <= now:
            raise ValidationError({"attachment_ids": "附件已过期，请重新上传。"})
        selected.append(attachment)
    return selected


def link_attachments(message, attachments):
    for attachment in attachments:
        attachment.message = message
        attachment.status = AIAttachment.Status.LINKED
        attachment.orphan_expires_at = None
        attachment.save(update_fields=["message", "status", "orphan_expires_at"])


def download_object_bytes(attachment):
    client = _cos_client()
    try:
        response = client.get_object(Bucket=settings.COS_BUCKET, Key=attachment.object_key)
        body = response.get("Body")
        if hasattr(body, "get_raw_stream"):
            data = body.get_raw_stream().read()
        else:
            data = body.read()
    except Exception as exc:
        raise AIStorageUnavailable("暂时无法读取附件原件，请稍后重试。") from exc
    if data is None:
        raise AIStorageUnavailable("附件原件读取为空，请稍后重试。")
    return data


def queue_conversation_attachments(conversation):
    """删除对话：立即撤销 Pandora 访问，并把 COS 原件加入可重试清理队列。"""
    attachments = AIAttachment.objects.filter(conversation=conversation)
    count = attachments.update(
        status=AIAttachment.Status.DELETE_PENDING,
        conversation=None,
        message=None,
        last_delete_error="对话已删除",
    )
    return count


def queue_expired_unlinked(now=None):
    now = now or timezone.now()
    expired = AIAttachment.objects.filter(
        status__in=[AIAttachment.Status.PENDING, AIAttachment.Status.READY],
        orphan_expires_at__lte=now,
    )
    return expired.update(
        status=AIAttachment.Status.DELETE_PENDING,
        last_delete_error="未关联附件超过保留时间",
    )


def process_delete_queue(*, limit=None):
    queryset = AIAttachment.objects.filter(status=AIAttachment.Status.DELETE_PENDING).order_by("created_at", "id")
    if limit:
        queryset = queryset[:limit]
    deleted = 0
    failed = 0
    for attachment in queryset:
        try:
            _cos_client().delete_object(Bucket=settings.COS_BUCKET, Key=attachment.object_key)
        except Exception as exc:
            attachment.delete_attempts += 1
            attachment.last_delete_error = str(exc)[:500]
            attachment.save(update_fields=["delete_attempts", "last_delete_error"])
            failed += 1
            continue
        if attachment.deepseek_file_id:
            delete_deepseek_file(attachment)
        attachment.delete()
        deleted += 1
    return deleted, failed


def delete_deepseek_file(attachment):
    """尽力删除服务商侧文件引用；失败不影响 COS 清理。"""
    from apps.ai.services import deepseek

    deepseek.delete_file(attachment.deepseek_file_id)


def download_url_for_name(original_name):
    return quote(original_name.encode("utf-8"), safe="")
