"""CRM 客户与线上订单的服务层：过滤、序列化数据、审计与写操作。"""
from datetime import date, datetime, time
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo

from django.db import IntegrityError, transaction
from django.db.models import Case, IntegerField, Q, Value, When
from django.db.models.functions import Coalesce, Lower, NullIf
from django.utils import timezone
from rest_framework.exceptions import APIException, NotFound, ValidationError

from apps.accounts.authentication import has_complete_supervisor_chain
from apps.accounts.app_audit import record_app_operation
from apps.accounts.audit import record_audit
from apps.accounts.models import AdminAuditLog, AppOperationAuditLog, User

from .authorization import cleanup_expired_authorizations
from .models import CrmAuthorization, Customer, CustomerFollowUp, OnlineOrder
from .statuses import NORMAL_ORDER_STATUS_VALUES, PAYMENT_STATUS_FILTER_GROUPS

BUSINESS_ZONE = ZoneInfo("Asia/Shanghai")


class Conflict(APIException):
    status_code = 409
    default_code = "conflict"
    default_detail = "资源冲突。"


# ---- 输出数据（与响应序列化器配合） ----

def customer_data(customer):
    return {
        "id": customer.pk,
        "source": customer.source,
        "mall_username": customer.mall_username,
        "manual_display_name": customer.manual_display_name,
        "contact_phone": customer.contact_phone,
        "profile_note": customer.profile_note,
        "real_name": customer.real_name or None,
        "display_name": customer.display_name,
        "member_expires_on": customer.member_expires_on,
        "member_saved_amount": customer.member_saved_amount,
        "member_activity_count": customer.member_activity_count,
        "member_unwon_count": customer.member_unwon_count,
        "membership_status": customer.membership_status,
        "profile_imported_at": customer.profile_imported_at,
        "created_at": customer.created_at,
        "updated_at": customer.updated_at,
    }


def order_data(order):
    return {
        "id": order.pk,
        "customer_id": order.customer_id,
        "created_by": (
            {"id": order.created_by_id, "display_name": order.created_by.display_name or order.created_by.username}
            if order.created_by_id else None
        ),
        "source": order.source,
        "order_number": order.order_number,
        "recipient_name": order.recipient_name,
        "recipient_phone": order.recipient_phone,
        "shipping_address": order.shipping_address,
        "transaction_number": order.transaction_number,
        "courier_company": order.courier_company,
        "tracking_number": order.tracking_number,
        "goods_info": order.goods_info,
        "order_amount": order.order_amount,
        "paid_amount": order.paid_amount,
        "order_status": order.order_status,
        "payment_status": order.payment_status,
        "ordered_at": order.ordered_at,
        "created_at": order.created_at,
        "updated_at": order.updated_at,
    }


def authorization_data(grant, *, now=None):
    now = now or timezone.now()
    return {
        "id": grant.pk,
        "employee_id": grant.employee_id,
        "employee_name": grant.employee.display_name or grant.employee.username,
        "scope": grant.scope,
        "customer_id": grant.customer_id,
        "customer_name": grant.customer.display_name if grant.customer_id else None,
        "starts_at": grant.starts_at,
        "ends_at": grant.ends_at,
        "status": "pending" if grant.starts_at and grant.starts_at > now else "active",
        "created_at": grant.created_at,
    }


def active_crm_access_data(user):
    from .authorization import active_customer_ids, has_global_access

    cleanup_expired_authorizations(user_id=user.pk)
    global_access = has_global_access(user)
    customer_ids = [] if global_access else sorted(active_customer_ids(user))
    return {
        "has_access": global_access or bool(customer_ids),
        "global_access": global_access,
        "customer_ids": customer_ids,
        "can_manage_authorizations": user.business_role == User.Role.FOUNDER,
    }


def list_crm_authorizations(*, now=None):
    now = now or timezone.now()
    cleanup_expired_authorizations(now=now)
    return CrmAuthorization.objects.filter(
        Q(scope=CrmAuthorization.Scope.GLOBAL) | Q(ends_at__gt=now),
    ).select_related("employee", "customer")


