from datetime import datetime, timedelta, timezone as utc
from unittest.mock import patch
from uuid import uuid4

from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import AccessToken

from apps.attachments.models import BusinessAttachment
from apps.attachments.services import process_delete_queue, queue_expired_unlinked

from .models import AdminAuditLog, EmployeeContract, User


@override_settings(
    PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"],
    COS_BUCKET="test-contracts",
    BUSINESS_ATTACHMENT_MAX_BYTES=20 * 1024 * 1024,
    TIME_ZONE="UTC",
)
class EmployeeContractTests(APITestCase):
    purpose = BusinessAttachment.Purpose.EMPLOYEE_CONTRACT
    states = BusinessAttachment.Status
    users_url = "/api/v1/admin/users/"

    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_superuser("admin")
        cls.other_admin = User.objects.create_superuser("other-admin")
        cls.employee = User.objects.create_user(
            "employee", display_name="李明", account_type=User.AccountType.BUSINESS,
            business_role=User.Role.FOUNDER,
        )
        cls.other_employee = User.objects.create_user(
            "other-employee", account_type=User.AccountType.BUSINESS, business_role=User.Role.FOUNDER,
            is_active=False,
        )

    def setUp(self):
        self.authenticate(self.admin)
        client = patch("apps.attachments.services.get_cos_client")
        self.cos = client.start().return_value
        self.addCleanup(client.stop)
        self.cos.get_presigned_url.return_value = "https://cos.example.invalid/object?q-signature=fixture"
        self.cos.head_object.return_value = {"Content-Length": "120", "Content-Type": "application/pdf"}

    def authenticate(self, user=None):
        if user is None:
            self.client.credentials()
        else:
            token = AccessToken.for_user(user)
            token["account_type"] = user.account_type
            self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")

    def url(self, employee=None, suffix=""):
        return f"{self.users_url}{(employee or self.employee).pk}/contracts/{suffix}"

    def ready(self, *, name="合同.pdf", mime="application/pdf", uploader=None, purpose=None, state=None):
        return BusinessAttachment.objects.create(
            original_name=name, mime_type=mime, size_bytes=120, uploader=uploader or self.admin,
            purpose=purpose or self.purpose, object_key=f"test/{uuid4()}", status=state or self.states.READY,
            uploaded_at=timezone.now(), orphan_expires_at=timezone.now() + timedelta(days=1),
        )

    def dates(self, **fields):
        return {"signed_date": "2026-11-01", "start_date": "2026-11-02", "end_date": "2026-12-15", **fields}

    def register(self, main, employee=None, **fields):
        response = self.client.post(self.url(employee), self.dates(main_attachment_id=main.pk, **fields), format="json")
        self.assertEqual(response.status_code, 201, response.data)
        return response.data["data"]

    def archive(self, today):
        # Force UTC to be one day earlier than the intended Shanghai date.
        now = datetime.fromisoformat(f"{today}T00:00:00+08:00").astimezone(utc.utc)
        with patch("apps.accounts.contracts.timezone.now", return_value=now):
            response = self.client.get(self.url())
            page = self.client.get(self.users_url)
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response["Cache-Control"], "no-store")
        self.assertEqual(page.status_code, 200, page.data)
        archive = response.data["data"]
        row = next(row for row in page.data["data"]["results"] if row["id"] == self.employee.pk)
        self.assertEqual(row["contract_summary"], {key: archive[key] for key in ("status", "expiring_soon")})
        return archive

    def test_archive_date_boundaries_red_dot_and_renewal_gap(self):
        self.assertEqual(self.archive("2026-12-01")["status"], "unsigned")
        current = self.register(self.ready())
        for day, dot in (("2026-11-30", False), ("2026-12-01", True), ("2026-12-15", True)):
            archive = self.archive(day)
            self.assertEqual((archive["status"], archive["expiring_soon"]), ("active", dot))
            self.assertEqual(archive["current_contract"]["id"], current["id"])
        renewal = self.register(self.ready(), signed_date="2026-12-01", start_date="2026-12-18",
                                end_date="2026-12-28")
        archive = self.archive("2026-12-15")
        self.assertEqual(archive["current_contract"]["id"], current["id"])
        self.assertFalse(archive["expiring_soon"])
        self.assertEqual([row["id"] for row in archive["pending_contracts"]], [renewal["id"]])
        archive = self.archive("2026-12-16")
        self.assertEqual((archive["status"], archive["expiring_soon"], archive["current_contract"]),
                         ("pending_effective", False, None))
        archive = self.archive("2026-12-18")
        self.assertEqual(archive["current_contract"]["id"], renewal["id"])
        self.assertTrue(archive["expiring_soon"])
        self.assertEqual([row["id"] for row in archive["history"]], [current["id"]])
        self.assertCountEqual(AdminAuditLog.objects.filter(module="employee_contracts").values_list("action", flat=True),
                              ["create", "renew"])

    def test_overlapping_renewal_waits_and_history_sorts_by_signed_date(self):
        later_signed = self.register(self.ready(), signed_date="2026-05-01",
                                     start_date="2026-01-01", end_date="2026-01-31")
        earlier_signed = self.register(self.ready(), signed_date="2026-02-01",
                                       start_date="2026-03-01", end_date="2026-05-01")
        current = self.register(self.ready())
        renewal = self.register(self.ready(), signed_date="2026-12-01", start_date="2026-12-12",
                                end_date="2027-01-01")
        archive = self.archive("2026-12-15")
        self.assertEqual(archive["current_contract"]["id"], current["id"])
        self.assertEqual([row["id"] for row in archive["pending_contracts"]], [renewal["id"]])
        self.assertEqual([row["id"] for row in archive["history"]], [later_signed["id"], earlier_signed["id"]])
        self.assertEqual(self.archive("2026-12-16")["current_contract"]["id"], renewal["id"])

    def test_intent_completion_and_private_contract_access(self):
        intent = self.client.post("/api/v1/admin/attachments/upload-intents/", {
            "purpose": self.purpose, "original_name": "合同.pdf", "mime_type": "application/pdf", "size_bytes": 120,
        }, format="json")
        self.assertEqual(intent.status_code, 201, intent.data)
        self.assertEqual(intent["Cache-Control"], "no-store")
        self.assertEqual(intent.data["data"]["headers"]["x-cos-forbid-overwrite"], "true")
        main = BusinessAttachment.objects.get(pk=intent.data["data"]["attachment_id"])
        unauthorized_save = self.client.post(self.url(), self.dates(main_attachment_id=main.pk), format="json")
        self.assertEqual(unauthorized_save.status_code, 400)
        self.assertFalse(EmployeeContract.objects.exists())
        completion_url = f"/api/v1/admin/attachments/{main.pk}/complete/"
        self.authenticate(self.other_admin)
        self.assertEqual(self.client.post(completion_url).status_code, 404)
        self.authenticate(self.admin)
        self.assertEqual(self.client.post(completion_url).status_code, 200)
        self.cos.head_object.assert_called_once_with(Bucket="test-contracts", Key=main.object_key)

        doc = self.ready(name="补充.docx", mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document")
        saved = self.register(main, supplement_attachment_ids=[doc.pk])
        files = [saved["main_attachment"], *saved["supplement_attachments"]]
        self.assertEqual([(file["id"], file["role"], file["can_preview"]) for file in files],
                         [(main.pk, "main", True), (doc.pk, "supplement", False)])
        self.assertNotIn("q-signature", str(saved))
        self.assertNotIn(main.object_key, str(saved))

        path = f"{saved['id']}/files/"
        self.authenticate(self.other_admin)
        preview = self.client.get(self.url(suffix=f"{path}{main.pk}/preview-url/"))
        self.assertEqual(preview.status_code, 200, preview.data)
        self.assertEqual(preview["Cache-Control"], "no-store")
        params = self.cos.get_presigned_url.call_args.kwargs["Params"]
        self.assertTrue(params["response-content-disposition"].startswith("inline;"))
        self.assertEqual(params["response-cache-control"], "no-store")
        self.assertEqual(self.client.get(self.url(suffix=f"{path}{doc.pk}/preview-url/")).status_code, 400)
        download = self.client.get(self.url(suffix=f"{path}{doc.pk}/download-url/"))
        self.assertEqual(download.status_code, 200)
        self.assertTrue(self.cos.get_presigned_url.call_args.kwargs["Params"]["response-content-disposition"].startswith("attachment;"))
        self.assertEqual(self.client.get(f"/api/v1/admin/attachments/{main.pk}/download-url/").status_code, 404)
        self.assertEqual(self.client.get(self.url(self.other_employee, f"{path}{main.pk}/download-url/")).status_code, 404)
        self.assertEqual(self.client.get(self.url(suffix=f"{path}{self.ready().pk}/download-url/")).status_code, 404)
        self.cos.get_presigned_url.side_effect = RuntimeError("sensitive storage detail")
        failure = self.client.get(self.url(suffix=f"{path}{main.pk}/preview-url/"))
        self.assertEqual(failure.status_code, 503)
        self.assertNotIn("sensitive storage detail", str(failure.data))

    def test_permissions_block_contracts_and_app_uploads(self):
        file = self.ready()
        contract = self.register(file)
        preview = self.url(suffix=f"{contract['id']}/files/{file.pk}/preview-url/")
        for user, code in ((None, 401), (self.employee, 403)):
            with self.subTest(user=user):
                self.authenticate(user)
                self.assertEqual(self.client.get(self.url()).status_code, code)
                self.assertEqual(self.client.get(preview).status_code, code)
                self.assertEqual(self.client.patch(self.url(suffix=f"{contract['id']}/"), {}, format="json").status_code, code)
        self.assertEqual(self.client.post("/api/v1/app/attachments/upload-intents/", {
            "purpose": self.purpose, "original_name": "contract.pdf", "size_bytes": 120,
        }, format="json").status_code, 400)
        self.assertEqual(self.client.post(f"/api/v1/app/attachments/{file.pk}/complete/").status_code, 404)
        self.assertEqual(self.client.get(f"/api/v1/app/attachments/{file.pk}/download-url/").status_code, 404)
        self.assertEqual(self.client.get(f"/api/v1/app/users/{self.employee.pk}/contracts/").status_code, 404)
        self.cos.get_presigned_url.assert_not_called()
        self.authenticate(self.admin)
        self.assertEqual(self.client.get(self.url(self.admin)).status_code, 404)
        self.assertEqual(self.client.delete(self.url(suffix=f"{contract['id']}/")).status_code, 405)

    def test_file_and_form_validation(self):
        for name, size in (("bad.exe", 120), ("大.pdf", 10 * 1024 * 1024 + 1), ("空.pdf", 0)):
            intent = self.client.post("/api/v1/admin/attachments/upload-intents/", {
                "purpose": self.purpose, "original_name": name, "size_bytes": size,
            }, format="json")
            self.assertEqual(intent.status_code, 400, intent.data)
        main = self.ready()
        wrong_purpose = self.ready(purpose=BusinessAttachment.Purpose.COMPANY_ITEM)
        other_upload = self.ready(uploader=self.other_admin)
        for data in (
            self.dates(), self.dates(main_attachment_id=main.pk, end_date="2026-11-01"),
            self.dates(main_attachment_id=wrong_purpose.pk), self.dates(main_attachment_id=other_upload.pk),
            self.dates(main_attachment_id=main.pk, supplement_attachment_ids=[main.pk]),
            self.dates(main_attachment_id=main.pk, supplement_attachment_ids=list(range(1, 11))),
        ):
            self.assertEqual(self.client.post(self.url(), data, format="json").status_code, 400, data)
        self.assertFalse(EmployeeContract.objects.exists())
        self.assertFalse(AdminAuditLog.objects.filter(module="employee_contracts").exists())

        supplements = [self.ready(name=f"补充{i}.txt", mime="text/plain").pk for i in range(9)]
        self.assertEqual(len(self.register(main, supplement_attachment_ids=supplements)["supplement_attachments"]), 9)
        self.assertEqual(self.client.post(self.url(self.other_employee), self.dates(main_attachment_id=main.pk),
                                          format="json").status_code, 400)

    def test_existing_event_and_task_uploads_keep_their_own_scopes(self):
        for user, scope, purpose in (
            (self.admin, "admin", BusinessAttachment.Purpose.COMPANY_ITEM),
            (self.employee, "app", BusinessAttachment.Purpose.TASK_DEFINITION),
        ):
            with self.subTest(scope=scope):
                self.authenticate(user)
                base = f"/api/v1/{scope}/attachments/"
                response = self.client.post(base + "upload-intents/", {
                    "purpose": purpose, "original_name": "原有附件.pdf", "size_bytes": 120,
                }, format="json")
                self.assertEqual(response.status_code, 201, response.data)
                intent = response.data["data"]
                self.assertEqual(intent["headers"], {"Content-Type": "application/pdf"})
                self.assertEqual(self.client.post(base + f"{intent['attachment_id']}/complete/").status_code, 200)

    def test_failed_upload_preserves_old_file_and_cleans_up_replacements_after_commit(self):
        main = self.ready()
        supplement = self.ready()
        saved = self.register(main, supplement_attachment_ids=[supplement.pk])
        edit = self.url(suffix=f"{saved['id']}/")
        mismatch_intent = self.client.post("/api/v1/admin/attachments/upload-intents/", {
            "purpose": self.purpose, "original_name": "bad.pdf", "size_bytes": 121,
        }, format="json")
        self.assertEqual(mismatch_intent.status_code, 201)
        invalid_id = mismatch_intent.data["data"]["attachment_id"]
        self.assertEqual(self.client.post(f"/api/v1/admin/attachments/{invalid_id}/complete/").status_code, 400)
        self.assertEqual(self.client.patch(edit, {"main_attachment_id": invalid_id}, format="json").status_code, 400)
        self.assertTrue(main.employee_contract_link)
        self.cos.delete_object.assert_not_called()

        replacement = self.ready(name="新版.pdf")
        self.cos.delete_object.side_effect = RuntimeError("temporary")
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.patch(edit, {
                "main_attachment_id": replacement.pk, "supplement_attachment_ids": [],
            }, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["data"]["main_attachment"]["id"], replacement.pk)
        self.assertEqual(response.data["data"]["supplement_attachments"], [])
        for old in (main, supplement):
            old.refresh_from_db()
            self.assertEqual((old.status, old.delete_attempts), (self.states.DELETE_PENDING, 1))
        self.cos.delete_object.side_effect = None
        self.assertEqual(process_delete_queue(attachment_ids=[main.pk, supplement.pk]), (2, 0))
        queue_expired_unlinked()
        replacement.refresh_from_db()
        self.assertEqual(replacement.status, self.states.LINKED)
        audit = AdminAuditLog.objects.get(module="employee_contracts", action="edit")
        self.assertEqual(audit.actor_id, self.admin.pk)
        self.assertEqual(audit.after_data["employee_id"], self.employee.pk)
        self.assertEqual([row["id"] for row in audit.before_data["files"]], [main.pk, supplement.pk])
        self.assertEqual([row["original_name"] for row in audit.after_data["files"]], ["新版.pdf"])
        self.assertNotIn(replacement.object_key, str(audit.after_data))

    def test_removed_file_is_purged_after_its_upload_url_expires(self):
        main = self.ready()
        main.intent_expires_at = timezone.now() + timedelta(minutes=10)
        main.save(update_fields=["intent_expires_at"])
        saved = self.register(main)
        replacement = self.ready()
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.patch(self.url(suffix=f"{saved['id']}/"), {
                "main_attachment_id": replacement.pk,
            }, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        main.refresh_from_db()
        self.assertEqual(main.status, self.states.DELETE_PENDING)
        self.cos.delete_object.assert_not_called()
        old_address = self.url(suffix=f"{saved['id']}/files/{main.pk}/download-url/")
        self.assertEqual(self.client.get(old_address).status_code, 404)
        with patch("apps.attachments.services.timezone.now", return_value=main.intent_expires_at):
            self.assertEqual(process_delete_queue(attachment_ids=[main.pk]), (1, 0))
        self.cos.delete_object.assert_called_once_with(Bucket="test-contracts", Key=main.object_key)

    def test_edit_swaps_roles_and_cannot_transfer_employee_or_delete_on_audit_failure(self):
        main, supplement = self.ready(), self.ready()
        saved = self.register(main, supplement_attachment_ids=[supplement.pk])
        edit = self.url(suffix=f"{saved['id']}/")
        response = self.client.patch(edit, {
            "main_attachment_id": supplement.pk, "supplement_attachment_ids": [main.pk],
        }, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        data = response.data["data"]
        self.assertEqual((data["main_attachment"]["id"], data["main_attachment"]["role"]), (supplement.pk, "main"))
        self.assertEqual([(row["id"], row["role"]) for row in data["supplement_attachments"]], [(main.pk, "supplement")])
        self.assertEqual(self.client.patch(edit, {"employee_id": self.other_employee.pk}, format="json").status_code, 400)
        replacement = self.ready()
        with patch("apps.accounts.contracts.record_audit", side_effect=RuntimeError), self.assertRaises(RuntimeError):
            self.client.patch(edit, {"main_attachment_id": replacement.pk}, format="json")
        self.assertEqual(list(EmployeeContract.objects.get(pk=saved["id"]).file_links.values_list("attachment_id", flat=True)),
                         [supplement.pk, main.pk])
        replacement.refresh_from_db()
        self.assertEqual(replacement.status, self.states.READY)
        self.cos.delete_object.assert_not_called()
