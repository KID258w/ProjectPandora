from django.apps import apps
from django.db import transaction
from django.db.models import Count, Exists, OuterRef, Prefetch, Q, Value
from django.db.models.functions import Coalesce, Lower, NullIf
from django.shortcuts import get_object_or_404
from rest_framework.exceptions import ValidationError

from apps.accounts.app_audit import record_app_operation
from apps.accounts.models import AppOperationAuditLog, User
from apps.crm.authorization import (
    customer_scope_ids,
    require_business_customer_scope,
    require_customer_access,
    require_record_write,
)

from .models import OfflineBusiness, OfflineBusinessCustomer, OfflineBusinessParticipant


def customer_model():
    return apps.get_model("crm", "Customer")


def customer_candidates(keyword):
    customers = customer_model().objects.all()
    if keyword:
        customers = customers.filter(
            Q(real_name__icontains=keyword)
            | Q(mall_username__icontains=keyword)
            | Q(manual_display_name__icontains=keyword)
            | Q(contact_phone__icontains=keyword)
            | Q(online_orders__recipient_phone__icontains=keyword)
        ).distinct()
    return customers.annotate(
        display_sort=Lower(
            Coalesce(
                NullIf("real_name", Value("")),
                NullIf("mall_username", Value("")),
                "manual_display_name",
                Value(""),
            )
        )
    ).order_by("display_sort", "pk")


def offline_businesses(customer_id=None, *, user=None):
    details = OfflineBusinessCustomer.objects.select_related("customer").order_by("customer_id")
    businesses = OfflineBusiness.objects.select_related("primary_responsible", "created_by")
    scope_ids = customer_scope_ids(user) if user is not None else None
    if scope_ids is not None:
        details = details.filter(customer_id__in=scope_ids)
        businesses = businesses.annotate(
            customer_count=Count(
                "customer_details", filter=Q(customer_details__customer_id__in=scope_ids), distinct=True,
            ),
        )
        businesses = businesses.filter(customer_details__customer_id__in=scope_ids)
    else:
        businesses = businesses.annotate(
            customer_count=Count("customer_details", distinct=True),
        )
    businesses = businesses.order_by("-occurred_at", "-pk")
    if customer_id is not None:
        details = details.filter(customer_id=customer_id)
        businesses = businesses.filter(Exists(details.filter(business_id=OuterRef("pk"))))
    return businesses.prefetch_related(
        Prefetch("customer_details", queryset=details),
        Prefetch("participants", queryset=OfflineBusinessParticipant.objects.select_related("user").order_by("user_id")),
    )


def delete_orphaned_businesses(business_ids, *, using="default"):
    links = OfflineBusinessCustomer.objects.using(using).filter(business_id=OuterRef("pk"))
    OfflineBusiness.objects.using(using).filter(pk__in=business_ids).filter(~Exists(links)).delete()


def _locked_customers(details):
    customer_ids = [detail["customer_id"] for detail in details]
    customers = customer_model().objects.filter(pk__in=customer_ids).order_by("pk").select_for_update()
    return {customer.pk: customer for customer in customers}


def _validate_new_customers(customer_ids, customers):
    errors = {}
    for customer_id in sorted(customer_ids):
        customer = customers.get(customer_id)
        if customer is None:
            errors[customer_id] = "客户不存在。"
    if errors:
        raise ValidationError({"customer_details": errors})


def _validate_staff_changes(business, fields, participant_ids, previous_participants):
    responsible_id = fields.get("primary_responsible_id")
    new_responsible = responsible_id is not None and responsible_id != business.primary_responsible_id
    new_participants = set(participant_ids or []) - previous_participants
    staff_ids = new_participants | ({responsible_id} if new_responsible else set())
    if not staff_ids:
        return
    staff = User.objects.filter(pk__in=staff_ids, is_active=True, account_type=User.AccountType.BUSINESS)
    eligible_ids = set(staff.order_by("pk").select_for_update().values_list("pk", flat=True))
    errors = {}
    if new_responsible and responsible_id not in eligible_ids:
        errors["primary_responsible_id"] = "请选择启用的业务员工。"
    if new_participants - eligible_ids:
        errors["participant_ids"] = "参与员工必须为启用的业务员工。"
    if errors:
        raise ValidationError(errors)


def _save_details(business, details, existing, *, remove_missing=True):
    for detail in details:
        customer_id = detail["customer_id"]
        values = {field: value for field, value in detail.items() if field != "customer_id"}
        if customer_id in existing:
            link = existing.pop(customer_id)
            for field, value in values.items():
                setattr(link, field, value)
            link.save(update_fields=[*values, "updated_at"])
        else:
            OfflineBusinessCustomer.objects.create(business=business, **detail)
    if remove_missing:
        business.customer_details.filter(pk__in=[link.pk for link in existing.values()]).delete()


def _audit(actor, action, business_id, fields=()):
    record_app_operation(
        actor=actor,
        module=AppOperationAuditLog.Module.CRM,
        action=action,
        object_type="offline_business",
        object_id=business_id,
        changed_fields=fields,
    )


