from datetime import datetime

from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError

from apps.accounts.authentication import has_complete_supervisor_chain
from apps.accounts.models import User
from apps.attachments.models import TaskAttachmentLink
from apps.attachments.services import attachment_metadata
from apps.logs.views import descendants
from apps.tags.models import TaskTag
from apps.tags.services import validate_tag_ids

from .models import Task, TaskApprovalRecord, TaskNotification, TaskSecondaryAssignee


def assignable_users(user):
    base = User.objects.filter(account_type=User.AccountType.BUSINESS, is_active=True)
    if user.business_role == User.Role.FOUNDER:
        queryset = base
    elif user.business_role == User.Role.DEPARTMENT_MANAGER:
        queryset = base.filter(
            Q(pk=user.pk) |
            Q(business_role=User.Role.TEAM_LEADER, department_id=user.department_id) |
            Q(business_role=User.Role.DEPARTMENT_MANAGER) & ~Q(department_id=user.department_id)
        )
    elif user.business_role == User.Role.TEAM_LEADER:
        queryset = base.filter(Q(pk=user.pk) | Q(business_role=User.Role.EMPLOYEE, team_id=user.team_id))
    else:
        queryset = base.filter(pk=user.pk)
    return [candidate for candidate in queryset.select_related("department", "team", "manager").order_by("id")
            if has_complete_supervisor_chain(candidate)]


def validate_assignee(creator, assignee_id, *, eligible=None):
    if eligible is None:
        eligible = {user.pk: user for user in assignable_users(creator)}
    if assignee_id not in eligible:
        raise ValidationError({"assignee_id": "负责人不在可指派范围内或已停用。"})
    return eligible[assignee_id]


def validate_assignee_ids(creator, assignee_ids):
    if not assignee_ids:
        raise ValidationError({"assignee_ids": "至少选择一名负责人。"})
    if len(assignee_ids) != len(set(assignee_ids)):
        raise ValidationError({"assignee_ids": "负责人不能重复。"})
    eligible = {user.pk: user for user in assignable_users(creator)}
    if any(user_id not in eligible for user_id in assignee_ids):
        raise ValidationError({"assignee_ids": "负责人不在可指派范围内或已停用。"})
    return [eligible[user_id] for user_id in assignee_ids]


def validate_task_assignees(creator, primary_id, secondary_ids):
    """Backward-compatible wrapper for callers using the former split fields."""
    users = validate_assignee_ids(creator, [primary_id, *secondary_ids])
    return users[0], users[1:]


def task_assignees(task):
    """Return the unified assignee set, retaining the legacy FK as its first entry."""
    primary = task.assignee
    others = task.secondary_assignees.select_related("department", "team", "manager").order_by("pk")
    return [primary, *(user for user in others if user.pk != primary.pk)]


def assigned_to(user_ids):
    """Match either assignment role without multiplying task rows."""
    secondary = TaskSecondaryAssignee.objects.filter(user_id__in=user_ids)
    return Q(assignee_id__in=user_ids) | Q(pk__in=secondary.values("task_id"))


def responsible_for(task, user):
    return task.assignee_id == user.pk or task.secondary_assignees.filter(pk=user.pk).exists()


def responsible_ids(task):
    return {task.assignee_id, *task.secondary_assignees.values_list("pk", flat=True)}


def subordinate_ids(user):
    return {u.pk for u in descendants(user) if has_complete_supervisor_chain(u)}


def visible_task(request, pk):
    task = Task.objects.select_related("creator", "assignee").filter(pk=pk).first()
    if task is None:
        raise NotFound("任务不存在。")
    user = request.user
    if task.creator_id == user.pk:
        return task
    if task.approval_status == Task.Approval.PENDING:
        if task.approval_records.filter(decision=TaskApprovalRecord.Decision.PENDING, approver=user).exists():
            return task
    elif task.approval_status == Task.Approval.APPROVED:
        if responsible_for(task, user):
            return task
        reports = subordinate_ids(user)
        if task.creator_id in reports or reports.intersection(responsible_ids(task)):
            return task
    raise NotFound("任务不存在。")


def require_creator(task, user):
    if task.creator_id != user.pk:
        raise PermissionDenied("仅直接派发者可执行此操作。")


def require_assignee(task, user):
    if task.assignee_id != user.pk:
        raise PermissionDenied("仅任务负责人可执行此操作。")


def require_executable(task, user, *, allow_secondary=True):
    # `allow_secondary` remains accepted for older callers, but all assignees now
    # have the same progress and submission permissions.
    if not responsible_for(task, user):
        raise PermissionDenied("仅任务负责人可执行此操作。")
    if task.approval_status != Task.Approval.APPROVED or task.lifecycle_status != Task.Lifecycle.ACTIVE or task.completion_status != Task.Completion.UNFINISHED:
        raise ValidationError("任务尚不可执行、已完成或已取消。")


def create_approval_round(task):
    approver = task.creator.manager
    if approver is None or not has_complete_supervisor_chain(approver):
        raise ValidationError("创建人直属上级不可用，无法送审。")
    last = task.approval_records.order_by("-round").first()
    record = TaskApprovalRecord.objects.create(task=task, round=(last.round + 1 if last else 1), approver=approver)
    create_task_notification(
        task,
        approver,
        TaskNotification.Type.APPROVAL_REQUIRED,
        f"approval:{task.pk}:{record.round}",
    )
    return record


