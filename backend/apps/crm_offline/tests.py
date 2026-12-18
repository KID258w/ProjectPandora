from datetime import UTC, datetime, timedelta
from unittest import SkipTest
from unittest.mock import patch

from django.apps import apps
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken

from apps.accounts.models import AppOperationAuditLog, Department, User

if not apps.is_installed("apps.crm_offline"):
    raise SkipTest("Use config.crm_contract_test_settings to test offline CRM before the orders app is installed.")

from .models import OfflineBusiness, OfflineBusinessCustomer, OfflineBusinessParticipant
from .services import customer_model


class OfflineBusinessTests(TestCase):
    base = "/api/v1/app/crm/"

    @classmethod
    def setUpTestData(cls):
        cls.founder = User.objects.create_user(
            username="founder", display_name="创始人", account_type=User.AccountType.BUSINESS,
            business_role=User.Role.FOUNDER,
        )
        cls.department = Department.objects.create(name="业务部")
        cls.manager = User.objects.create_user(
            username="manager", display_name="经理", account_type=User.AccountType.BUSINESS,
            business_role=User.Role.DEPARTMENT_MANAGER, department=cls.department, manager=cls.founder,
        )
        cls.admin = User.objects.create_user(
            username="administrator", display_name="管理员", account_type=User.AccountType.ADMIN,
        )
        customers = customer_model().objects
        today = timezone.localdate()
        cls.first = customers.create(mall_username="first-mall", real_name="测试甲", member_expires_on=today)
        cls.second = customers.create(
            mall_username="second-mall", real_name="测试乙", member_expires_on=today + timedelta(days=1),
        )
        cls.expired = customers.create(
            mall_username="expired", real_name="测试丙", member_expires_on=today - timedelta(days=1),
        )
        cls.unnamed = customers.create(mall_username="unnamed", member_expires_on=today)
        cls.non_member = customers.create(mall_username="non-member", real_name="非会员")

    def setUp(self):
        self.api = self.authenticated(self.founder)

    @staticmethod
    def authenticated(user):
        token = AccessToken.for_user(user)
        token["account_type"] = user.account_type
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        return client

    def payload(self, *customers):
        return {
            "business_type": "enterprise_visit",
            "name": "企业参访",
            "occurred_at": (timezone.now() - timedelta(days=1)).isoformat(),
            "primary_responsible_id": self.manager.pk,
            "participant_ids": [self.founder.pk, self.manager.pk],
            "description": "业务说明",
            "customer_details": [
                {"customer_id": customer.pk, "quantity": index, "amount": "0.00", "note": "仅客户可见的明细"}
                for index, customer in enumerate(customers, start=1)
            ],
        }

    def list_url(self, customer=None):
        scope = "" if customer is None else f"customers/{customer.pk}/"
        return f"{self.base}{scope}offline-businesses/"

    def business_url(self, business_id):
        return f"{self.list_url()}{business_id}/"

    def link_url(self, business_id, customer):
        return f"{self.business_url(business_id)}customers/{customer.pk}/"

    def create(self, *customers):
        response = self.api.post(self.list_url(), self.payload(*customers), format="json")
        self.assertEqual(response.status_code, 201, response.data)
        return response.data["data"]

    def test_shared_creation_and_android_response_contract(self):
        data = self.create(self.first, self.second)
        self.assertEqual(data["customer_count"], 2)
        self.assertEqual(data["primary_responsible"], {"id": self.manager.pk, "display_name": "经理"})
        self.assertEqual(data["participant_ids"], [self.founder.pk, self.manager.pk])
        self.assertEqual([staff["display_name"] for staff in data["participants"]], ["创始人", "经理"])
        self.assertEqual(data["customer_details"][1]["customer"]["real_name"], self.second.real_name)
        self.assertEqual(data["customer_details"][1]["amount"], "0.00")
        self.assertEqual(OfflineBusiness.objects.count(), 1)
        self.assertEqual(OfflineBusinessCustomer.objects.count(), 2)
        self.assertEqual(OfflineBusinessParticipant.objects.count(), 2)
        for customer in (self.first, self.second):
            response = self.api.get(self.list_url(customer))
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response["Cache-Control"], "no-store")
            row = response.data["data"]["results"][0]
            self.assertEqual((row["id"], row["customer_count"]), (data["id"], 2))
            self.assertEqual([link["customer_id"] for link in row["customer_details"]], [customer.pk])

    def test_customer_profile_create_rejects_a_different_or_additional_customer(self):
        url = self.list_url(self.first)
        for clients in ((self.second,), (self.first, self.second)):
            self.assertEqual(self.api.post(url, self.payload(*clients), format="json").status_code, 400)
        self.assertFalse(OfflineBusiness.objects.exists())
        result = self.api.post(url, self.payload(self.first), format="json")
        self.assertEqual(result.status_code, 201)
        self.assertEqual(result.data["data"]["customer_details"][0]["customer_id"], self.first.pk)

    def test_eligibility_uses_shanghai_day_and_checks_every_customer_atomically(self):
        shanghai_midnight = datetime(2026, 12, 18, 16, tzinfo=UTC)
        end_date = shanghai_midnight.date() + timedelta(days=1)
        customer_model().objects.filter(pk=self.first.pk).update(member_expires_on=end_date)
        customer_model().objects.filter(pk=self.expired.pk).update(member_expires_on=end_date - timedelta(days=1))
        with patch("django.utils.timezone.now", return_value=shanghai_midnight):
            candidates = self.api.get(f"{self.base}eligible-customers/", {"keyword": "first", "page_size": 1})
            self.assertEqual(candidates.status_code, 200)
            self.assertEqual([row["id"] for row in candidates.data["data"]["results"]], [self.first.pk])
            self.assertEqual(candidates.data["data"]["results"][0]["membership_status"], "active")
            invalid = self.api.post(
                self.list_url(), self.payload(self.first, self.expired, self.unnamed, self.non_member), format="json"
            )
            self.assertEqual(invalid.status_code, 400)
            self.assertSetEqual(
                {int(key) for key in invalid.data["data"]["customer_details"]},
                {self.expired.pk, self.unnamed.pk, self.non_member.pk},
            )
            self.assertFalse(OfflineBusiness.objects.exists())
            self.create(self.first)
        with patch("django.utils.timezone.now", return_value=shanghai_midnight + timedelta(days=1)):
            candidates = self.api.get(f"{self.base}eligible-customers/", {"keyword": "first"})
            self.assertEqual(candidates.data["data"]["count"], 0)
            self.assertEqual(self.api.get(self.list_url(self.first)).data["data"]["count"], 1)

    def test_shared_edits_and_per_customer_edits_stay_in_scope(self):
        business = self.create(self.first, self.second)
        business_id = business["id"]
        shared = self.api.patch(self.business_url(business_id), {"name": "更名"}, format="json")
        self.assertEqual(shared.status_code, 200, shared.data)
        isolated = self.api.patch(
            self.link_url(business_id, self.first), {"quantity": 5, "note": "改单客户"}, format="json",
        )
        self.assertEqual(isolated.status_code, 200, isolated.data)
        result = self.api.get(self.list_url(self.second)).data["data"]["results"][0]
        self.assertEqual(result["name"], "更名")
        self.assertEqual(result["customer_details"][0]["quantity"], 2)
        self.assertNotEqual(result["customer_details"][0]["note"], "改单客户")
        missing = self.api.patch(self.link_url(business_id, self.expired), {"quantity": 6}, format="json")
        self.assertEqual(missing.status_code, 404)

    def test_collection_patch_revalidates_additions_and_preserves_expired_history(self):
        business_id = self.create(self.first)["id"]
        customer_model().objects.filter(pk=self.first.pk).update(member_expires_on=timezone.localdate() - timedelta(days=1))
        invalid = self.api.patch(self.business_url(business_id), self.payload(self.first, self.expired), format="json")
        self.assertEqual(invalid.status_code, 400)
        self.assertEqual(OfflineBusinessCustomer.objects.count(), 1)
        incomplete = self.api.patch(
            self.business_url(business_id), {"customer_details": [{"customer_id": self.second.pk}]}, format="json",
        )
        self.assertEqual(incomplete.status_code, 400)
        valid = self.api.patch(self.business_url(business_id), self.payload(self.first, self.second), format="json")
        self.assertEqual(valid.status_code, 200, valid.data)
        self.assertEqual(valid.data["data"]["customer_count"], 2)

    def test_removing_a_link_keeps_shared_business_and_removing_last_cleans_it(self):
        business_id = self.create(self.first, self.second)["id"]
        self.assertEqual(self.api.delete(self.link_url(business_id, self.first)).status_code, 204)
        self.assertEqual(self.api.get(self.list_url(self.first)).data["data"]["count"], 0)
        self.assertEqual(self.api.get(self.list_url(self.second)).data["data"]["count"], 1)
        self.assertEqual(self.api.delete(self.link_url(business_id, self.second)).status_code, 204)
        self.assertFalse(OfflineBusiness.objects.exists())
        self.assertFalse(OfflineBusinessParticipant.objects.exists())

    def test_customer_and_business_deletion_cascade_at_the_right_scope(self):
        shared = self.create(self.first, self.second)["id"]
        single = self.create(self.first)["id"]
        removed = self.create(self.first, self.second)["id"]
        self.assertEqual(self.api.delete(self.business_url(removed)).status_code, 204)
        self.assertFalse(OfflineBusinessCustomer.objects.filter(business_id=removed).exists())
        self.assertFalse(OfflineBusinessParticipant.objects.filter(business_id=removed).exists())
        customer_model().objects.filter(pk=self.first.pk).delete()
        self.assertFalse(OfflineBusiness.objects.filter(pk=single).exists())
        self.assertEqual(
            list(OfflineBusinessCustomer.objects.filter(business_id=shared).values_list("customer_id", flat=True)),
            [self.second.pk],
        )
        self.assertTrue(OfflineBusinessParticipant.objects.filter(business_id=shared).exists())

    def test_non_founder_can_read_and_is_denied_at_each_write_route(self):
        business_id = self.create(self.first, self.second)["id"]
        manager = self.authenticated(self.manager)
        for url in (self.list_url(), self.list_url(self.first), self.business_url(business_id),
                    f"{self.base}eligible-customers/"):
            self.assertEqual(manager.get(url).status_code, 200)
        for method, url in (
            ("post", self.list_url()), ("post", self.list_url(self.first)),
            ("patch", self.business_url(business_id)), ("delete", self.business_url(business_id)),
            ("patch", self.link_url(business_id, self.first)), ("delete", self.link_url(business_id, self.first)),
        ):
            self.assertEqual(getattr(manager, method)(url, {}, format="json").status_code, 403)
        self.assertEqual(APIClient().get(self.list_url()).status_code, 401)
        self.assertEqual(self.authenticated(self.admin).get(self.list_url()).status_code, 403)
        User.objects.filter(pk=self.founder.pk).update(is_active=False)
        self.assertEqual(self.api.post(self.list_url(), self.payload(self.first), format="json").status_code, 401)

    def test_invalid_values_leave_business_and_audit_unchanged(self):
        cases = [
            {"primary_responsible_id": self.admin.pk},
            {"participant_ids": [self.manager.pk, self.manager.pk]},
            {"participant_ids": [self.admin.pk]},
            {"customer_details": []},
            {"customer_details": self.payload(self.first, self.first)["customer_details"]},
            {"occurred_at": (timezone.now() + timedelta(days=1)).isoformat()},
            {"customer_details": [{"customer_id": self.first.pk, "quantity": 0, "amount": "0.00"}]},
            {"customer_details": [{"customer_id": self.first.pk, "quantity": 1, "amount": "-0.01"}]},
            {"customer_details": [{"customer_id": 99999, "quantity": 1, "amount": "0.00"}]},
        ]
        for overrides in cases:
            with self.subTest(overrides=overrides):
                response = self.api.post(self.list_url(), {**self.payload(self.first), **overrides}, format="json")
                self.assertEqual(response.status_code, 400, response.data)
        self.assertFalse(OfflineBusiness.objects.exists())
        self.assertFalse(AppOperationAuditLog.objects.filter(module="crm").exists())
        self.create(self.first)
        log = AppOperationAuditLog.objects.get(module="crm", action="create")
        self.assertEqual(log.actor_id, self.founder.pk)
        self.assertIn("customer_details", log.changed_fields)
        self.assertIsNone(log.after_data)

    def test_audit_failure_rolls_back_the_entire_registration(self):
        with patch("apps.crm_offline.services.record_app_operation", side_effect=RuntimeError("写入失败")):
            with self.assertRaises(RuntimeError):
                self.api.post(self.list_url(), self.payload(self.first, self.second), format="json")
        self.assertFalse(OfflineBusiness.objects.exists())
        self.assertFalse(OfflineBusinessCustomer.objects.exists())
        self.assertFalse(OfflineBusinessParticipant.objects.exists())
