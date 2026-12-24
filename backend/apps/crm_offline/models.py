from django.conf import settings
from django.db import models


class OfflineBusiness(models.Model):
    class EntrySource(models.TextChoices):
        BUSINESS_LIST = "business_list", "业务列表"
        CUSTOMER_PROFILE = "customer_profile", "客户档案"

    class Type(models.TextChoices):
        PERFORMANCE_TICKET = "performance_ticket", "演出/购票"
        PRIVATE_BANQUET = "private_banquet", "私宴"
        ENTERPRISE_VISIT = "enterprise_visit", "企业参访"
        SALON = "salon", "沙龙"
        OTHER = "other", "其他"

    business_type = models.CharField(max_length=20, choices=Type.choices, db_index=True)
    entry_source = models.CharField(
        max_length=20, choices=EntrySource.choices, default=EntrySource.BUSINESS_LIST
    )
    name = models.CharField(max_length=200)
    occurred_at = models.DateTimeField(db_index=True)
    primary_responsible = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="crm_responsible_businesses"
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT,
        related_name="crm_offline_businesses_created",
    )
    description = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "crm_offline_business"
        ordering = ["-occurred_at", "-id"]


class OfflineBusinessCustomer(models.Model):
    business = models.ForeignKey(OfflineBusiness, on_delete=models.CASCADE, related_name="customer_details")
    customer = models.ForeignKey("crm.Customer", on_delete=models.CASCADE, related_name="offline_business_links")
    quantity = models.PositiveIntegerField()
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    note = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "crm_offline_business_customer"
        constraints = [
            models.UniqueConstraint(fields=["business", "customer"], name="crm_business_customer_uniq"),
            models.CheckConstraint(condition=models.Q(quantity__gt=0), name="crm_business_quantity_positive"),
            models.CheckConstraint(condition=models.Q(amount__gte=0), name="crm_business_amount_nonnegative"),
        ]


class OfflineBusinessParticipant(models.Model):
    business = models.ForeignKey(OfflineBusiness, on_delete=models.CASCADE, related_name="participants")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="crm_business_participations"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "crm_offline_business_participant"
        constraints = [
            models.UniqueConstraint(fields=["business", "user"], name="crm_business_participant_uniq"),
        ]