def create_task_notification(task, recipient, notification_type, event_key, submission=None):
    if recipient is None:
        return None
    notification, created = TaskNotification.objects.get_or_create(event_key=event_key, defaults={
        "recipient_id": recipient.pk if isinstance(recipient, User) else recipient,
        "task": task,
        "submission": submission,
        "notification_type": notification_type,
    })
    if created:
        transaction.on_commit(
            lambda notification_id=notification.pk: _dispatch_task_notification_push(notification_id)
        )
    return notification


def _dispatch_task_notification_push(notification_id):
    from apps.push.services import dispatch_task_notification_push

    dispatch_task_notification_push(notification_id)


def resolve_task_notifications(task, notification_types=None, submission=None, *, recipient_ids=None):
    rows = TaskNotification.objects.filter(task=task, resolved_at__isnull=True)
    if notification_types is not None:
        rows = rows.filter(notification_type__in=notification_types)
    if submission is not None:
        rows = rows.filter(submission=submission)
    if recipient_ids is not None:
        rows = rows.filter(recipient_id__in=recipient_ids)
    return rows.update(resolved_at=timezone.now())


def send_assignment(task, approval_id=0, *, recipient_ids=None):
    recipients = responsible_ids(task) if recipient_ids is None else set(recipient_ids)
    # The creator already knows the task they created; do not create a self-assignment notice.
    recipients.discard(task.creator_id)
    prefix = f"assignment:{task.pk}:{approval_id}"
    # Older assignment events used a key without a recipient suffix.
    existing_recipient = task.notifications.filter(event_key=prefix).values_list("recipient_id", flat=True).first()
    recipients.discard(existing_recipient)
    for user_id in sorted(recipients):
        create_task_notification(
            task, user_id, TaskNotification.Type.ASSIGNMENT_RECEIVED, f"{prefix}:{user_id}",
        )


def set_task_tags(task, tags):
    if tags is None:
        return
    current = set(task.tag_links.values_list("tag_id", flat=True))
    wanted = {tag.pk for tag in tags}
    task.tag_links.exclude(tag_id__in=wanted).delete()
    for tag in tags:
        if tag.pk not in current:
            TaskTag.objects.create(task=task, tag=tag)


def validated_task_tags(task, tag_ids):
    current = set(task.tag_links.values_list("tag_id", flat=True)) if task else set()
    return validate_tag_ids(tag_ids, current)


def user_brief(user):
    return {"id": user.pk, "display_name": user.display_name or user.username}


def task_tags(task):
    return [{"id": link.tag_id, "name": link.tag.name, "color": link.tag.color}
            for link in task.tag_links.select_related("tag").order_by("added_at", "id")]


def task_summary(task):
    assignees = task_assignees(task)
    return {"id": task.pk, "title": task.title, "creator_id": task.creator_id,
            "assignee_id": task.assignee_id, "creator_name": task.creator.display_name or task.creator.username,
            "assignee_name": task.assignee.display_name or task.assignee.username,
            "assignee_ids": [user.pk for user in assignees],
            "assignee_names": "、".join(user.display_name or user.username for user in assignees),
            "approval_status": task.approval_status, "completion_status": task.completion_status,
            "lifecycle_status": task.lifecycle_status, "estimated_start_at": task.estimated_start_at,
            "due_at": task.due_at}


def task_detail(task):
    data = task_summary(task)
    assignees = task_assignees(task)
    data.update(creator=user_brief(task.creator), assignee=user_brief(task.assignee),
        assignees=[user_brief(user) for user in assignees],
        secondary_assignees=[user_brief(user) for user in task.secondary_assignees.order_by("pk")],
        description=task.description, required_materials=task.required_materials,
        association_note=task.association_note, creator_department_id=task.creator_department_id,
        assignee_department_id=task.assignee_department_id,
        completed_at=task.completed_at, cancelled_at=task.cancelled_at,
        cancellation_reason=task.cancellation_reason, created_at=task.created_at, updated_at=task.updated_at,
        tags=task_tags(task),
        attachments=[
            attachment_metadata(link.attachment)
            for link in TaskAttachmentLink.objects.filter(task=task).select_related("attachment")
        ],
        approval_history=[{"id": r.pk, "round": r.round, "approver": user_brief(r.approver),
                           "decision": r.decision, "comment": r.comment,
                           "submitted_at": r.created_at, "decided_at": r.decided_at}
                          for r in task.approval_records.select_related("approver")],
        updates=[{"id": row.pk, "author": user_brief(row.author), "content": row.content,
                  "created_at": row.created_at} for row in task.updates.select_related("author")],
        submissions=[task_submission_data(row) for row in task.submissions.select_related("submitted_by", "reviewed_by")])
    return data


def task_submission_data(row):
    return {
        "id": row.pk,
        "submitted_by": user_brief(row.submitted_by),
        "completion_note": row.completion_note,
        "materials_note": row.materials_note,
        "review_status": row.review_status,
        "reviewed_by": user_brief(row.reviewed_by) if row.reviewed_by else None,
        "review_comment": row.review_comment,
        "submitted_at": row.submitted_at,
        "reviewed_at": row.reviewed_at,
        "attachments": [
            attachment_metadata(link.attachment)
            for link in row.attachment_links.select_related("attachment").all()
        ],
    }


def json_value(value):
    if isinstance(value, datetime):
        return value.isoformat()
    return value
