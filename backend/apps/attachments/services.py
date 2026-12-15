import time
import uuid
from datetime import timedelta
from pathlib import PurePosixPath
from urllib.parse import quote

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.db import transaction
from django.db.models import F, Q
from django.utils import timezone
from rest_framework.exceptions import APIException, NotFound, ValidationError

from apps.content.models import CompanyImportantItem, CompanyItemAttachment
from apps.tasks.models import Task, TaskSubmission

from .models import (
    BusinessAttachment,
    CompanyItemAttachmentLink,
    EmployeeContractAttachmentLink,
    TaskAttachmentLink,
    TaskSubmissionAttachmentLink,
)
from .storage import get_cos_client

MIME_BY_EXTENSION = {
    ".pdf": "application/pdf",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".txt": "text/plain",
    ".doc": "application/msword",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".xls": "application/vnd.ms-excel",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}
MAX_ATTACHMENTS_PER_GROUP = 10
MAX_CONTRACT_FILE_BYTES = 10 * 1024 * 1024
CONTRACT_PREVIEW_TYPES = {"application/pdf", "image/png", "image/jpeg"}
ASSOCIATIONS = {
    BusinessAttachment.Purpose.COMPANY_ITEM: (CompanyItemAttachmentLink, "item"),
    BusinessAttachment.Purpose.TASK_DEFINITION: (TaskAttachmentLink, "task"),
    BusinessAttachment.Purpose.TASK_SUBMISSION: (TaskSubmissionAttachmentLink, "submission"),
}


class COSUnavailable(APIException):
    status_code = 503
    default_detail = "对象存储暂时不可用，请稍后重试。"
    default_code = "cos_unavailable"


def _cos_client(*, timeout_seconds=None, retry=3):
    try:
        return get_cos_client(timeout_seconds=timeout_seconds, retry=retry)
    except ImproperlyConfigured as exc:
        raise COSUnavailable("服务器尚未完成 COS 配置。") from exc
    except Exception as exc:
        raise COSUnavailable() from exc


def _normalize_filename(value):
    # Treat both Windows and POSIX separators as path delimiters; only keep the display name.
    name = str(value or "").replace("\\", "/").split("/")[-1]
    name = "".join(character for character in name if ord(character) >= 32 and ord(character) != 127).strip()
    if name in {"", ".", ".."}:
        raise ValidationError({"original_name": "请提供有效的文件名。"})
    return name[:255]


def upload_size_limit(purpose):
    limit = settings.BUSINESS_ATTACHMENT_MAX_BYTES
    return min(limit, MAX_CONTRACT_FILE_BYTES) if purpose == BusinessAttachment.Purpose.EMPLOYEE_CONTRACT else limit


def validate_upload_metadata(original_name, mime_type, size_bytes, *, purpose=None):
    name = _normalize_filename(original_name)
    if purpose == BusinessAttachment.Purpose.EMPLOYEE_CONTRACT and size_bytes <= 0:
        raise ValidationError({"size_bytes": "合同文件不能为空。"})
    limit = upload_size_limit(purpose)
    if size_bytes > limit:
        raise ValidationError({"size_bytes": f"单个附件不能超过 {limit / (1024 * 1024):g} MiB。"})
    expected_type = MIME_BY_EXTENSION.get(PurePosixPath(name).suffix.lower())
    if expected_type is None or expected_type not in settings.BUSINESS_ATTACHMENT_MIME_TYPES:
        raise ValidationError({"original_name": "仅支持 PDF、PNG、JPEG、TXT、DOC、DOCX、XLS 和 XLSX 文件。"})
    supplied_type = (mime_type or "").lower().split(";")[0].strip()
    if supplied_type and supplied_type != "application/octet-stream" and supplied_type != expected_type:
        raise ValidationError({"mime_type": "文件扩展名与 MIME 类型不匹配。"})
    return name, expected_type


def new_object_key(purpose):
    prefix = {
        BusinessAttachment.Purpose.COMPANY_ITEM: "company-items",
        BusinessAttachment.Purpose.TASK_DEFINITION: "task-definitions",
        BusinessAttachment.Purpose.TASK_SUBMISSION: "task-submissions",
        BusinessAttachment.Purpose.EMPLOYEE_CONTRACT: "employee-contracts",
    }[purpose]
    return f"business-attachments/{prefix}/{uuid.uuid4().hex}"