def create_crm_authorization(*, actor, values):
    employee = User.objects.filter(
        pk=values["employee_id"], is_active=True, account_type=User.AccountType.BUSINESS,
    ).exclude(business_role=User.Role.FOUNDER).first()
    if employee is None or not has_complete_supervisor_chain(employee):
        raise ValidationError({"employee_id": "请选择组织链完整的启用业务员工，不能授权给创始人。"})
    scope = values["scope"]
    customer = None
    if scope == CrmAuthorization.Scope.CUSTOMER:
        customer = Customer.objects.filter(pk=values["customer_id"]).first()
        if customer is None:
            raise ValidationError({"customer_id": "客户不存在。"})

    with transaction.atomic():
        employee = User.objects.select_for_update().get(pk=employee.pk)
        cleanup_expired_authorizations(user_id=employee.pk)
        if scope == CrmAuthorization.Scope.GLOBAL:
            if CrmAuthorization.objects.filter(
                employee=employee, scope=CrmAuthorization.Scope.GLOBAL,
            ).exists():
                raise Conflict({"employee_id": "该员工已经拥有全局客户权限。"})
            grant = CrmAuthorization.objects.create(
                employee=employee, scope=scope, granted_by=actor,
            )
        else:
            starts_at = values["starts_at"]
            ends_at = values["ends_at"]
            overlap = CrmAuthorization.objects.filter(
                employee=employee,
                scope=CrmAuthorization.Scope.CUSTOMER,
                customer=customer,
                starts_at__lt=ends_at,
                ends_at__gt=starts_at,
            ).exists()
            if overlap:
                raise Conflict({"customer_id": "该员工在重叠时间段内已有此客户权限。"})
            grant = CrmAuthorization.objects.create(
                employee=employee, scope=scope, customer=customer,
                starts_at=starts_at, ends_at=ends_at, granted_by=actor,
            )
        record_app_operation(
            actor=actor, module=AppOperationAuditLog.Module.CRM, action="grant",
            object_type="crm_authorization", object_id=grant.pk,
            object_label=f"客户权限 #{grant.pk}", before={},
            after={
                "employee_id": employee.pk,
                "scope": scope,
                "customer_id": customer.pk if customer else None,
                "starts_at": grant.starts_at,
                "ends_at": grant.ends_at,
            },
            changed_fields=["employee_id", "scope", "customer_id", "starts_at", "ends_at"],
        )
    return CrmAuthorization.objects.select_related("employee", "customer").get(pk=grant.pk)


def revoke_crm_authorization(*, actor, authorization_id):
    with transaction.atomic():
        grant = CrmAuthorization.objects.select_for_update().filter(pk=authorization_id).first()
        if grant is None:
            raise NotFound("客户授权不存在。")
        grant_id = grant.pk
        record_app_operation(
            actor=actor, module=AppOperationAuditLog.Module.CRM, action="revoke",
            object_type="crm_authorization", object_id=grant_id,
            object_label=f"客户权限 #{grant_id}",
            before={
                "employee_id": grant.employee_id,
                "scope": grant.scope,
                "customer_id": grant.customer_id,
                "starts_at": grant.starts_at,
                "ends_at": grant.ends_at,
            }, after={},
            changed_fields=["revoked"],
        )
        grant.delete()
    return grant_id


# ---- 审计快照：不保存手机号、收货地址、物流与完整导入行 ----

def customer_audit_snapshot(customer):
    return {
        "mall_username": customer.mall_username,
        "real_name": customer.real_name,
        "member_expires_on": (
            customer.member_expires_on.isoformat() if customer.member_expires_on else None
        ),
        "member_saved_amount": (
            str(customer.member_saved_amount) if customer.member_saved_amount is not None else None
        ),
        "member_activity_count": customer.member_activity_count,
        "member_unwon_count": customer.member_unwon_count,
        "profile_imported_at": (
            customer.profile_imported_at.isoformat() if customer.profile_imported_at else None
        ),
    }


