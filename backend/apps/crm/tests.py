from datetime import date, datetime, timedelta
from decimal import Decimal
from io import BytesIO
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.utils import timezone
from openpyxl import Workbook
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import AccessToken

from apps.accounts.models import AdminAuditLog, AppOperationAuditLog, Department, Team, User

from .models import CrmAuthorization, Customer, OnlineOrder, business_today

SHANGHAI = ZoneInfo("Asia/Shanghai")

HEADERS = [
    "序号", "用户名称", "会员备注", "会员到期日", "会员权益已省金额",
    "活动参与次数", "未中奖次数", "订单编号", "收货人", "手机号", "收货地址",
    "交易单号", "快递公司", "快递单号", "商品信息", "订单金额", "实付金额",
    "订单状态", "支付状态", "下单时间",
]


def default_row(**overrides):
    row = {
        "序号": 1,
        "用户名称": "mall_user",
        "会员备注": "张三",
        "会员到期日": "2027-12-31",
        "会员权益已省金额": "100.00",
        "活动参与次数": 2,
        "未中奖次数": 1,
        "订单编号": "ORD-001",
        "收货人": "张三",
        "手机号": "13800138000",
        "收货地址": "上海市浦东新区示例路 1 号",
        "交易单号": "TXN-001",
        "快递公司": "顺丰速运",
        "快递单号": "SF001",
        "商品信息": "演出门票",
        "订单金额": "200.00",
        "实付金额": "180.00",
        "订单状态": "正常",
        "支付状态": "已支付",
        "下单时间": "2026-12-01 10:00:00",
    }
    row.update(overrides)
    return row


def workbook_bytes(rows, headers=HEADERS):
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(list(headers))
    for row in rows:
        if isinstance(row, dict):
            sheet.append([row.get(header) for header in headers])
        else:
            sheet.append(list(row))
    stream = BytesIO()
    workbook.save(stream)
    return stream.getvalue()


