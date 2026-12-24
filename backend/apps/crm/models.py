"""CRM 客户与线上商城订单数据模型。

CRM 客户独立于系统员工账号，来源可以是商城 Excel 或 App 手工录入。
商城用户名（Excel“用户名称”）只作为商城来源客户的唯一匹配键。
"""
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db import models
from django.utils import timezone

BUSINESS_ZONE = ZoneInfo("Asia/Shanghai")


def business_today():
    """Return today's date in the business timezone (Asia/Shanghai)."""
    return timezone.localdate(timezone=BUSINESS_ZONE)


class Customer(models.Model):
    """CRM 客户档案；商城导入和 App 手工建立的档案保持独立。"""

    class Source(models.TextChoices):
        MALL_IMPORT = "mall_import", "商城导入"
        APP_MANUAL = "app_manual", "App 手工"

    source = models.CharField(max_length=16, choices=Source.choices, default=Source.MALL_IMPORT)
    mall_username = models.CharField(max_length=150, unique=True, null=True, blank=True)
    manual_display_name = models.CharField(max_length=100, null=True, blank=True)
    contact_phone = models.CharField(max_length=50, null=True, blank=True)
    profile_note = models.TextField(null=True, blank=True)
    real_name = models.CharField(max_length=100, null=True, blank=True)
    member_expires_on = models.DateField(null=True, blank=True)
    member_saved_amount = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True,
    )
    member_activity_count = models.IntegerField(null=True, blank=True)
    member_unwon_count = models.IntegerField(null=True, blank=True)
    profile_imported_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "crm_customer"
        ordering = ["id"]
        indexes = [
            models.Index(fields=["source"], name="crm_cust_source_idx"),
            models.Index(fields=["real_name"], name="crm_cust_realname_idx"),
            models.Index(fields=["member_expires_on"], name="crm_cust_expiry_idx"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(mall_username__isnull=True) | ~models.Q(mall_username=""),
                name="crm_customer_username_set",
            ),
            models.CheckConstraint(
                condition=models.Q(member_saved_amount__isnull=True)
                | models.Q(member_saved_amount__gte=0),
                name="crm_customer_saved_nonneg",
            ),
            models.CheckConstraint(
                condition=models.Q(member_activity_count__isnull=True)
                | models.Q(member_activity_count__gte=0),
                name="crm_customer_activity_nonneg",
            ),
            models.CheckConstraint(
                condition=models.Q(member_unwon_count__isnull=True)
                | models.Q(member_unwon_count__gte=0),
                name="crm_customer_unwon_nonneg",
            ),
        ]

    def save(self, *args, **kwargs):
        if self.mall_username is not None:
            self.mall_username = self.mall_username.strip() or None
        if self.manual_display_name is not None:
            self.manual_display_name = self.manual_display_name.strip() or None
        if self.contact_phone is not None:
            self.contact_phone = self.contact_phone.strip() or None
        if self.real_name is not None:
            self.real_name = self.real_name.strip() or None
        super().save(*args, **kwargs)

    @property
    def display_name(self):
        """优先实名，其次商城用户名，最后使用 App 手工姓名／称呼。"""
        return self.real_name or self.mall_username or self.manual_display_name or "未命名客户"

    @property
    def is_verified(self):
        return bool(self.real_name and self.real_name.strip())

    @property
    def membership_status(self):
        """Membership state derived from the latest imported expiry date."""
        if self.member_expires_on is None:
            return "none"
        return "active" if self.member_expires_on >= business_today() else "expired"

    @property
    def has_active_membership(self):
        return self.membership_status == "active"

    def __str__(self):
        return self.display_name


