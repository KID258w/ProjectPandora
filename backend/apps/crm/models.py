"""CRM 客户与线上商城订单数据模型。

CRM 客户是甲方商城用户，独立于系统员工账号（``accounts.User``）。
商城用户名（Excel“用户名称”）按当前的唯一、稳定商城账号 ID 处理。
"""
from zoneinfo import ZoneInfo

from django.db import models
from django.utils import timezone

BUSINESS_ZONE = ZoneInfo("Asia/Shanghai")


def business_today():
    """Return today's date in the business timezone (Asia/Shanghai)."""
    return timezone.localdate(timezone=BUSINESS_ZONE)


class Customer(models.Model):
    """商城客户档案，以最近一次导入的商城资料为准。"""

    mall_username = models.CharField(max_length=150, unique=True)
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
            models.Index(fields=["real_name"], name="crm_cust_realname_idx"),
            models.Index(fields=["member_expires_on"], name="crm_cust_expiry_idx"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=~models.Q(mall_username=""),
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
        self.mall_username = (self.mall_username or "").strip()
        if self.real_name is not None:
            self.real_name = self.real_name.strip() or None
        super().save(*args, **kwargs)

    @property
    def display_name(self):
        """有实名时显示实名，否则显示商城用户名。"""
        return self.real_name or self.mall_username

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


class OnlineOrder(models.Model):
    """线上商城订单；订单编号全局唯一，导入与 App 手工录入共用此表。"""

    class OrderStatus(models.TextChoices):
        NORMAL = "normal", "正常"
        ABNORMAL = "abnormal", "异常"

    class PaymentStatus(models.TextChoices):
        PAID = "paid", "已支付"
        UNPAID = "unpaid", "未支付"

    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name="online_orders")
    order_number = models.CharField(max_length=128, unique=True)
    transaction_number = models.CharField(max_length=128, null=True, blank=True)
    goods_info = models.TextField()
    order_amount = models.DecimalField(max_digits=12, decimal_places=2)
    paid_amount = models.DecimalField(max_digits=12, decimal_places=2)
    order_status = models.CharField(max_length=16, choices=OrderStatus.choices)
    payment_status = models.CharField(max_length=16, choices=PaymentStatus.choices)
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