def upload(content, name="mall.xlsx"):
    return SimpleUploadedFile(
        name, content,
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class CRMTestBase(APITestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser(username="admin", password="Pandora-test-938!")
        self.founder = self.business_user("founder", User.Role.FOUNDER)
        self.department = Department.objects.create(name="业务部")
        self.team = Team.objects.create(name="客户组", department=self.department)
        self.manager = self.business_user(
            "manager", User.Role.DEPARTMENT_MANAGER, self.department, manager=self.founder,
        )
        self.leader = self.business_user(
            "leader", User.Role.TEAM_LEADER, self.department, self.team, self.manager,
        )
        self.employee = self.business_user(
            "employee", User.Role.EMPLOYEE, self.department, self.team, self.leader,
        )
        self.auth(self.admin)

    def business_user(self, username, role, department=None, team=None, manager=None):
        return User.objects.create_user(
            username=username, password="Pandora-test-938!", display_name=username,
            account_type=User.AccountType.BUSINESS, business_role=role,
            department=department, team=team, manager=manager,
        )

    def auth(self, user):
        if user is None:
            self.client.credentials()
            return
        token = AccessToken.for_user(user)
        token["account_type"] = user.account_type
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")

    def create_customer(self, mall_username="mall_user", **fields):
        defaults = {
            "real_name": "张三",
            "member_expires_on": business_today() + timedelta(days=30),
            "member_saved_amount": Decimal("100.00"),
            "member_activity_count": 2,
            "member_unwon_count": 1,
        }
        defaults.update(fields)
        return Customer.objects.create(mall_username=mall_username, **defaults)

    def create_order(self, customer, order_number="ORD-001", **fields):
        defaults = {
            "transaction_number": "TXN-001",
            "goods_info": "演出门票",
            "order_amount": Decimal("200.00"),
            "paid_amount": Decimal("180.00"),
            "order_status": OnlineOrder.OrderStatus.NORMAL,
            "payment_status": OnlineOrder.PaymentStatus.PAID,
            "ordered_at": datetime(2026, 12, 1, 10, 0, tzinfo=SHANGHAI),
            "recipient_name": "张三",
            "recipient_phone": "13800138000",
            "shipping_address": "上海市浦东新区示例路 1 号",
            "courier_company": "顺丰速运",
            "tracking_number": "SF001",
        }
        defaults.update(fields)
        return OnlineOrder.objects.create(
            customer=customer, order_number=order_number, **defaults,
        )


class CustomerApiTests(CRMTestBase):
    customers_url = "/api/v1/admin/crm/customers/"

    def test_customer_list_filters_ordering_and_search(self):
        today = business_today()
        active = self.create_customer(
            "active_user", real_name="李四", member_expires_on=today,
        )
        expired = self.create_customer(
            "expired_user", real_name="张三", member_expires_on=today - timedelta(days=1),
        )
        unverified = self.create_customer(
            "plain_user", real_name=None, member_expires_on=None,
            member_saved_amount=None, member_activity_count=None, member_unwon_count=None,
        )
        self.create_order(unverified, order_number="ORD-PHONE", recipient_phone="13900001111")

        response = self.client.get(self.customers_url)
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response["Cache-Control"], "no-store")
        rows = response.data["data"]["results"]
        self.assertEqual(len(rows), 3)
        # 已实名优先，未实名最后；显示名优先实名否则商城用户名。
        self.assertEqual({row["real_name"] for row in rows[:2]}, {"李四", "张三"})
        self.assertEqual(rows[-1]["id"], unverified.pk)
        self.assertEqual(rows[-1]["display_name"], "plain_user")
        self.assertEqual({row["display_name"] for row in rows[:2]}, {"李四", "张三"})
        statuses = {row["id"]: row["membership_status"] for row in rows}
        self.assertEqual(statuses[active.pk], "active")
        self.assertEqual(statuses[expired.pk], "expired")
        self.assertEqual(statuses[unverified.pk], "none")

        by_real_name = self.client.get(self.customers_url, {"keyword": "张"}).data["data"]["results"]
        self.assertEqual([row["id"] for row in by_real_name], [expired.pk])
        by_username = self.client.get(self.customers_url, {"keyword": "active_"}).data["data"]["results"]
        self.assertEqual([row["id"] for row in by_username], [active.pk])
        by_phone = self.client.get(self.customers_url, {"keyword": "13900001111"}).data["data"]["results"]
        self.assertEqual([row["id"] for row in by_phone], [unverified.pk])

        members = self.client.get(self.customers_url, {"membership": "member"}).data["data"]["results"]
        self.assertEqual({row["id"] for row in members}, {active.pk, expired.pk})
        non_members = self.client.get(self.customers_url, {"membership": "non_member"}).data["data"]["results"]
        self.assertEqual([row["id"] for row in non_members], [unverified.pk])
        verified = self.client.get(self.customers_url, {"real_name": "verified"}).data["data"]["results"]
        self.assertEqual({row["id"] for row in verified}, {active.pk, expired.pk})
        unverified_only = self.client.get(self.customers_url, {"real_name": "unverified"}).data["data"]["results"]
        self.assertEqual([row["id"] for row in unverified_only], [unverified.pk])
        combined = self.client.get(
            self.customers_url, {"keyword": "张", "membership": "member", "real_name": "verified"},
        ).data["data"]["results"]
        self.assertEqual([row["id"] for row in combined], [expired.pk])

        self.assertEqual(self.client.get(self.customers_url, {"membership": "bad"}).status_code, 400)
        self.assertEqual(self.client.get(self.customers_url, {"real_name": "bad"}).status_code, 400)

    def test_customer_detail_update_delete_and_audit(self):
        customer = self.create_customer()
        order = self.create_order(customer)
        detail_url = f"{self.customers_url}{customer.pk}/"

        response = self.client.get(detail_url)
        self.assertEqual(response.status_code, 200, response.data)
        data = response.data["data"]
        self.assertEqual((data["mall_username"], data["display_name"]), ("mall_user", "张三"))
        self.assertEqual(data["member_saved_amount"], "100.00")

        patched = self.client.patch(detail_url, {
            "real_name": "  王五  ",
            "member_expires_on": "2027-06-30",
            "member_saved_amount": "0.00",
            "member_activity_count": 0,
            "member_unwon_count": 0,
        }, format="json")
        self.assertEqual(patched.status_code, 200, patched.data)
        self.assertEqual(patched.data["data"]["real_name"], "王五")
        self.assertEqual(patched.data["data"]["member_expires_on"], "2027-06-30")
        self.assertTrue(AdminAuditLog.objects.filter(
            module=AdminAuditLog.Module.CRM, action="update", object_type="crm_customer",
            object_id=str(customer.pk),
        ).exists())

        self.assertEqual(self.client.patch(detail_url, {"mall_username": "other"}, format="json").status_code, 400)
        self.assertEqual(self.client.patch(detail_url, {"member_saved_amount": "-1"}, format="json").status_code, 400)
        cleared = self.client.patch(detail_url, {"real_name": ""}, format="json")
        self.assertEqual(cleared.status_code, 200, cleared.data)
        self.assertIsNone(cleared.data["data"]["real_name"])
        self.assertEqual(cleared.data["data"]["display_name"], "mall_user")

        deleted = self.client.delete(detail_url)
        self.assertEqual(deleted.status_code, 200, deleted.data)
        self.assertEqual(deleted.data["data"], {"deleted": True, "id": customer.pk})
        self.assertFalse(Customer.objects.filter(pk=customer.pk).exists())
        self.assertFalse(OnlineOrder.objects.filter(pk=order.pk).exists())
        self.assertTrue(AdminAuditLog.objects.filter(
            module=AdminAuditLog.Module.CRM, action="delete", object_type="crm_customer",
            object_id=str(customer.pk),
        ).exists())
        self.assertEqual(self.client.get(detail_url).status_code, 404)
        self.assertEqual(self.client.delete(detail_url).status_code, 404)

    def test_customer_permissions(self):
        self.auth(None)
        self.assertEqual(self.client.get(self.customers_url).status_code, 401)
        self.auth(self.employee)
        self.assertEqual(self.client.get(self.customers_url).status_code, 403)
        customer = self.create_customer()
        self.assertEqual(self.client.patch(
            f"{self.customers_url}{customer.pk}/", {"real_name": "x"}, format="json",
        ).status_code, 403)
        self.assertEqual(self.client.delete(f"{self.customers_url}{customer.pk}/").status_code, 403)


class OrderApiTests(CRMTestBase):
    def setUp(self):
        super().setUp()
        self.customer = self.create_customer()
        self.other_customer = self.create_customer("other_mall", real_name="李四")
        self.order1 = self.create_order(
            self.customer, "ORD-001", goods_info="周杰伦演唱会门票", transaction_number="TXN-A",
            order_amount=Decimal("100.00"), paid_amount=Decimal("100.00"),
            order_status="已完成", payment_status="支付成功",
            ordered_at=datetime(2026, 12, 1, 10, 0, tzinfo=SHANGHAI),
        )
        self.order2 = self.create_order(
            self.customer, "ORD-002", goods_info="私宴套餐", transaction_number="TXN-B",
            order_amount=Decimal("250.50"), paid_amount=Decimal("0.00"),
            order_status="已退款", payment_status="已退款",
            ordered_at=datetime(2026, 12, 15, 12, 0, tzinfo=SHANGHAI),
        )
        self.order3 = self.create_order(
            self.customer, "ORD-003", goods_info="沙龙活动", transaction_number=None,
            order_amount=Decimal("500.00"), paid_amount=Decimal("500.00"),
            order_status="待发货", payment_status="待支付",
            ordered_at=datetime(2026, 12, 31, 23, 59, 59, tzinfo=SHANGHAI),
        )
        self.other_order = self.create_order(
            self.other_customer, "ORD-004", goods_info="其他客户商品",
            ordered_at=datetime(2026, 12, 10, 10, 0, tzinfo=SHANGHAI),
        )

    def orders_url(self, customer=None):
        return f"/api/v1/admin/crm/customers/{(customer or self.customer).pk}/orders/"

    def ids(self, response):
        self.assertEqual(response.status_code, 200, response.data)
        return [row["id"] for row in response.data["data"]["results"]]

    def test_order_list_search_filters_and_boundaries(self):
        self.assertEqual(self.ids(self.client.get(self.orders_url())), [
            self.order3.pk, self.order2.pk, self.order1.pk,
        ])
        self.assertEqual(self.ids(self.client.get(self.orders_url(), {"keyword": "ORD-002"})), [self.order2.pk])
        self.assertEqual(self.ids(self.client.get(self.orders_url(), {"keyword": "私宴"})), [self.order2.pk])
        self.assertEqual(self.ids(self.client.get(self.orders_url(), {"keyword": "TXN-A"})), [self.order1.pk])
        self.assertEqual(self.ids(self.client.get(self.orders_url(), {"order_status": "normal"})), [
            self.order3.pk, self.order1.pk,
        ])
        self.assertEqual(self.ids(self.client.get(self.orders_url(), {"order_status": "other"})), [self.order2.pk])
        self.assertEqual(self.ids(self.client.get(self.orders_url(), {"payment_status": "unpaid"})), [
            self.order3.pk, self.order2.pk,
        ])
        self.assertEqual(self.ids(self.client.get(
            self.orders_url(), {"amount_min": "100", "amount_max": "250.50"},
        )), [self.order2.pk, self.order1.pk])
        self.assertEqual(self.ids(self.client.get(self.orders_url(), {"amount_min": "250.50"})), [
            self.order3.pk, self.order2.pk,
        ])
        self.assertEqual(self.ids(self.client.get(self.orders_url(), {"amount_max": "100.00"})), [self.order1.pk])
        self.assertEqual(self.ids(self.client.get(
            self.orders_url(), {"ordered_from": "2026-12-01", "ordered_to": "2026-12-15"},
        )), [self.order2.pk, self.order1.pk])
        self.assertEqual(self.ids(self.client.get(
            self.orders_url(), {"ordered_from": "2026-12-15T12:00:00+08:00"},
        )), [self.order3.pk, self.order2.pk])
        self.assertEqual(self.ids(self.client.get(
            self.orders_url(), {"ordered_to": "2026-12-01T10:00:00+08:00"},
        )), [self.order1.pk])
        combined = self.client.get(self.orders_url(), {
            "keyword": "私宴", "order_status": "other", "payment_status": "unpaid",
            "amount_min": "250.50", "amount_max": "250.50",
            "ordered_from": "2026-12-15", "ordered_to": "2026-12-15",
        })
        self.assertEqual(self.ids(combined), [self.order2.pk])
        for params, field in (
            ({"order_status": "bad"}, "order_status"),
            ({"payment_status": "bad"}, "payment_status"),
            ({"amount_min": "-1"}, "amount_min"),
            ({"amount_min": "abc"}, "amount_min"),
            ({"amount_min": "20", "amount_max": "10"}, "amount_max"),
            ({"ordered_from": "not-a-date"}, "ordered_from"),
            ({"ordered_from": "2026-12-20", "ordered_to": "2026-12-01"}, "ordered_to"),
        ):
            with self.subTest(params=params):
                response = self.client.get(self.orders_url(), params)
                self.assertEqual(response.status_code, 400, response.data)
                self.assertIn(field, response.data["data"])

    def test_order_detail_update_delete_and_audit(self):
        url = f"/api/v1/admin/crm/orders/{self.order1.pk}/"
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response["Cache-Control"], "no-store")
        self.assertEqual(response.data["data"]["order_number"], "ORD-001")

        patched = self.client.patch(url, {
            "goods_info": "更新后的商品",
            "order_amount": "120.50",
            "paid_amount": "0.00",
            "order_status": "已关闭",
            "payment_status": "unpaid",
            "ordered_at": "2026-12-02T09:30:00+08:00",
            "transaction_number": "",
            "recipient_name": None,
            "recipient_phone": "",
            "shipping_address": "  ",
            "courier_company": "中通",
            "tracking_number": "ZT123",
        }, format="json")
        self.assertEqual(patched.status_code, 200, patched.data)
        data = patched.data["data"]
        self.assertEqual(data["goods_info"], "更新后的商品")
        self.assertEqual(data["order_amount"], "120.50")
        self.assertEqual(data["order_status"], "已关闭")
        self.assertIsNone(data["transaction_number"])
        self.assertIsNone(data["recipient_name"])
        self.assertIsNone(data["recipient_phone"])
        self.assertIsNone(data["shipping_address"])
        self.assertEqual(data["tracking_number"], "ZT123")
        audit = AdminAuditLog.objects.filter(
            module=AdminAuditLog.Module.CRM, action="update", object_type="crm_order",
            object_id=str(self.order1.pk),
        ).latest("id")
        self.assertNotIn("13800138000", str(audit.before_data) + str(audit.after_data))
        self.assertNotIn("上海市浦东新区", str(audit.before_data) + str(audit.after_data))

        duplicate = self.client.patch(url, {"order_number": "ORD-002"}, format="json")
        self.assertEqual(duplicate.status_code, 400)
        self.assertIn("order_number", duplicate.data["data"])
        self.assertEqual(self.client.patch(url, {"order_amount": "-1"}, format="json").status_code, 400)
        self.assertEqual(self.client.patch(url, {"customer_id": self.other_customer.pk}, format="json").status_code, 400)
        self.assertEqual(self.client.patch(url, {"order_number": "ORD-001"}, format="json").status_code, 200)

        deleted = self.client.delete(url)
        self.assertEqual(deleted.status_code, 200, deleted.data)
        self.assertEqual(deleted.data["data"], {"deleted": True, "id": self.order1.pk})
        self.assertFalse(OnlineOrder.objects.filter(pk=self.order1.pk).exists())
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.delete(url).status_code, 404)
        self.assertTrue(AdminAuditLog.objects.filter(
            module=AdminAuditLog.Module.CRM, action="delete", object_type="crm_order",
        ).exists())

    def test_order_permissions_and_missing_customer(self):
        self.assertEqual(self.client.get(
            "/api/v1/admin/crm/customers/999999/orders/",
        ).status_code, 404)
        self.assertEqual(self.client.get("/api/v1/admin/crm/orders/999999/").status_code, 404)
        self.auth(self.employee)
        self.assertEqual(self.client.get(self.orders_url()).status_code, 403)
        self.assertEqual(self.client.get(f"/api/v1/admin/crm/orders/{self.order1.pk}/").status_code, 403)