def issue_upload_intent(*, actor, purpose, original_name, mime_type, size_bytes):
    if purpose not in BusinessAttachment.Purpose.values:
        raise ValidationError({"purpose": "附件用途无效。"})
    name, canonical_mime = validate_upload_metadata(original_name, mime_type, size_bytes, purpose=purpose)
    headers = {"Content-Type": canonical_mime}
    if purpose == BusinessAttachment.Purpose.EMPLOYEE_CONTRACT:
        headers["x-cos-forbid-overwrite"] = "true"
    client = _cos_client()
    now = timezone.now()
    expires_at = now + timedelta(seconds=settings.COS_UPLOAD_URL_TTL_SECONDS)
    attachment = BusinessAttachment.objects.create(
        uploader=actor,
        purpose=purpose,
        object_key=new_object_key(purpose),
        original_name=name,
        mime_type=canonical_mime,
        size_bytes=size_bytes,
        status=BusinessAttachment.Status.PENDING,
        intent_expires_at=expires_at,
        orphan_expires_at=now + timedelta(hours=settings.BUSINESS_ATTACHMENT_ORPHAN_TTL_HOURS),
    )
    try:
        upload_url = client.get_presigned_url(
            Bucket=settings.COS_BUCKET,
            Key=attachment.object_key,
            Method="PUT",
            Expired=settings.COS_UPLOAD_URL_TTL_SECONDS,
            Headers=headers,
        )
    except Exception as exc:
        attachment.status = BusinessAttachment.Status.DELETE_PENDING
        attachment.last_delete_error = "上传地址签发失败"
        attachment.save(update_fields=["status", "last_delete_error"])
        raise COSUnavailable() from exc
    return {
        "attachment_id": attachment.pk,
        "upload_url": upload_url,
        "headers": headers,
        "expires_at": expires_at,
    }


def _head_value(response, target):
    target = target.lower()
    for key, value in response.items():
        if str(key).lower() == target:
            return value
    return None


def mark_delete_pending(attachment, reason=""):
    attachment.status = BusinessAttachment.Status.DELETE_PENDING
    attachment.last_delete_error = reason[:500]
    attachment.save(update_fields=["status", "last_delete_error"])


def confirm_upload(*, attachment_id, actor, purposes=None):
    uploads = BusinessAttachment.objects.filter(pk=attachment_id, uploader=actor)
    if purposes is not None:
        uploads = uploads.filter(purpose__in=purposes)
    attachment = uploads.first()
    if attachment is None:
        raise NotFound("附件上传记录不存在。")
    if attachment.status in (BusinessAttachment.Status.READY, BusinessAttachment.Status.LINKED):
        return {"id": attachment.pk, "status": attachment.status}
    if attachment.status != BusinessAttachment.Status.PENDING:
        raise ValidationError("该上传记录已失效，请重新选择文件。")
    if attachment.intent_expires_at is None or attachment.intent_expires_at <= timezone.now():
        mark_delete_pending(attachment, "上传地址已过期")
        raise ValidationError("上传地址已过期，请重新选择文件。")

    client = _cos_client(
        timeout_seconds=settings.BUSINESS_ATTACHMENT_COS_TIMEOUT_SECONDS,
        retry=0,
    )
    try:
        head = client.head_object(Bucket=settings.COS_BUCKET, Key=attachment.object_key)
    except Exception as exc:
        raise COSUnavailable("COS 中暂时无法确认文件，请检查上传是否完成后重试。") from exc
    actual_size = _head_value(head, "Content-Length")
    actual_mime = _head_value(head, "Content-Type")
    try:
        actual_size = int(actual_size)
    except (TypeError, ValueError):
        actual_size = -1
    actual_mime = str(actual_mime or "").lower().split(";")[0].strip()
    if actual_size != attachment.size_bytes or actual_size > upload_size_limit(attachment.purpose):
        mark_delete_pending(attachment, "COS 对象大小与上传申请不一致")
        raise ValidationError({"attachment_id": "上传文件大小校验失败；该文件已进入清理队列。"})
    if actual_mime != attachment.mime_type:
        mark_delete_pending(attachment, "COS 对象类型与上传申请不一致")
        raise ValidationError({"attachment_id": "上传文件类型校验失败；该文件已进入清理队列。"})

    with transaction.atomic():
        locked = BusinessAttachment.objects.select_for_update().get(pk=attachment.pk)
        if locked.status == BusinessAttachment.Status.PENDING:
            locked.status = BusinessAttachment.Status.READY
            locked.uploaded_at = timezone.now()
            locked.save(update_fields=["status", "uploaded_at"])
        elif locked.status not in (BusinessAttachment.Status.READY, BusinessAttachment.Status.LINKED):
            raise ValidationError("该上传记录已失效，请重新选择文件。")
    return {"id": locked.pk, "status": locked.status}


def attachment_metadata(attachment):
    return {
        "id": attachment.pk,
        "original_name": attachment.original_name,
        "mime_type": attachment.mime_type,
        "size_bytes": attachment.size_bytes,
    }