def order_audit_snapshot(order):
    # 只记录定位与对账所需字段；收货人、手机号、地址、商品/物流详情不进入审计。
    return {
        "customer_id": order.customer_id,
        "order_number": order.order_number,
        "order_amount": str(order.order_amount),
        "paid_amount": str(order.paid_amount),
        "order_status": order.order_status,
        "payment_status": order.payment_status,
        "ordered_at": order.ordered_at.isoformat() if order.ordered_at else None,
    }


def app_order_operation_snapshot(order):
    """Keep App CRM operation history limited to non-sensitive order fields."""
    return {
        "customer_id": order.customer_id,
        "order_number": order.order_number,
        "goods_info": order.goods_info,
        "order_amount": str(order.order_amount),
        "paid_amount": str(order.paid_amount),
        "order_status": order.order_status,
        "payment_status": order.payment_status,
        "ordered_at": order.ordered_at.isoformat() if order.ordered_at else None,
    }


# ---- 查询参数解析与过滤 ----

def _parse_nonneg_decimal_param(raw, field):
    if raw is None or str(raw).strip() == "":
        return None
    try:
        value = Decimal(str(raw).strip())
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValidationError({field: "金额格式不正确。"}) from exc
    if not value.is_finite():
        raise ValidationError({field: "金额格式不正确。"})
    if value < 0:
        raise ValidationError({field: "金额不能为负数。"})
    return value


def _parse_order_time_bound(raw, field, *, end_of_day=False):
    """Parse an ISO date or datetime filter bound into an aware datetime."""
    if raw is None or str(raw).strip() == "":
        return None
    text = str(raw).strip()
    try:
        if len(text) == 10:
            parsed_date = date.fromisoformat(text)
            combined = datetime.combine(
                parsed_date, time.max if end_of_day else time.min,
            )
            return timezone.make_aware(combined, BUSINESS_ZONE)
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except (ValueError, TypeError) as exc:
        raise ValidationError({field: "下单时间格式应为 ISO 8601 日期或时间。"}) from exc
    if timezone.is_naive(parsed):
        parsed = timezone.make_aware(parsed, BUSINESS_ZONE)
    return parsed


def filtered_customers(params, queryset=None, *, order_source=None, include_manual_names=False):
    """Apply agreed search, filters and stable ordering by name availability."""
    queryset = Customer.objects.all() if queryset is None else queryset
    keyword = (params.get("keyword") or "").strip()
    if keyword:
        order_phone = Q(online_orders__recipient_phone__icontains=keyword)
        if order_source is not None:
            order_phone &= Q(online_orders__source=order_source)
        queryset = queryset.filter(
            Q(real_name__icontains=keyword)
            | Q(mall_username__icontains=keyword)
            | Q(manual_display_name__icontains=keyword)
            | Q(contact_phone__icontains=keyword)
            | order_phone
        ).distinct()

    membership = params.get("membership")
    if membership in (None, ""):
        membership = "all"
    if membership not in ("all", "member", "non_member"):
        raise ValidationError({"membership": "应为 all、member 或 non_member。"})
    if membership == "member":
        queryset = queryset.filter(member_expires_on__isnull=False)
    elif membership == "non_member":
        queryset = queryset.filter(member_expires_on__isnull=True)

    real_name = params.get("real_name")
    if real_name in (None, ""):
        real_name = "all"
    if real_name not in ("all", "verified", "unverified"):
        raise ValidationError({"real_name": "应为 all、verified 或 unverified。"})
    verified_q = Q(real_name__isnull=False) & ~Q(real_name="")
    if include_manual_names:
        verified_q |= (
            Q(source=Customer.Source.APP_MANUAL)
            & Q(manual_display_name__isnull=False)
            & ~Q(manual_display_name="")
        )
    if real_name == "verified":
        queryset = queryset.filter(verified_q)
    elif real_name == "unverified":
        queryset = queryset.filter(~verified_q)

    return queryset.annotate(
        _has_real_name=Case(
            When(verified_q, then=Value(1)),
            default=Value(0),
            output_field=IntegerField(),
        ),
        _display_sort=Lower(
            Coalesce(
                NullIf("real_name", Value("")),
                NullIf("mall_username", Value("")),
                "manual_display_name",
                Value(""),
            )
        ),
    ).order_by("-_has_real_name", "_display_sort", "id")