class ImportApiTests(CRMTestBase):
    import_url = "/api/v1/admin/crm/orders/import/"

    def post_workbook(self, content, name="mall.xlsx"):
        return self.client.post(self.import_url, {"file": upload(content, name)}, format="multipart")

    def test_import_creates_matches_updates_and_last_duplicate_wins(self):
        existing = self.create_customer(
            "existing_user", real_name="李四", member_expires_on=date(2026, 1, 1),
            member_saved_amount=Decimal("1.00"), member_activity_count=0, member_unwon_count=0,
        )
        kept_order = self.create_order(existing, "ORD-OLD", goods_info="历史订单")
        content = workbook_bytes([
            default_row(
                **{
                    "用户名称": "new_user", "会员备注": "张三", "会员到期日": "2027-12-31",
                    "会员权益已省金额": "88.50", "活动参与次数": 3, "未中奖次数": 1,
                    "订单编号": "ORD-1", "交易单号": "TXN-1", "商品信息": "商品A",
                    "订单金额": "100.00", "实付金额": "90.00", "订单状态": "正常",
                    "支付状态": "已支付", "下单时间": "2026-12-01 10:00:00",
                },
            ),
            default_row(
                **{
                    "用户名称": "existing_user", "会员备注": "李四新", "会员到期日": "2027-06-30",
                    "会员权益已省金额": "200.00", "活动参与次数": 5, "未中奖次数": 2,
                    "订单编号": "ORD-2", "商品信息": "商品B", "订单金额": "200.00",
                    "实付金额": "200.00", "订单状态": "异常", "支付状态": "未支付",
                    "下单时间": "2026/12/02 11:30",
                },
            ),
            default_row(
                **{
                    "用户名称": "dup_user", "会员备注": "王五",
                    "订单编号": "ORD-DUP", "商品信息": "旧商品", "订单金额": "10.00",
                    "实付金额": "10.00", "订单状态": "正常", "支付状态": "已支付",
                },
            ),
            default_row(
                **{
                    "用户名称": "dup_user", "会员备注": "王五",
                    "订单编号": "ORD-DUP", "商品信息": "新商品", "订单金额": "20.00",
                    "实付金额": "20.00", "订单状态": "完成", "支付状态": "支付成功",
                    "下单时间": "2026-12-03 09:00:00",
                },
            ),
        ])
        response = self.post_workbook(content)
        self.assertEqual(response.status_code, 200, response.data)
        result = response.data["data"]
        self.assertEqual(result["total_rows"], 4)
        self.assertEqual(result["created_customers"], 2)
        self.assertEqual(result["updated_customers"], 1)
        self.assertEqual(result["created_orders"], 3)
        self.assertEqual(result["updated_orders"], 0)
        self.assertEqual(result["skipped_rows"], 1)
        self.assertEqual(result["row_errors"], [])

        new_customer = Customer.objects.get(mall_username="new_user")
        self.assertEqual(new_customer.real_name, "张三")
        self.assertEqual(new_customer.member_expires_on, date(2027, 12, 31))
        self.assertEqual(new_customer.member_saved_amount, Decimal("88.50"))
        self.assertEqual((new_customer.member_activity_count, new_customer.member_unwon_count), (3, 1))
        self.assertIsNotNone(new_customer.profile_imported_at)
        existing.refresh_from_db()
        self.assertEqual(existing.real_name, "李四新")
        self.assertEqual(existing.member_expires_on, date(2027, 6, 30))
        self.assertEqual(existing.member_saved_amount, Decimal("200.00"))
        self.assertTrue(OnlineOrder.objects.filter(pk=kept_order.pk).exists())

        order1 = OnlineOrder.objects.get(order_number="ORD-1")
        self.assertEqual(order1.customer_id, new_customer.pk)
        self.assertEqual((order1.order_amount, order1.paid_amount), (Decimal("100.00"), Decimal("90.00")))
        self.assertEqual((order1.order_status, order1.payment_status), ("正常", "已支付"))
        self.assertEqual(order1.recipient_phone, "13800138000")
        self.assertEqual(order1.ordered_at.astimezone(SHANGHAI), datetime(2026, 12, 1, 10, 0, tzinfo=SHANGHAI))
        order2 = OnlineOrder.objects.get(order_number="ORD-2")
        self.assertEqual((order2.order_status, order2.payment_status), ("异常", "未支付"))
        self.assertEqual(order2.customer_id, existing.pk)
        duplicate = OnlineOrder.objects.get(order_number="ORD-DUP")
        self.assertEqual(duplicate.goods_info, "新商品")
        self.assertEqual(duplicate.order_amount, Decimal("20.00"))
        self.assertEqual(duplicate.order_status, "完成")
        self.assertEqual(duplicate.customer.mall_username, "dup_user")
        self.assertEqual(OnlineOrder.objects.count(), 4)

        audit = AdminAuditLog.objects.filter(
            module=AdminAuditLog.Module.CRM, action="import", object_type="crm_order_import",
        ).latest("id")
        audit_text = str(audit.before_data) + str(audit.after_data)
        self.assertNotIn("13800138000", audit_text)
        self.assertNotIn("上海市浦东新区", audit_text)
        self.assertNotIn("商品A", audit_text)

    def test_reimport_updates_order_and_profile_without_deleting_history(self):
        existing = self.create_customer("repeat_user")
        historical = self.create_order(existing, "ORD-HISTORY", goods_info="历史商品")
        first = self.post_workbook(workbook_bytes([
            default_row(**{
                "用户名称": "repeat_user", "会员备注": "旧实名", "会员到期日": "2027-01-01",
                "订单编号": "ORD-REPEAT", "商品信息": "旧商品", "订单金额": "10.00",
                "实付金额": "10.00", "订单状态": "正常", "支付状态": "已支付",
            }),
        ]))
        self.assertEqual(first.status_code, 200, first.data)
        self.assertEqual(first.data["data"]["updated_customers"], 1)
        self.assertEqual(first.data["data"]["created_orders"], 1)

        second = self.post_workbook(workbook_bytes([
            default_row(**{
                "用户名称": "repeat_user", "会员备注": "新实名", "会员到期日": "2028-01-01",
                "订单编号": "ORD-REPEAT", "商品信息": "新商品", "订单金额": "99.00",
                "实付金额": "88.00", "订单状态": "异常", "支付状态": "未支付",
                "下单时间": "2026-12-05 08:00:00",
            }),
        ]))
        self.assertEqual(second.status_code, 200, second.data)
        result = second.data["data"]
        self.assertEqual((result["created_customers"], result["updated_customers"]), (0, 1))
        self.assertEqual((result["created_orders"], result["updated_orders"], result["skipped_rows"]), (0, 1, 0))
        order = OnlineOrder.objects.get(order_number="ORD-REPEAT")
        self.assertEqual((order.goods_info, order.order_amount, order.paid_amount), ("新商品", Decimal("99.00"), Decimal("88.00")))
        self.assertEqual((order.order_status, order.payment_status), ("异常", "未支付"))
        self.assertEqual(order.customer_id, existing.pk)
        self.assertTrue(OnlineOrder.objects.filter(pk=historical.pk).exists())
        existing.refresh_from_db()
        self.assertEqual(existing.real_name, "新实名")
        self.assertEqual(existing.member_expires_on, date(2028, 1, 1))

    def test_duplicate_in_file_against_existing_order_uses_last_valid_row(self):
        existing = self.create_customer("dup_existing")
        self.create_order(existing, "ORD-EXIST", goods_info="原商品")
        response = self.post_workbook(workbook_bytes([
            default_row(**{"用户名称": "dup_existing", "订单编号": "ORD-EXIST", "商品信息": "覆盖1"}),
            default_row(**{"用户名称": "dup_existing", "订单编号": "ORD-EXIST", "商品信息": "覆盖2"}),
        ]))
        self.assertEqual(response.status_code, 200, response.data)
        result = response.data["data"]
        self.assertEqual((result["created_orders"], result["updated_orders"], result["skipped_rows"]), (0, 1, 1))
        self.assertEqual(OnlineOrder.objects.get(order_number="ORD-EXIST").goods_info, "覆盖2")

    def test_invalid_rows_report_excel_row_and_field_without_blocking_valid_rows(self):
        response = self.post_workbook(workbook_bytes([
            default_row(**{"用户名称": "valid_user", "订单编号": "ORD-VALID", "商品信息": "有效商品"}),
            default_row(**{"用户名称": None, "订单编号": "ORD-NO-USER"}),
            default_row(**{"用户名称": "bad_user", "订单编号": None}),
            default_row(**{"用户名称": "bad_user", "订单编号": "ORD-NEG", "订单金额": "-5"}),
            default_row(**{"用户名称": "bad_user", "订单编号": "ORD-STATUS", "订单状态": "状" * 101}),
            default_row(**{"用户名称": "bad_user", "订单编号": "ORD-PAY", "支付状态": "付" * 101}),
            default_row(**{"用户名称": "bad_user", "订单编号": "ORD-DATE", "下单时间": "不是日期"}),
            default_row(**{"用户名称": "bad_user", "订单编号": "ORD-GOODS", "商品信息": "   "}),
            default_row(**{"用户名称": "bad_user", "订单编号": "ORD-EXP", "会员到期日": "bad-date"}),
            default_row(**{"用户名称": "bad_user", "订单编号": "ORD-COUNT", "活动参与次数": "1.5"}),
            default_row(**{"用户名称": "race_user", "订单编号": "ORD-RACE", "商品信息": "先出现有效行"}),
            default_row(**{"用户名称": "race_user", "订单编号": "ORD-RACE", "商品信息": "后出现无效行", "订单金额": "-2"}),
            [],
        ]))
        self.assertEqual(response.status_code, 200, response.data)
        result = response.data["data"]
        self.assertEqual(result["total_rows"], 12)
        self.assertEqual(result["row_errors"], [
            {"row": 3, "order_number": "ORD-NO-USER", "field": "mall_username", "message": "用户名称不能为空。"},
            {"row": 4, "order_number": None, "field": "order_number", "message": "订单编号不能为空。"},
            {"row": 5, "order_number": "ORD-NEG", "field": "order_amount", "message": "订单金额不能为负数。"},
            {"row": 6, "order_number": "ORD-STATUS", "field": "order_status", "message": "订单状态不能超过 100 个字符。"},
            {"row": 7, "order_number": "ORD-PAY", "field": "payment_status", "message": "支付状态不能超过 100 个字符。"},
            {"row": 8, "order_number": "ORD-DATE", "field": "ordered_at", "message": "下单时间格式不正确。"},
            {"row": 9, "order_number": "ORD-GOODS", "field": "goods_info", "message": "商品信息不能为空。"},
            {"row": 10, "order_number": "ORD-EXP", "field": "member_expires_on", "message": "会员到期日格式不正确。"},
            {"row": 11, "order_number": "ORD-COUNT", "field": "member_activity_count", "message": "活动参与次数必须为非负整数。"},
            {"row": 13, "order_number": "ORD-RACE", "field": "order_amount", "message": "订单金额不能为负数。"},
        ])
        self.assertEqual(result["created_customers"], 2)
        self.assertEqual(result["created_orders"], 2)
        self.assertEqual(result["skipped_rows"], 0)
        self.assertTrue(OnlineOrder.objects.filter(order_number="ORD-VALID").exists())
        # 后出现的重复订单行无效时，之前的有效行仍然生效（最后一条有效行胜出）。
        self.assertEqual(OnlineOrder.objects.get(order_number="ORD-RACE").goods_info, "先出现有效行")
        self.assertFalse(OnlineOrder.objects.filter(order_number="ORD-NEG").exists())

    def test_source_status_text_is_preserved_and_optional_columns(self):
        headers = ["用户名称", "订单编号", "商品信息", "订单金额", "实付金额", "订单状态", "支付状态", "下单时间"]
        response = self.post_workbook(workbook_bytes([
            ["user_a", "ORD-A", "商品A", "0", "0", "已完成", "支付成功", "2026-12-01 08:00"],
            ["user_b", "ORD-B", "商品B", "10", "10", "已退款", "已退款", "2026-12-01 09:00"],
        ], headers=headers))
        self.assertEqual(response.status_code, 200, response.data)
        result = response.data["data"]
        self.assertEqual(result["row_errors"], [])
        self.assertEqual(OnlineOrder.objects.get(order_number="ORD-A").order_status, "已完成")
        self.assertEqual(OnlineOrder.objects.get(order_number="ORD-A").payment_status, "支付成功")
        self.assertEqual(OnlineOrder.objects.get(order_number="ORD-B").order_status, "已退款")
        self.assertEqual(OnlineOrder.objects.get(order_number="ORD-B").payment_status, "已退款")
        self.assertIsNone(Customer.objects.get(mall_username="user_a").real_name)
        self.assertIsNone(OnlineOrder.objects.get(order_number="ORD-A").recipient_phone)

    def test_life_sample_import_matches_six_customers_and_twenty_orders(self):
        fixture = (
            Path(__file__).resolve().parent / "test_data" / "mall_export_6_customers_20_orders.xlsx"
        )
        response = self.post_workbook(fixture.read_bytes(), name=fixture.name)
        self.assertEqual(response.status_code, 200, response.data)
        result = response.data["data"]
        self.assertEqual(result, {
            "total_rows": 20,
            "created_customers": 6,
            "updated_customers": 0,
            "created_orders": 20,
            "updated_orders": 0,
            "skipped_rows": 0,
            "row_errors": [],
        })
        self.assertEqual(Customer.objects.count(), 6)
        self.assertEqual(OnlineOrder.objects.count(), 20)

        profiles = {
            customer.mall_username: customer
            for customer in Customer.objects.select_related().all()
        }
        self.assertEqual(profiles["lin_jiayi88"].real_name, "林嘉怡")
        self.assertEqual(profiles["lin_jiayi88"].member_expires_on, date(2027, 12, 31))
        self.assertEqual(profiles["lin_jiayi88"].member_saved_amount, Decimal("286.50"))
        self.assertEqual((profiles["lin_jiayi88"].member_activity_count, profiles["lin_jiayi88"].member_unwon_count), (2, 0))
        self.assertEqual(profiles["lin_jiayi88"].online_orders.count(), 4)
        self.assertEqual(profiles["chen_hr86"].real_name, "陈浩然")
        self.assertEqual(profiles["chen_hr86"].member_expires_on, date(2026, 12, 18))
        self.assertEqual(profiles["chen_hr86"].member_saved_amount, Decimal("125.50"))
        self.assertEqual(profiles["zhou_yq78"].member_saved_amount, Decimal("690.75"))
        self.assertEqual(profiles["zhou_yq78"].online_orders.count(), 3)
        self.assertEqual(profiles["sun_my092"].real_name, None)
        self.assertEqual(profiles["sun_my092"].member_expires_on, None)
        self.assertEqual(profiles["sun_my092"].member_saved_amount, None)
        self.assertEqual(profiles["sun_my092"].online_orders.count(), 3)
        self.assertEqual(profiles["zheng_yx7"].real_name, None)
        self.assertEqual(profiles["zheng_yx7"].member_expires_on, date(2027, 4, 30))
        self.assertEqual(profiles["zheng_yx7"].member_saved_amount, Decimal("60.00"))
        self.assertEqual(profiles["xuzimo_2000"].real_name, "许子墨")
        self.assertEqual(profiles["xuzimo_2000"].member_expires_on, date(2028, 6, 30))
        self.assertEqual(profiles["xuzimo_2000"].member_saved_amount, Decimal("800.75"))
        self.assertEqual(profiles["xuzimo_2000"].online_orders.count(), 4)

        # Raw source statuses and zero amounts are preserved verbatim.
        self.assertEqual(OnlineOrder.objects.get(order_number="PD20261201-1001").order_status, "已完成")
        self.assertEqual(OnlineOrder.objects.get(order_number="PD20261201-1001").payment_status, "已支付")
        self.assertEqual(OnlineOrder.objects.get(order_number="PD20261203-1003").order_status, "售后中")
        self.assertEqual(OnlineOrder.objects.get(order_number="PD20261206-1006").payment_status, "待支付")
        self.assertEqual(OnlineOrder.objects.get(order_number="PD20261206-1006").paid_amount, Decimal("0.00"))
        self.assertEqual(OnlineOrder.objects.get(order_number="PD20261218-1019").order_status, "退款成功")
        self.assertEqual(OnlineOrder.objects.get(order_number="PD20261218-1019").payment_status, "已退款")

        # Filtering follows the source-status groups and counts on the real workbook.
        chen = profiles["chen_hr86"]
        normal = self.client.get(
            f"/api/v1/admin/crm/customers/{chen.pk}/orders/", {"order_status": "normal"},
        )
        self.assertEqual(normal.status_code, 200, normal.data)
        self.assertEqual(normal.data["data"]["count"], 2)
        other = self.client.get(
            f"/api/v1/admin/crm/customers/{chen.pk}/orders/", {"order_status": "other"},
        )
        self.assertEqual(other.data["data"]["count"], 1)
        unpaid = self.client.get(
            f"/api/v1/admin/crm/customers/{chen.pk}/orders/", {"payment_status": "unpaid"},
        )
        self.assertEqual(unpaid.data["data"]["count"], 2)
        members = self.client.get("/api/v1/admin/crm/customers/", {"membership": "member"})
        self.assertEqual(members.data["data"]["count"], 5)
        verified = self.client.get("/api/v1/admin/crm/customers/", {"real_name": "verified"})
        self.assertEqual(verified.data["data"]["count"], 4)

        # Re-importing the same workbook updates in place and keeps blank profile cells intact.
        again = self.post_workbook(fixture.read_bytes(), name=fixture.name)
        self.assertEqual(again.status_code, 200, again.data)
        self.assertEqual(again.data["data"], {
            "total_rows": 20,
            "created_customers": 0,
            "updated_customers": 6,
            "created_orders": 0,
            "updated_orders": 20,
            "skipped_rows": 0,
            "row_errors": [],
        })
        self.assertEqual(Customer.objects.count(), 6)
        self.assertEqual(OnlineOrder.objects.count(), 20)
        lin = Customer.objects.get(mall_username="lin_jiayi88")
        self.assertEqual(lin.real_name, "林嘉怡")
        self.assertEqual(lin.member_expires_on, date(2027, 12, 31))

    def test_workbook_structure_errors_reject_without_writes(self):
        cases = [
            (workbook_bytes([default_row()], headers=[h for h in HEADERS if h != "用户名称"]), "缺少必需列"),
            (workbook_bytes([default_row()], headers=["随便", "表头"]), "缺少必需列"),
            (b"not an excel file", "无法解析"),
            (b"", "空文件"),
        ]
        for content, keyword in cases:
            with self.subTest(keyword=keyword):
                response = self.post_workbook(content)
                self.assertEqual(response.status_code, 400, response.data)
                self.assertIn(keyword, str(response.data))
                self.assertFalse(Customer.objects.filter(mall_username="mall_user").exists())
                self.assertFalse(OnlineOrder.objects.exists())
        missing_file = self.client.post(self.import_url, {}, format="multipart")
        self.assertEqual(missing_file.status_code, 400)
        self.auth(self.employee)
        self.assertEqual(self.post_workbook(workbook_bytes([default_row()])).status_code, 403)


