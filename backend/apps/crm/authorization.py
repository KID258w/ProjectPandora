"""CRM authorization checks shared by App CRM endpoints."""

from django.db.models import Q
from django.utils import timezone
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.permissions import BasePermission

from apps.accounts.models import User

from .models import CrmAuthorization


class HasCrmAccess(BasePermission):
    message = "当前账号没有有效的客户信息权限。"

    def has_permission(self, request, view):
        return has_crm_access(request.user)


def cleanup_expired_authorizations(*, user_id=None, now=None):
    """Physically remove expired customer grants; access checks never rely on cleanup timing."""
    now = now or timezone.now()
    queryset = CrmAuthorization.objects.filter(scope=CrmAuthorization.Scope.CUSTOMER, ends_at__lte=now)
    if user_id is not None:
        queryset = queryset.filter(employee_id=user_id)
    return queryset.delete()[0]


def has_global_access(user):
    if user.business_role == User.Role.FOUNDER:
        return True
    return CrmAuthorization.objects.filter(
        employee_id=user.pk, scope=CrmAuthorization.Scope.GLOBAL,
    ).exists()


def active_customer_ids(user, *, now=None):
    now = now or timezone.now()
    cleanup_expired_authorizations(user_id=user.pk, now=now)
    return set(
        CrmAuthorization.objects.filter(
            employee_id=user.pk,
            scope=CrmAuthorization.Scope.CUSTOMER,
            starts_at__lte=now,
            ends_at__gt=now,
        ).values_list("customer_id", flat=True)
    )


def has_crm_access(user):
    if not user.is_authenticated or not user.is_active:
        return False
    cleanup_expired_authorizations(user_id=user.pk)
    if has_global_access(user):
        return True
    return bool(active_customer_ids(user))


def require_global_access(user):
    if not has_global_access(user):
        raise PermissionDenied("需要全局客户权限。")


def customer_scope_ids(user):
    """Return None for global access, otherwise the active customer IDs."""
    if has_global_access(user):
        return None
    return active_customer_ids(user)


def require_customer_access(user, customer_id):
    if has_global_access(user):
        return
    if int(customer_id) not in active_customer_ids(user):
        # Avoid revealing whether an out-of-scope customer exists.
        raise NotFound("客户不存在或当前账号无权查看。")


def require_record_write(user, record):
    """Global users can maintain all records; scoped users only their own records."""
    if has_global_access(user):
        return
    if getattr(record, "created_by_id", None) != user.pk:
        raise PermissionDenied("单客户权限只能修改或删除本人创建的记录。")


def filter_customer_queryset(user, queryset):
    scope_ids = customer_scope_ids(user)
    return queryset if scope_ids is None else queryset.filter(pk__in=scope_ids)


def filter_business_queryset(user, queryset):
    scope_ids = customer_scope_ids(user)
    if scope_ids is None:
        return queryset
    if not scope_ids:
        return queryset.none()
    return queryset.filter(customer_details__customer_id__in=scope_ids).distinct()


def require_business_customer_scope(user, customer_ids):
    """Enforce that every customer affected by a scoped business action is in scope."""
    scope_ids = customer_scope_ids(user)
    if scope_ids is None:
        return
    affected_ids = set(customer_ids)
    if not affected_ids or not affected_ids.issubset(scope_ids):
        raise PermissionDenied("当前客户权限不覆盖此业务涉及的全部客户。")