def filtered_orders(params, queryset=None):
    """Apply order search and filters; all boundaries are inclusive."""
    queryset = OnlineOrder.objects.all() if queryset is None else queryset

    keyword = (params.get("keyword") or "").strip()
    if keyword:
        queryset = queryset.filter(
            Q(order_number__icontains=keyword)
            | Q(goods_info__icontains=keyword)
            | Q(transaction_number__icontains=keyword)
        )

    order_status = (params.get("order_status") or "").strip()
    if order_status:
        if order_status not in ("normal", "other"):
            raise ValidationError({"order_status": "应为 normal 或 other。"})
        normal_statuses = {status.casefold() for status in NORMAL_ORDER_STATUS_VALUES}
        queryset = queryset.alias(_crm_order_status_lower=Lower("order_status"))
        if order_status == "normal":
            queryset = queryset.filter(_crm_order_status_lower__in=normal_statuses)
        else:
            queryset = queryset.exclude(_crm_order_status_lower__in=normal_statuses)

    payment_status = (params.get("payment_status") or "").strip()
    if payment_status:
        if payment_status not in ("paid", "unpaid"):
            raise ValidationError({"payment_status": "应为 paid 或 unpaid。"})
        payment_filter = Q()
        for raw_status, group in PAYMENT_STATUS_FILTER_GROUPS.items():
            if group == payment_status:
                payment_filter |= Q(payment_status__iexact=raw_status)
        queryset = queryset.filter(payment_filter)

    amount_min = _parse_nonneg_decimal_param(params.get("amount_min"), "amount_min")
    amount_max = _parse_nonneg_decimal_param(params.get("amount_max"), "amount_max")
    if amount_min is not None and amount_max is not None and amount_min > amount_max:
        raise ValidationError({"amount_max": "最大金额不能小于最小金额。"})
    if amount_min is not None:
        queryset = queryset.filter(order_amount__gte=amount_min)
    if amount_max is not None:
        queryset = queryset.filter(order_amount__lte=amount_max)

    ordered_from = _parse_order_time_bound(
        params.get("ordered_from"), "ordered_from", end_of_day=False,
    )
    ordered_to = _parse_order_time_bound(
        params.get("ordered_to"), "ordered_to", end_of_day=True,
    )
    if ordered_from is not None and ordered_to is not None and ordered_from > ordered_to:
        raise ValidationError({"ordered_to": "下单时间结束不能早于开始时间。"})
    if ordered_from is not None:
        queryset = queryset.filter(ordered_at__gte=ordered_from)
    if ordered_to is not None:
        queryset = queryset.filter(ordered_at__lte=ordered_to)

    return queryset.order_by("-ordered_at", "-id")


# ---- 资源读取与写操作 ----

def require_customer(customer_id, *, lock=False, source=None):
    queryset = Customer.objects.filter(pk=customer_id)
    if source is not None:
        queryset = queryset.filter(source=source)
    if lock:
        queryset = queryset.select_for_update()
    customer = queryset.first()
    if customer is None:
        raise NotFound("客户不存在。")
    return customer


def require_order(order_id, *, lock=False, source=None):
    queryset = OnlineOrder.objects.select_related("customer", "created_by").filter(pk=order_id)
    if source is not None:
        queryset = queryset.filter(source=source)
    if lock:
        queryset = queryset.select_for_update()
    order = queryset.first()
    if order is None:
        raise NotFound("线上订单不存在。")
    return order


def update_customer(customer, values, actor):
    if not values:
        return customer
    with transaction.atomic():
        locked = require_customer(customer.pk, lock=True)
        before = customer_audit_snapshot(locked)
        for field, value in values.items():
            setattr(locked, field, value)
        locked.save(update_fields=[*values.keys(), "updated_at"])
        record_audit(
            actor=actor, module=AdminAuditLog.Module.CRM, action="update",
            object_type="crm_customer", object_id=locked.pk,
            before=before, after=customer_audit_snapshot(locked),
        )
    return locked