class AppCrmTests(CRMTestBase):
    customers_url = "/api/v1/app/crm/customers/"

    def setUp(self):
        super().setUp()
        self.customer = self.create_customer()
        self.order = self.create_order(self.customer)
        self.auth(self.founder)

    def app_order_payload(self, **overrides):
        payload = {
            "order_number": "APP-ORD-1",
            "transaction_number": "APP-TXN-1",
            "goods_info": "App 录入商品",
            "order_amount": "300.00",
            "paid_amount": "299.50",
            "order_status": "normal",
            "payment_status": "paid",
            "ordered_at": "2026-12-16T14:00:00+08:00",
            "recipient_name": "张三",
            "recipient_phone": "13800138000",
            "shipping_address": "上海市浦东新区示例路 1 号",
            "courier_company": "顺丰速运",
            "tracking_number": "SF-APP-1",
        }
        payload.update(overrides)
        return payload

    def test_app_reads_require_founder_or_crm_grant(self):
        self.auth(self.founder)
        list_response = self.client.get(self.customers_url)
        self.assertEqual(list_response.status_code, 200, list_response.data)
        self.assertEqual(list_response["Cache-Control"], "no-store")
        self.assertEqual(list_response.data["data"]["count"], 1)
        detail = self.client.get(f"{self.customers_url}{self.customer.pk}/")
        self.assertEqual(detail.status_code, 200, detail.data)
        self.assertEqual(detail.data["data"]["display_name"], "张三")

        self.auth(self.employee)
        self.assertEqual(self.client.get(self.customers_url).status_code, 403)
        self.assertEqual(self.client.get(f"{self.customers_url}{self.customer.pk}/orders/").status_code, 403)
        self.auth(self.admin)
        self.assertEqual(self.client.get(self.customers_url).status_code, 403)
        self.assertEqual(self.client.get(
            f"{self.customers_url}{self.customer.pk}/orders/",
        ).status_code, 403)
        self.auth(None)
        self.assertEqual(self.client.get(self.customers_url).status_code, 401)

    def test_founder_creates_single_order_and_duplicate_is_conflict(self):
        url = f"{self.customers_url}{self.customer.pk}/orders/"
        response = self.client.post(url, self.app_order_payload(), format="json")
        self.assertEqual(response.status_code, 201, response.data)
        data = response.data["data"]
        self.assertEqual(data["order_number"], "APP-ORD-1")
        self.assertEqual(data["customer_id"], self.customer.pk)
        self.assertEqual(data["order_amount"], "300.00")
        self.assertEqual(data["order_status"], "normal")
        self.assertEqual(data["payment_status"], "paid")
        order = OnlineOrder.objects.get(order_number="APP-ORD-1")
        self.assertEqual(order.customer_id, self.customer.pk)
        self.assertEqual(order.ordered_at.astimezone(SHANGHAI), datetime(2026, 12, 16, 14, 0, tzinfo=SHANGHAI))
        audit = AppOperationAuditLog.objects.filter(
            actor=self.founder, module=AppOperationAuditLog.Module.CRM, action="create",
        ).latest("id")
        self.assertEqual(audit.object_label_snapshot, "APP-ORD-1")
        self.assertNotIn("13800138000", str(audit.before_data) + str(audit.after_data))
        self.assertNotIn("上海市浦东新区", str(audit.before_data) + str(audit.after_data))

        duplicate = self.client.post(url, self.app_order_payload(goods_info="重复商品"), format="json")
        self.assertEqual(duplicate.status_code, 409, duplicate.data)
        self.assertEqual(OnlineOrder.objects.filter(order_number="APP-ORD-1").count(), 1)
        other_customer = self.create_customer("other_app_customer", real_name="李四")
        duplicate_other = self.client.post(
            f"{self.customers_url}{other_customer.pk}/orders/",
            self.app_order_payload(), format="json",
        )
        self.assertEqual(duplicate_other.status_code, 409, duplicate_other.data)
        self.assertEqual(OnlineOrder.objects.filter(order_number="APP-ORD-1").count(), 1)

    def test_non_founder_cannot_write_and_validation(self):
        url = f"{self.customers_url}{self.customer.pk}/orders/"
        self.auth(self.employee)
        forbidden = self.client.post(url, self.app_order_payload(), format="json")
        self.assertEqual(forbidden.status_code, 403, forbidden.data)
        self.assertFalse(OnlineOrder.objects.filter(order_number="APP-ORD-1").exists())

        self.auth(self.founder)
        for payload in (
            {"order_number": "BAD-1"},
            self.app_order_payload(order_number="BAD-2", goods_info=""),
            self.app_order_payload(order_number="BAD-3", order_amount="-1"),
            self.app_order_payload(order_number="BAD-4", order_status=""),
            self.app_order_payload(order_number="BAD-5", payment_status=""),
            self.app_order_payload(order_number="BAD-6", ordered_at="bad-date"),
            self.app_order_payload(order_number="BAD-7", customer_id=self.customer.pk),
        ):
            with self.subTest(payload=payload.get("order_number")):
                response = self.client.post(url, payload, format="json")
                self.assertEqual(response.status_code, 400, response.data)
        self.assertEqual(self.client.post(
            f"{self.customers_url}999999/orders/", self.app_order_payload(order_number="NOPE"), format="json",
        ).status_code, 404)
        self.assertFalse(OnlineOrder.objects.filter(order_number__startswith="BAD-").exists())

    def test_app_customer_list_supports_same_filters(self):
        other = self.create_customer(
            "plain_other", real_name=None, member_expires_on=None,
            member_saved_amount=None, member_activity_count=None, member_unwon_count=None,
        )
        self.auth(self.founder)
        response = self.client.get(self.customers_url, {"keyword": "plain", "real_name": "unverified"})
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual([row["id"] for row in response.data["data"]["results"]], [other.pk])
        self.assertEqual(self.client.get(self.customers_url, {"membership": "bad"}).status_code, 400)