class CustomerFollowUp(models.Model):
    """App 中记录的客户跟进；员工字段记录创建者，不随编辑改变。"""

    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name="follow_ups")
    title = models.CharField(max_length=200)
    followed_up_at = models.DateTimeField()
    content = models.TextField()
    association_note = models.TextField(null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="crm_customer_followups",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "crm_customer_followup"
        ordering = ["-followed_up_at", "-id"]
        indexes = [
            models.Index(fields=["customer", "-followed_up_at"], name="crm_follow_cust_time_idx"),
        ]

    def __str__(self):
        return self.title


class CrmAuthorization(models.Model):
    """Founder-managed CRM access for one employee."""

    class Scope(models.TextChoices):
        GLOBAL = "global", "全局"
        CUSTOMER = "customer", "单客户"

    employee = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="crm_authorizations",
    )
    scope = models.CharField(max_length=16, choices=Scope.choices)
    customer = models.ForeignKey(
        Customer, null=True, blank=True, on_delete=models.CASCADE,
        related_name="crm_authorizations",
    )
    starts_at = models.DateTimeField(null=True, blank=True)
    ends_at = models.DateTimeField(null=True, blank=True)
    granted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="granted_crm_authorizations",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "crm_authorization"
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(fields=["employee", "scope"], name="crm_auth_employee_scope_idx"),
            models.Index(fields=["employee", "customer"], name="crm_auth_employee_cust_idx"),
            models.Index(fields=["ends_at"], name="crm_auth_ends_idx"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(scope="global", customer__isnull=True, starts_at__isnull=True, ends_at__isnull=True)
                    | models.Q(
                        scope="customer", customer__isnull=False,
                        starts_at__isnull=False, ends_at__isnull=False,
                        ends_at__gt=models.F("starts_at"),
                    )
                ),
                name="crm_auth_scope_dates_valid",
            ),
            models.UniqueConstraint(
                fields=["employee"], condition=models.Q(scope="global"), name="crm_auth_global_unique",
            ),
        ]


class OnlineOrder(models.Model):
    """线上商城订单；保留商城原始订单状态和支付状态，订单编号全局唯一。"""

    class Source(models.TextChoices):
        MALL_IMPORT = "mall_import", "商城导入"
        APP_MANUAL = "app_manual", "App 手工"

    # Filter values are not the values stored in the detailed status fields.
    class OrderStatus(models.TextChoices):
        NORMAL = "normal", "正常"
        OTHER = "other", "其它状态"

    class PaymentStatus(models.TextChoices):
        PAID = "paid", "已支付"
        UNPAID = "unpaid", "未支付"

    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name="online_orders")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT,
        related_name="crm_online_orders_created",
    )
    source = models.CharField(max_length=16, choices=Source.choices, default=Source.MALL_IMPORT)
    order_number = models.CharField(max_length=128, unique=True)
    transaction_number = models.CharField(max_length=128, null=True, blank=True)
    goods_info = models.TextField()
    order_amount = models.DecimalField(max_digits=12, decimal_places=2)
    paid_amount = models.DecimalField(max_digits=12, decimal_places=2)
    order_status = models.CharField(max_length=100)
    payment_status = models.CharField(max_length=100)
    ordered_at = models.DateTimeField()
    recipient_name = models.CharField(max_length=100, null=True, blank=True)
    recipient_phone = models.CharField(max_length=50, null=True, blank=True)
    shipping_address = models.TextField(null=True, blank=True)
    courier_company = models.CharField(max_length=100, null=True, blank=True)
    tracking_number = models.CharField(max_length=128, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "crm_online_order"
        ordering = ["-ordered_at", "-id"]
        indexes = [
            models.Index(fields=["source", "customer", "-ordered_at"], name="crm_order_src_cust_time_idx"),
            models.Index(fields=["customer", "-ordered_at"], name="crm_order_cust_time_idx"),
            models.Index(fields=["ordered_at"], name="crm_order_ordered_idx"),
            models.Index(fields=["order_status"], name="crm_order_status_idx"),
            models.Index(fields=["payment_status"], name="crm_order_pay_idx"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=~models.Q(order_number=""),
                name="crm_order_number_not_blank",
            ),
            models.CheckConstraint(
                condition=models.Q(order_amount__gte=0) & models.Q(paid_amount__gte=0),
                name="crm_order_amounts_nonneg",
            ),
        ]

    def save(self, *args, **kwargs):
        self.order_number = (self.order_number or "").strip()
        super().save(*args, **kwargs)

    def __str__(self):
        return self.order_number
    class Source(models.TextChoices):
        MALL_IMPORT = "mall_import", "商城导入"
        APP_MANUAL = "app_manual", "App 手工"