def read_attachment_content(attachment, *, timeout_seconds=None, cos_timeout_seconds=None):
    """Read a bounded private COS object into memory for a transient server task."""
    client_timeout = cos_timeout_seconds if cos_timeout_seconds is not None else timeout_seconds
    client = _cos_client(timeout_seconds=client_timeout)
    limit = upload_size_limit(attachment.purpose)
    deadline = time.monotonic() + timeout_seconds if timeout_seconds is not None else None
    stream = None
    try:
        response = client.get_object(Bucket=settings.COS_BUCKET, Key=attachment.object_key)
        body = response.get("Body")
        stream = body.get_raw_stream() if hasattr(body, "get_raw_stream") else body
        if stream is None:
            raise ValueError("COS response did not include an object body")
        content = bytearray()
        while len(content) <= limit:
            if deadline is not None and time.monotonic() >= deadline:
                raise TimeoutError("COS object read exceeded its deadline")
            chunk = stream.read(min(64 * 1024, limit + 1 - len(content)))
            if not chunk:
                break
            content.extend(chunk)
        if deadline is not None and time.monotonic() > deadline:
            raise TimeoutError("COS object read exceeded its deadline")
        content = bytes(content)
    except Exception as exc:
        raise COSUnavailable("暂时无法读取合同文件，请稍后重试。") from exc
    finally:
        close = getattr(stream, "close", None)
        if callable(close):
            try:
                close()
            except Exception:
                pass
    if not content:
        raise ValidationError("合同文件内容为空，请重新上传。")
    if len(content) > limit:
        raise ValidationError("合同文件超过允许大小，请重新上传。")
    return content


def _links_for(parent, purpose):
    model, parent_field = ASSOCIATIONS[purpose]
    return model.objects.filter(**{parent_field: parent}).select_related("attachment").order_by("sort_order", "id")


def attachments_for(parent, purpose):
    return [attachment_metadata(link.attachment) for link in _links_for(parent, purpose)]


def has_attachment_link(attachment):
    return (
        CompanyItemAttachmentLink.objects.filter(attachment=attachment).exists()
        or TaskAttachmentLink.objects.filter(attachment=attachment).exists()
        or TaskSubmissionAttachmentLink.objects.filter(attachment=attachment).exists()
        or EmployeeContractAttachmentLink.objects.filter(attachment=attachment).exists()
    )


def replace_attachment_set(*, parent, purpose, attachment_ids, actor):
    ids = list(attachment_ids or [])
    if len(ids) > MAX_ATTACHMENTS_PER_GROUP:
        raise ValidationError({"attachment_ids": f"一个附件组最多添加 {MAX_ATTACHMENTS_PER_GROUP} 个文件。"})
    if len(set(ids)) != len(ids):
        raise ValidationError({"attachment_ids": "附件 ID 不能重复。"})
    model, parent_field = ASSOCIATIONS[purpose]
    legacy_links = (
        CompanyItemAttachment.objects.filter(item=parent, migrated_attachment__isnull=True)
        if purpose == BusinessAttachment.Purpose.COMPANY_ITEM else None
    )
    if legacy_links is not None and legacy_links.exists():
        raise ValidationError({"attachment_ids": "发现尚未迁移的旧版本地附件，请先运行旧附件迁移命令。"})

    current_links = list(_links_for(parent, purpose))
    current = {link.attachment_id: link for link in current_links}
    current_ids = [link.attachment_id for link in current_links]
    if current_ids == ids:
        return {"changed": False, "before": attachments_for(parent, purpose), "after": attachments_for(parent, purpose)}

    attachments = {
        row.pk: row for row in BusinessAttachment.objects.select_for_update().filter(pk__in=ids)
    }
    missing = [attachment_id for attachment_id in ids if attachment_id not in attachments]
    if missing:
        raise ValidationError({"attachment_ids": "有附件不存在或已过期，请重新上传。"})
    now = timezone.now()
    for attachment_id in ids:
        attachment = attachments[attachment_id]
        if attachment.purpose != purpose:
            raise ValidationError({"attachment_ids": "附件用途与当前业务记录不匹配。"})
        if attachment_id in current:
            continue
        if (attachment.uploader_id != actor.pk
                or attachment.status != BusinessAttachment.Status.READY
                or attachment.orphan_expires_at is None
                or attachment.orphan_expires_at <= now
                or has_attachment_link(attachment)):
            raise ValidationError({"attachment_ids": "只能关联本人刚上传且尚未关联的有效附件。"})

    before = [attachment_metadata(link.attachment) for link in current_links]
    requested = set(ids)
    for attachment_id, link in current.items():
        if attachment_id not in requested:
            attachment = link.attachment
            link.delete()
            mark_delete_pending(attachment, "业务记录已移除该附件")
    for index, attachment_id in enumerate(ids):
        if attachment_id in current:
            link = current[attachment_id]
            if link.sort_order != index:
                link.sort_order = index
                link.save(update_fields=["sort_order"])
            continue
        attachment = attachments[attachment_id]
        model.objects.create(**{parent_field: parent, "attachment": attachment, "sort_order": index})
        attachment.status = BusinessAttachment.Status.LINKED
        attachment.orphan_expires_at = None
        attachment.save(update_fields=["status", "orphan_expires_at"])
    return {"changed": True, "before": before, "after": attachments_for(parent, purpose)}