def delete_customer(customer, actor):
    with transaction.atomic():
        locked = require_customer(customer.pk, lock=True)
        before = customer_audit_snapshot(locked)
        deleted_id = locked.pk
        # online_orders 使用 CASCADE；后续线下业务关联同样只移除当前客户关系。
        locked.delete()
        record_audit(
            actor=actor, module=AdminAuditLog.Module.CRM, action="delete",
            object_type="crm_customer", object_id=deleted_id, before=before,
        )
    return deleted_id


def _app_customer_snapshot(customer):
    """Audit identifiers and changed field names without copying customer PII."""
    return {"customer_id": customer.pk, "source": customer.source}


def create_app_customer(values, actor):
    with transaction.atomic():
        customer = Customer.objects.create(
            source=Customer.Source.APP_MANUAL,
            mall_username=None,
            **values,
        )
        record_app_operation(
            actor=actor, module=AppOperationAuditLog.Module.CRM, action="create",
            object_type="crm_customer", object_id=customer.pk,
            object_label=f"客户档案 #{customer.pk}",
            before={}, after=_app_customer_snapshot(customer),
            changed_fields=["source", "manual_display_name", "contact_phone", "profile_note"],
        )
    return customer


def update_app_customer(customer, values, actor):
    allowed = (
        {"manual_display_name", "contact_phone", "profile_note"}
        if customer.source == Customer.Source.APP_MANUAL
        else {
            "real_name", "member_expires_on", "member_saved_amount",
            "member_activity_count", "member_unwon_count",
        }
    )
    if set(values) - allowed:
        raise ValidationError("不允许修改该客户来源的这些字段。")
    if not values:
        return customer
    with transaction.atomic():
        locked = require_customer(customer.pk, lock=True)
        if locked.source != customer.source:
            raise ValidationError("客户来源已变化，请刷新后重试。")
        before = _app_customer_snapshot(locked)
        for field, value in values.items():
            setattr(locked, field, value)
        locked.save(update_fields=[*values.keys(), "updated_at"])
        record_app_operation(
            actor=actor, module=AppOperationAuditLog.Module.CRM, action="update",
            object_type="crm_customer", object_id=locked.pk,
            object_label=f"客户档案 #{locked.pk}", before=before,
            after=_app_customer_snapshot(locked), changed_fields=list(values),
        )
    return locked


def delete_app_customer(customer, actor):
    with transaction.atomic():
        locked = require_customer(customer.pk, lock=True)
        before = _app_customer_snapshot(locked)
        deleted_id = locked.pk
        locked.delete()
        record_app_operation(
            actor=actor, module=AppOperationAuditLog.Module.CRM, action="delete",
            object_type="crm_customer", object_id=deleted_id,
            object_label=f"客户档案 #{deleted_id}", before=before, after={},
        )
    return deleted_id


def followup_data(followup):
    return followup


def require_followup(customer_id, followup_id, *, lock=False):
    queryset = CustomerFollowUp.objects.select_related("created_by").filter(
        customer_id=customer_id, pk=followup_id,
    )
    if lock:
        queryset = queryset.select_for_update()
    followup = queryset.first()
    if followup is None:
        raise NotFound("客户跟进记录不存在。")
    return followup


def _app_followup_snapshot(followup):
    """Keep follow-up text out of the operation audit payload."""
    return {
        "customer_id": followup.customer_id,
        "follow_up_id": followup.pk,
        "followed_up_at": followup.followed_up_at.isoformat(),
        "created_by_id": followup.created_by_id,
    }


def create_app_followup(customer, values, actor):
    with transaction.atomic():
        followup = CustomerFollowUp.objects.create(
            customer=customer, created_by=actor, **values,
        )
        record_app_operation(
            actor=actor, module=AppOperationAuditLog.Module.CRM, action="create",
            object_type="crm_followup", object_id=followup.pk,
            object_label=f"客户 #{customer.pk} 跟进记录 #{followup.pk}",
            before={}, after=_app_followup_snapshot(followup),
            changed_fields=["title", "followed_up_at", "content", "association_note"],
        )
    return followup


