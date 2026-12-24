from functools import partial
from zoneinfo import ZoneInfo

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import NotFound, ValidationError

from apps.attachments.models import BusinessAttachment, EmployeeContractAttachmentLink
from apps.attachments.services import (
    CONTRACT_PREVIEW_TYPES, MAX_ATTACHMENTS_PER_GROUP, attachment_metadata, has_attachment_link,
    mark_delete_pending, process_delete_queue, validate_upload_metadata,
)

from .audit import record_audit
from .models import AdminAuditLog, EmployeeContract, User


CONTRACT_ZONE = ZoneInfo("Asia/Shanghai")
CONTRACT_PURPOSE = BusinessAttachment.Purpose.EMPLOYEE_CONTRACT
DATE_FIELDS = ("signed_date", "start_date", "end_date")
UNSIGNED = "unsigned"
ACTIVE = "active"
PENDING_EFFECTIVE = "pending_effective"
EXPIRED = "expired"
CONTRACT_STATUS_CHOICES = (UNSIGNED, ACTIVE, PENDING_EFFECTIVE, EXPIRED)


def contract_timeline(records, today):
    history = sorted(records, key=lambda row: (row.signed_date, row.pk), reverse=True)
    # The earliest effective start wins on overlaps so a renewal cannot cut the
    # previous contract short. The signed date and ID break ties predictably.
    current = min(
        (record for record in history if record.start_date <= today <= record.end_date),
        key=lambda record: record.start_date, default=None,
    )
    pending = []
    past = []
    for record in history:
        if record == current:
            continue
        if record.start_date > today or (
            current and record.start_date > current.start_date and record.end_date > current.end_date
        ):
            pending.append(record)
        else:
            past.append(record)
    pending.sort(key=lambda record: record.start_date)
    expiring = bool(
        current and (current.end_date - today).days <= 14
        and not any(record.end_date > current.end_date for record in pending)
    )
    status = ACTIVE if current else (
        PENDING_EFFECTIVE if pending else (EXPIRED if history else UNSIGNED)
    )
    return {"status": status, "expiring_soon": expiring}, current, pending, past


def employee_for_contracts(user_id, *, lock=False):
    employees = User.objects.filter(account_type=User.AccountType.BUSINESS, pk=user_id)
    if lock:
        employees = employees.select_for_update()
    employee = employees.first()
    if employee is None:
        raise NotFound("员工不存在。")
    return employee


def file_data(link):
    attachment = link.attachment
    return {
        **attachment_metadata(attachment), "purpose": attachment.purpose,
        "role": link.role, "can_preview": attachment.mime_type in CONTRACT_PREVIEW_TYPES,
    }


def contract_data(contract):
    links = list(contract.file_links.all())
    main = next((link for link in links if link.role == EmployeeContractAttachmentLink.Role.MAIN), None)
    return {
        "id": contract.pk, "employee_id": contract.employee_id,
        **{field: getattr(contract, field) for field in DATE_FIELDS},
        "created_at": contract.created_at, "updated_at": contract.updated_at,
        "main_attachment": file_data(main) if main else None,
        "supplement_attachments": [
            file_data(link) for link in links if link.role == EmployeeContractAttachmentLink.Role.SUPPLEMENT
        ],
    }


def contract_archive(employee):
    records = employee.employee_contracts.prefetch_related("file_links__attachment")
    summary, current, pending, history = contract_timeline(records, timezone.localdate(timezone=CONTRACT_ZONE))
    return {
        "employee_id": employee.pk, "display_name": employee.display_name or employee.username,
        **summary, "current_contract": contract_data(current) if current else None,
        "pending_contracts": [contract_data(row) for row in pending],
        "history": [contract_data(row) for row in history],
    }


def _audit_snapshot(contract, links):
    return {
        "employee_id": contract.employee_id,
        **{field: getattr(contract, field).isoformat() for field in DATE_FIELDS},
        "files": [file_data(link) for link in links],
    }