class CrmAuthorizationApiTests(CRMTestBase):
    customers_url = "/api/v1/app/crm/customers/"
    access_url = "/api/v1/app/crm/access/"
    grants_url = "/api/v1/app/crm/authorizations/"
    staff_url = "/api/v1/app/crm/assignable-users/"

    def setUp(self):
        super().setUp()
        self.customer = self.create_customer("scope-a", real_name="客户甲")
        self.other_customer = self.create_customer("scope-b", real_name="客户乙")

    def authorize_employee(self, scope="customer", **values):
        self.auth(self.founder)
        payload = {"employee_id": self.employee.pk, "scope": scope, **values}
        response = self.client.post(self.grants_url, payload, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        return response.data["data"]

    def scoped_payload(self, customer=None, **overrides):
        now = timezone.now()
        payload = {
            "scope": "customer",
            "customer_id": (customer or self.customer).pk,
            "starts_at": (now - timedelta(minutes=2)).isoformat(),
            "ends_at": (now + timedelta(days=1)).isoformat(),
        }
        payload.update(overrides)
        return payload

    def app_order_payload(self, order_number, **overrides):
        payload = {
            "order_number": order_number,
            "goods_info": "线下活动服务",
            "order_amount": "300.00",
            "paid_amount": "300.00",
            "order_status": "已完成",
            "payment_status": "已支付",
            "ordered_at": timezone.now().isoformat(),
        }
        payload.update(overrides)
        return payload

    def test_founder_manages_global_grant_and_global_employee_can_manage_crm(self):
        self.auth(self.founder)
        founder_access = self.client.get(self.access_url)
        self.assertEqual(founder_access.status_code, 200, founder_access.data)
        self.assertTrue(founder_access.data["data"]["global_access"])

        created = self.client.post(
            self.grants_url,
            {"employee_id": self.employee.pk, "scope": "global"},
            format="json",
        )
        self.assertEqual(created.status_code, 201, created.data)
        grant_id = created.data["data"]["id"]
        self.assertEqual(created.data["data"]["status"], "active")

        self.auth(self.employee)
        access = self.client.get(self.access_url)
        self.assertEqual(access.status_code, 200, access.data)
        self.assertTrue(access.data["data"]["has_access"])
        self.assertTrue(access.data["data"]["global_access"])
        self.assertEqual(self.client.get(self.customers_url).data["data"]["count"], 2)

        created_customer = self.client.post(
            self.customers_url,
            {"manual_display_name": "新客户", "contact_phone": "13800000000"},
            format="json",
        )
        self.assertEqual(created_customer.status_code, 201, created_customer.data)
        order = self.client.post(
            f"{self.customers_url}{self.customer.pk}/orders/",
            self.app_order_payload("GLOBAL-ORDER"),
            format="json",
        )
        self.assertEqual(order.status_code, 201, order.data)
        self.assertEqual(order.data["data"]["created_by"]["id"], self.employee.pk)

        self.auth(self.founder)
        self.assertEqual(self.client.get(self.grants_url).data["data"]["count"], 1)
        self.auth(self.employee)
        self.assertEqual(self.client.get(self.grants_url).status_code, 403)
        self.auth(self.founder)
        revoked = self.client.delete(f"{self.grants_url}{grant_id}/")
        self.assertEqual(revoked.status_code, 204)
        self.auth(self.employee)
        self.assertFalse(self.client.get(self.access_url).data["data"]["has_access"])
        self.assertEqual(self.client.get(self.customers_url).status_code, 403)

    def test_global_crm_staff_picker_lists_company_without_widening_task_assignment(self):
        other_department = Department.objects.create(name="运营部")
        other_team = Team.objects.create(name="活动组", department=other_department)
        other_manager = self.business_user(
            "other_manager", User.Role.DEPARTMENT_MANAGER, other_department, manager=self.founder,
        )
        other_leader = self.business_user(
            "other_leader", User.Role.TEAM_LEADER, other_department, other_team, other_manager,
        )
        other_employee = self.business_user(
            "other_employee", User.Role.EMPLOYEE, other_department, other_team, other_leader,
        )
        self.authorize_employee(scope="global")

        self.auth(self.employee)
        response = self.client.get(self.staff_url)
        self.assertEqual(response.status_code, 200, response.data)
        selected_ids = {row["id"] for row in response.data["data"]["results"]}
        self.assertTrue({
            self.founder.pk,
            self.manager.pk,
            self.leader.pk,
            self.employee.pk,
            other_manager.pk,
            other_leader.pk,
            other_employee.pk,
        }.issubset(selected_ids))
        searched = self.client.get(self.staff_url, {"keyword": "other_employee"})
        self.assertEqual(
            [row["id"] for row in searched.data["data"]["results"]],
            [other_employee.pk],
        )

        # CRM authorization affects CRM pickers only. Task assignment remains role scoped.
        task_staff = self.client.get("/api/v1/app/organization/assignable-users/")
        self.assertEqual(task_staff.status_code, 200, task_staff.data)
        task_ids = {row["id"] for row in task_staff.data["data"]["results"]}
        self.assertNotIn(other_leader.pk, task_ids)
        self.assertNotIn(other_employee.pk, task_ids)

    def test_customer_scoped_crm_staff_picker_keeps_existing_assignment_scope(self):
        self.authorize_employee(**self.scoped_payload())
        self.auth(self.employee)
        response = self.client.get(self.staff_url)
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(
            {row["id"] for row in response.data["data"]["results"]},
            {self.employee.pk, self.founder.pk},
        )

    def test_customer_grant_scopes_reads_and_allows_only_own_record_writes(self):
        self.authorize_employee(**self.scoped_payload())
        self.auth(self.employee)

        access = self.client.get(self.access_url)
        self.assertEqual(access.status_code, 200, access.data)
        self.assertTrue(access.data["data"]["has_access"])
        self.assertFalse(access.data["data"]["global_access"])
        self.assertEqual(access.data["data"]["customer_ids"], [self.customer.pk])
        rows = self.client.get(self.customers_url).data["data"]["results"]
        self.assertEqual([row["id"] for row in rows], [self.customer.pk])
        self.assertEqual(self.client.get(f"{self.customers_url}{self.customer.pk}/").status_code, 200)
        self.assertEqual(self.client.get(f"{self.customers_url}{self.other_customer.pk}/").status_code, 404)

        self.assertEqual(self.client.post(
            self.customers_url,
            {"manual_display_name": "不允许新建"},
            format="json",
        ).status_code, 403)
        customer_url = f"{self.customers_url}{self.customer.pk}/"
        self.assertEqual(self.client.patch(customer_url, {"real_name": "改名"}, format="json").status_code, 403)
        self.assertEqual(self.client.delete(customer_url).status_code, 403)
        self.assertEqual(self.client.post(
            f"{self.customers_url}{self.other_customer.pk}/orders/",
            self.app_order_payload("OUT-OF-SCOPE"), format="json",
        ).status_code, 404)

        orders_url = f"{customer_url}orders/"
        created_order = self.client.post(orders_url, self.app_order_payload("OWN-ORDER"), format="json")
        self.assertEqual(created_order.status_code, 201, created_order.data)
        order_id = created_order.data["data"]["id"]
        self.assertEqual(created_order.data["data"]["created_by"]["id"], self.employee.pk)
        self.assertEqual(self.client.patch(
            f"/api/v1/app/crm/orders/{order_id}/", {"goods_info": "已更新"}, format="json",
        ).status_code, 200)
        other_order = self.create_order(self.customer, "NOT-OWNED")
        self.assertEqual(self.client.patch(
            f"/api/v1/app/crm/orders/{other_order.pk}/", {"goods_info": "越权更新"}, format="json",
        ).status_code, 403)
        self.assertEqual(self.client.delete(f"/api/v1/app/crm/orders/{other_order.pk}/").status_code, 403)

        followups_url = f"{customer_url}follow-ups/"
        followup_payload = {
            "title": "客户反馈",
            "followed_up_at": timezone.now().isoformat(),
            "content": "客户认可本次活动安排。",
            "association_note": "企业参访后回访",
        }
        created_followup = self.client.post(followups_url, followup_payload, format="json")
        self.assertEqual(created_followup.status_code, 201, created_followup.data)
        followup_id = created_followup.data["data"]["id"]
        self.assertEqual(created_followup.data["data"]["followed_by"]["id"], self.employee.pk)
        followup_url = f"{followups_url}{followup_id}/"
        self.assertEqual(self.client.patch(followup_url, {"content": "本人更新"}, format="json").status_code, 200)

        self.auth(self.founder)
        other_followup = self.client.post(followups_url, {
            **followup_payload, "title": "创始人记录",
        }, format="json")
        self.assertEqual(other_followup.status_code, 201, other_followup.data)
        other_followup_url = f"{followups_url}{other_followup.data['data']['id']}/"
        self.auth(self.employee)
        self.assertEqual(self.client.patch(other_followup_url, {"content": "越权更新"}, format="json").status_code, 403)
        self.assertEqual(self.client.delete(other_followup_url).status_code, 403)
        self.assertEqual(self.client.delete(followup_url).status_code, 204)

    def test_future_start_expiry_boundary_and_cleanup(self):
        start = timezone.now() + timedelta(hours=1)
        end = start + timedelta(hours=1)
        self.authorize_employee(**self.scoped_payload(starts_at=start.isoformat(), ends_at=end.isoformat()))
        self.auth(self.founder)
        listing = self.client.get(self.grants_url)
        self.assertEqual(listing.status_code, 200, listing.data)
        row = listing.data["data"]["results"][0]
        self.assertEqual(row["status"], "pending")

        self.auth(self.employee)
        self.assertFalse(self.client.get(self.access_url).data["data"]["has_access"])
        self.assertEqual(self.client.get(self.customers_url).status_code, 403)

        with patch("apps.crm.authorization.timezone.now", return_value=start):
            access_at_start = self.client.get(self.access_url)
            customer_list_at_start = self.client.get(self.customers_url)
        self.assertTrue(access_at_start.data["data"]["has_access"])
        self.assertEqual(customer_list_at_start.status_code, 200, customer_list_at_start.data)

        with patch("apps.crm.authorization.timezone.now", return_value=end):
            access_at_end = self.client.get(self.access_url)
        self.assertFalse(access_at_end.data["data"]["has_access"])
        self.assertFalse(CrmAuthorization.objects.filter(employee=self.employee).exists())

    def test_single_customer_overlap_and_global_duplicate_are_rejected(self):
        first_start = timezone.now() + timedelta(hours=1)
        first_end = first_start + timedelta(hours=3)
        self.authorize_employee(**self.scoped_payload(
            starts_at=first_start.isoformat(), ends_at=first_end.isoformat(),
        ))
        self.auth(self.founder)
        overlapping = self.client.post(
            self.grants_url,
            {"employee_id": self.employee.pk, **self.scoped_payload(
                starts_at=(first_end - timedelta(hours=1)).isoformat(),
                ends_at=(first_end + timedelta(hours=1)).isoformat(),
            )},
            format="json",
        )
        self.assertEqual(overlapping.status_code, 409, overlapping.data)
        self.assertEqual(self.client.post(
            self.grants_url, {"employee_id": self.employee.pk, "scope": "global"}, format="json",
        ).status_code, 201)
        duplicate_global = self.client.post(
            self.grants_url, {"employee_id": self.employee.pk, "scope": "global"}, format="json",
        )
        self.assertEqual(duplicate_global.status_code, 409, duplicate_global.data)

    def test_grant_validation_and_non_founder_cannot_manage_grants(self):
        self.auth(self.employee)
        self.assertEqual(self.client.get(self.grants_url).status_code, 403)
        self.assertEqual(self.client.post(
            self.grants_url, {"employee_id": self.employee.pk, "scope": "global"}, format="json",
        ).status_code, 403)
        self.auth(self.founder)
        invalid_bodies = (
            {"employee_id": self.employee.pk, "scope": "global", "customer_id": self.customer.pk},
            {"employee_id": self.employee.pk, "scope": "customer", "customer_id": self.customer.pk},
            {"employee_id": self.employee.pk, **self.scoped_payload(
                starts_at=timezone.now().isoformat(), ends_at=(timezone.now() - timedelta(minutes=1)).isoformat(),
            )},
        )
        for body in invalid_bodies:
            with self.subTest(body=body):
                self.assertEqual(self.client.post(self.grants_url, body, format="json").status_code, 400)

    def test_revoking_customer_grant_immediately_removes_access(self):
        grant = self.authorize_employee(**self.scoped_payload())
        self.auth(self.employee)
        self.assertTrue(self.client.get(self.access_url).data["data"]["has_access"])
        self.auth(self.founder)
        revoked = self.client.delete(f"{self.grants_url}{grant['id']}/")
        self.assertEqual(revoked.status_code, 204)
        self.assertTrue(AppOperationAuditLog.objects.filter(
            actor=self.founder, module=AppOperationAuditLog.Module.CRM,
            action="revoke", object_type="crm_authorization", object_id=str(grant["id"]),
        ).exists())
        self.auth(self.employee)
        self.assertFalse(self.client.get(self.access_url).data["data"]["has_access"])
        self.assertEqual(self.client.get(self.customers_url).status_code, 403)