def update_app_followup(followup, values, actor):
    if not values:
        return followup
    with transaction.atomic():
        locked = require_followup(followup.customer_id, followup.pk, lock=True)
        before = _app_followup_snapshot(locked)
        for field, value in values.items():
            setattr(locked, field, value)
        locked.save(update_fields=[*values.keys(), "updated_at"])
        record_app_operation(
            actor=actor, module=AppOperationAuditLog.Module.CRM, action="update",
            object_type="crm_followup", object_id=locked.pk,
            object_label=f"客户 #{locked.customer_id} 跟进记录 #{locked.pk}",
            before=before, after=_app_followup_snapshot(locked), changed_fields=list(values),
        )
    return locked


def delete_app_followup(followup, actor):
    with transaction.atomic():
        locked = require_followup(followup.customer_id, followup.pk, lock=True)
        before = _app_followup_snapshot(locked)
        deleted_id = locked.pk
        customer_id = locked.customer_id
        locked.delete()
        record_app_operation(
            actor=actor, module=AppOperationAuditLog.Module.CRM, action="delete",
            object_type="crm_followup", object_id=deleted_id,
            object_label=f"客户 #{customer_id} 跟进记录 #{deleted_id}",
            before=before, after={},
        )
    return deleted_id


def update_order(order, values, actor):
    if not values:
        return order
    try:
        with transaction.atomic():
            locked = require_order(order.pk, lock=True)
            before = order_audit_snapshot(locked)
            for field, value in values.items():
                setattr(locked, field, value)
            locked.save(update_fields=[*values.keys(), "updated_at"])
            record_audit(
                actor=actor, module=AdminAuditLog.Module.CRM, action="update",
                object_type="crm_order", object_id=locked.pk,
                before=before, after=order_audit_snapshot(locked),
            )
    except IntegrityError as exc:
        raise ValidationError({"order_number": "订单编号已存在。"}) from exc
    return locked


def delete_order(order, actor):
    with transaction.atomic():
        locked = require_order(order.pk, lock=True)
        before = order_audit_snapshot(locked)
        deleted_id = locked.pk
        locked.delete()
        record_audit(
            actor=actor, module=AdminAuditLog.Module.CRM, action="delete",
            object_type="crm_order", object_id=deleted_id, before=before,
        )
    return deleted_id


def create_app_order(customer, values, actor):
    """Create one manual order for the path customer; duplicate numbers are 409."""
    conflict_detail = {"order_number": "订单编号已存在，请处理已有订单。"}
    try:
        with transaction.atomic():
            if OnlineOrder.objects.filter(order_number=values["order_number"]).exists():
                raise Conflict(conflict_detail)
            order = OnlineOrder.objects.create(
                customer=customer, source=OnlineOrder.Source.APP_MANUAL, created_by=actor, **values,
            )
            record_app_operation(
                actor=actor, module=AppOperationAuditLog.Module.CRM, action="create",
                object_type="crm_order", object_id=order.pk, object_label=order.order_number,
                before={}, after=app_order_operation_snapshot(order),
            )
    except IntegrityError as exc:
        raise Conflict(conflict_detail) from exc
    return order


def update_app_order(order, values, actor):
    if not values:
        return order
    conflict_detail = {"order_number": "订单编号已存在，请检查后重试。"}
    try:
        with transaction.atomic():
            locked = require_order(order.pk, lock=True)
            before = app_order_operation_snapshot(locked)
            for field, value in values.items():
                setattr(locked, field, value)
            locked.save(update_fields=[*values.keys(), "updated_at"])
            record_app_operation(
                actor=actor, module=AppOperationAuditLog.Module.CRM, action="update",
                object_type="crm_order", object_id=locked.pk, object_label=locked.order_number,
                before=before, after=app_order_operation_snapshot(locked),
            )
    except IntegrityError as exc:
        raise Conflict(conflict_detail) from exc
    return locked


def delete_app_order(order, actor):
    with transaction.atomic():
        locked = require_order(order.pk, lock=True)
        before = app_order_operation_snapshot(locked)
        deleted_id = locked.pk
        label = locked.order_number
        locked.delete()
        record_app_operation(
            actor=actor, module=AppOperationAuditLog.Module.CRM, action="delete",
            object_type="crm_order", object_id=deleted_id, object_label=label,
            before=before, after={},
        )
    return deleted_id