def _verified_attachments(ids, current, actor):
    uploads = BusinessAttachment.objects.select_for_update().filter(pk__in=ids).order_by("pk")
    attachments = {row.pk: row for row in uploads}
    now = timezone.now()
    for index, attachment_id in enumerate(ids):
        attachment = attachments.get(attachment_id)
        retained = attachment_id in current
        field = "main_attachment_id" if index == 0 else "supplement_attachment_ids"
        if not attachment or attachment.purpose != CONTRACT_PURPOSE:
            raise ValidationError({field: "请选择已上传的合同文件。"})
        if retained and attachment.status == BusinessAttachment.Status.LINKED:
            continue
        if (retained or attachment.uploader_id != actor.pk
                or attachment.status != BusinessAttachment.Status.READY
                or attachment.uploaded_at is None
                or attachment.orphan_expires_at is None or attachment.orphan_expires_at <= now
                or has_attachment_link(attachment)):
            raise ValidationError({field: "只能关联本人刚上传且已通过校验的合同文件。"})
        name, mime_type = validate_upload_metadata(
            attachment.original_name, attachment.mime_type, attachment.size_bytes, purpose=CONTRACT_PURPOSE,
        )
        if (name, mime_type) != (attachment.original_name, attachment.mime_type):
            raise ValidationError({field: "合同文件元数据不匹配，请重新上传。"})
    return attachments


def _replace_files(contract, ids, current, attachments):
    main_id = ids[0]
    removed = set(current) - set(ids)
    for attachment_id in sorted(removed):
        link = current[attachment_id]
        link.delete()
        mark_delete_pending(link.attachment, "合同已移除该文件")

    # Demote the retained old main before promoting another retained file.
    for attachment_id in ids[1:]:
        link = current.get(attachment_id)
        if link is not None and link.role == EmployeeContractAttachmentLink.Role.MAIN:
            link.role = EmployeeContractAttachmentLink.Role.SUPPLEMENT
            link.save(update_fields=["role"])

    for index, attachment_id in enumerate(ids):
        role = (EmployeeContractAttachmentLink.Role.MAIN if attachment_id == main_id
                else EmployeeContractAttachmentLink.Role.SUPPLEMENT)
        link = current.get(attachment_id)
        if link is None:
            attachment = attachments[attachment_id]
            EmployeeContractAttachmentLink.objects.create(
                contract=contract, attachment=attachment, role=role, sort_order=index,
            )
            attachment.status = BusinessAttachment.Status.LINKED
            attachment.orphan_expires_at = None
            attachment.save(update_fields=["status", "orphan_expires_at"])
        elif (link.role, link.sort_order) != (role, index):
            link.role, link.sort_order = role, index
            link.save(update_fields=["role", "sort_order"])
    if removed:
        transaction.on_commit(partial(process_delete_queue, attachment_ids=removed), robust=True)


@transaction.atomic
def save_contract(*, user_id, actor, values, contract_id=None):
    employee = employee_for_contracts(user_id, lock=True)
    creating = contract_id is None
    if creating:
        contract = EmployeeContract(employee=employee, created_by=actor)
        current = {}
        before = None
    else:
        contract = employee.employee_contracts.select_for_update().filter(pk=contract_id).first()
        if contract is None:
            raise NotFound("合同不存在。")
        current = {link.attachment_id: link for link in contract.file_links.select_related("attachment")}
        before = _audit_snapshot(contract, current.values())

    dates = {field: values.get(field, getattr(contract, field)) for field in DATE_FIELDS}
    if dates["start_date"] > dates["end_date"]:
        raise ValidationError({"end_date": "结束日期不得早于开始日期。"})

    role = EmployeeContractAttachmentLink.Role
    old_main = next((link.attachment_id for link in current.values() if link.role == role.MAIN), None)
    old_supplements = [link.attachment_id for link in current.values() if link.role == role.SUPPLEMENT]
    main_id = values.get("main_attachment_id", old_main)
    supplements = values.get("supplement_attachment_ids", old_supplements)
    if main_id is None:
        raise ValidationError({"main_attachment_id": "必须上传一份主合同。"})
    ids = [main_id, *supplements]
    if len(ids) > MAX_ATTACHMENTS_PER_GROUP or len(set(ids)) != len(ids):
        raise ValidationError({"supplement_attachment_ids": "最多 9 份补充材料，且文件不能重复。"})
    attachments = _verified_attachments(ids, current, actor)

    if not creating and ids == list(current) and all(
        getattr(contract, field) == value for field, value in dates.items()
    ):
        return contract

    action = "edit"
    if creating:
        extends_history = employee.employee_contracts.filter(
            start_date__lt=dates["start_date"], end_date__lt=dates["end_date"],
        ).exists()
        action = "renew" if extends_history else "create"
    for field, value in dates.items():
        setattr(contract, field, value)
    contract.updated_by = actor
    contract.save()
    _replace_files(contract, ids, current, attachments)
    record_audit(
        actor=actor, module=AdminAuditLog.Module.EMPLOYEE_CONTRACTS, action=action,
        object_type="employee_contract", object_id=contract.pk, before=before,
        after=_audit_snapshot(contract, contract.file_links.select_related("attachment")),
    )
    return contract