def linked_attachment(attachment):
    if attachment.status != BusinessAttachment.Status.LINKED:
        raise NotFound("附件不存在。")
    try:
        return attachment.company_item_link.item
    except CompanyItemAttachmentLink.DoesNotExist:
        pass
    try:
        return attachment.task_link.task
    except TaskAttachmentLink.DoesNotExist:
        pass
    try:
        return attachment.submission_link.submission
    except TaskSubmissionAttachmentLink.DoesNotExist:
        raise NotFound("附件不存在。")


def issue_download_url(attachment, *, inline=False):
    client = _cos_client()
    expires_at = timezone.now() + timedelta(seconds=settings.COS_DOWNLOAD_URL_TTL_SECONDS)
    encoded_name = quote(attachment.original_name.encode("utf-8"), safe="")
    disposition = f"{'inline' if inline else 'attachment'}; filename=download; filename*=UTF-8''{encoded_name}"
    params = {"response-content-disposition": disposition}
    if attachment.purpose == BusinessAttachment.Purpose.EMPLOYEE_CONTRACT:
        params.update({"response-cache-control": "no-store", "response-content-type": attachment.mime_type})
    try:
        url = client.get_presigned_url(
            Bucket=settings.COS_BUCKET,
            Key=attachment.object_key,
            Method="GET",
            Expired=settings.COS_DOWNLOAD_URL_TTL_SECONDS,
            Params=params,
        )
    except Exception as exc:
        raise COSUnavailable() from exc
    return {"url": url, "expires_at": expires_at}


def delete_cos_object(attachment):
    client = _cos_client()
    client.delete_object(Bucket=settings.COS_BUCKET, Key=attachment.object_key)


def queue_expired_unlinked(now=None):
    now = now or timezone.now()
    BusinessAttachment.objects.filter(
        status__in=[BusinessAttachment.Status.PENDING, BusinessAttachment.Status.READY],
        orphan_expires_at__lte=now,
        legacy_source__isnull=True,
    ).update(status=BusinessAttachment.Status.DELETE_PENDING, last_delete_error="未关联附件超过保留时间")
    for attachment in BusinessAttachment.objects.filter(status=BusinessAttachment.Status.LINKED).iterator():
        if not has_attachment_link(attachment):
            BusinessAttachment.objects.filter(pk=attachment.pk, status=BusinessAttachment.Status.LINKED).update(
                status=BusinessAttachment.Status.DELETE_PENDING, last_delete_error="业务记录已删除",
            )


def process_delete_queue(*, limit=None, attachment_ids=None):
    # A signed PUT could recreate a removed contract object until it expires.
    queryset = BusinessAttachment.objects.filter(status=BusinessAttachment.Status.DELETE_PENDING).exclude(
        Q(purpose=BusinessAttachment.Purpose.EMPLOYEE_CONTRACT, intent_expires_at__gt=timezone.now()),
    ).order_by("created_at", "id")
    if attachment_ids is not None:
        queryset = queryset.filter(pk__in=attachment_ids)
    if limit:
        queryset = queryset[:limit]
    deleted = 0
    failed = 0
    for attachment in queryset:
        try:
            delete_cos_object(attachment)
        except Exception as exc:
            if attachment.purpose == BusinessAttachment.Purpose.EMPLOYEE_CONTRACT:
                reason = "COS 对象删除失败，请重试。"
            else:
                reason = str(exc)[:500]
            BusinessAttachment.objects.filter(pk=attachment.pk).update(
                delete_attempts=F("delete_attempts") + 1, last_delete_error=reason,
            )
            failed += 1
            continue
        legacy = attachment.legacy_source
        old_file = legacy.file_key if legacy and legacy.file_key else None
        attachment.delete()
        if old_file:
            old_file.delete(save=False)
        if legacy:
            legacy.delete()
        deleted += 1
    return deleted, failed