@transaction.atomic
def save_offline_business(*, actor, values, business_id=None, profile_customer_id=None):
    values = dict(values)
    changed_fields = list(values)
    details = values.pop("customer_details", None)
    participant_ids = values.pop("participant_ids", None)
    if profile_customer_id is not None:
        require_customer_access(actor, profile_customer_id)
        get_object_or_404(customer_model(), pk=profile_customer_id)
        if [item["customer_id"] for item in details] != [profile_customer_id]:
            raise ValidationError({"customer_details": "客户档案入口只能关联当前客户。"})
    elif business_id is None and customer_scope_ids(actor) is not None:
        raise ValidationError({"customer_details": "单客户权限需要从已授权客户档案录入业务。"})

    # Lock submitted customers before the business, in the same order as customer deletion.
    customers = _locked_customers(details) if details is not None else {}
    business = (
        OfflineBusiness() if business_id is None
        else get_object_or_404(OfflineBusiness.objects.select_for_update(), pk=business_id)
    )
    if business_id is not None:
        require_record_write(actor, business)
    existing = {}
    if details is not None and business.pk:
        existing = {link.customer_id: link for link in business.customer_details.all()}
    if details is not None:
        submitted_customer_ids = {item["customer_id"] for item in details}
        require_business_customer_scope(actor, submitted_customer_ids)
        scope_ids = customer_scope_ids(actor)
        if (
            scope_ids is not None
            and business_id is not None
            and not submitted_customer_ids.issubset(existing.keys())
        ):
            raise ValidationError({"customer_details": "单客户权限不能添加或移除业务关联客户。"})
    elif business.pk and customer_scope_ids(actor) is not None:
        if not set(existing_customer_ids(business)).intersection(customer_scope_ids(actor)):
            raise ValidationError({"business_id": "当前账号无权编辑此业务。"})
    if details is not None:
        if (
            business_id is not None
            and business.entry_source == OfflineBusiness.EntrySource.CUSTOMER_PROFILE
            and {detail["customer_id"] for detail in details} != set(existing)
        ):
            raise ValidationError({
                "customer_details": "从客户档案录入的业务只能保留原关联客户，不能添加或移除客户。"
            })
        _validate_new_customers({detail["customer_id"] for detail in details} - existing.keys(), customers)

    previous_participants = set()
    if participant_ids is not None and business.pk:
        previous_participants = set(business.participants.values_list("user_id", flat=True))
    _validate_staff_changes(business, values, participant_ids, previous_participants)

    for field, value in values.items():
        setattr(business, field, value)
    if business_id is None:
        business.entry_source = (
            OfflineBusiness.EntrySource.CUSTOMER_PROFILE
            if profile_customer_id is not None
            else OfflineBusiness.EntrySource.BUSINESS_LIST
        )
        business.created_by = actor
        business.save()
    else:
        business.save(update_fields=[*values, "updated_at"])
    if details is not None:
        _save_details(
            business, details, existing,
            remove_missing=customer_scope_ids(actor) is None,
        )
    if participant_ids is not None:
        selected = set(participant_ids)
        business.participants.filter(user_id__in=previous_participants - selected).delete()
        OfflineBusinessParticipant.objects.bulk_create([
            OfflineBusinessParticipant(business=business, user_id=user_id)
            for user_id in sorted(selected - previous_participants)
        ])
    _audit(actor, "create" if business_id is None else "update", business.pk, changed_fields)
    return offline_businesses(user=actor).get(pk=business.pk)


@transaction.atomic
def delete_offline_business(*, actor, business_id):
    business = get_object_or_404(OfflineBusiness.objects.select_for_update(), pk=business_id)
    require_record_write(actor, business)
    require_business_customer_scope(actor, existing_customer_ids(business))
    business.delete()
    _audit(actor, "delete", business_id)


@transaction.atomic
def change_customer_detail(*, actor, business_id, customer_id, values=None):
    business = get_object_or_404(OfflineBusiness.objects.select_for_update(), pk=business_id)
    require_record_write(actor, business)
    require_customer_access(actor, customer_id)
    link = get_object_or_404(business.customer_details, customer_id=customer_id)
    if values is None:
        if customer_scope_ids(actor) is not None:
            raise ValidationError({"customer_id": "单客户权限不能调整业务关联客户。"})
        if business.entry_source == OfflineBusiness.EntrySource.CUSTOMER_PROFILE:
            raise ValidationError({"customer_id": "从客户档案录入的业务不能移除关联客户。"})
        link.delete()
        delete_orphaned_businesses([business.pk])
        _audit(actor, "remove_customer", business_id, ["customer_details"])
        return None
    for field, value in values.items():
        setattr(link, field, value)
    link.save(update_fields=[*values, "updated_at"])
    _audit(actor, "update_customer", business_id, values)
    return link


def existing_customer_ids(business):
    return list(business.customer_details.values_list("customer_id", flat=True))
