"""AI 助手后端测试：用户隔离、同意门禁、附件限制、流式回答与清理。

模型服务与 COS 全部 mock，测试不产生任何外部调用。
"""
from datetime import timedelta
from unittest.mock import MagicMock, patch

from django.test import SimpleTestCase, TransactionTestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient, APITestCase

from apps.accounts.models import Department, User
from apps.ai.models import AIAttachment, AIConsentRecord, AIConversation, AIMessage
from apps.ai.services import deepseek
from apps.ai.services import attachments as attachment_service

CONSENT_URL = "/api/v1/app/ai/consent/"
CONVERSATIONS_URL = "/api/v1/app/ai/conversations/"


def conversation_url(pk):
    return f"/api/v1/app/ai/conversations/{pk}/"


def messages_url(pk):
    return f"/api/v1/app/ai/conversations/{pk}/messages/"


def regenerate_url(pk, message_id):
    return f"/api/v1/app/ai/conversations/{pk}/messages/{message_id}/regenerate/"


def upload_intent_url(pk):
    return f"/api/v1/app/ai/conversations/{pk}/attachments/upload-intents/"


def complete_url(pk):
    return f"/api/v1/app/ai/attachments/{pk}/complete/"


def _sse(payload):
    return payload


AI_TEST_SETTINGS = dict(
    DEEPSEEK_API_KEY="test-api-key",
    DEEPSEEK_API_BASE_URL="https://api.deepseek.test",
    DEEPSEEK_CHAT_MODEL="deepseek-chat",
    AI_CONSENT_POLICY_VERSION="1.0",
)


@override_settings(**AI_TEST_SETTINGS)
class AITestBase(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.founder = User.objects.create(
            username="founder", display_name="创始人",
            account_type=User.AccountType.BUSINESS, business_role=User.Role.FOUNDER,
        )
        cls.department = Department.objects.create(name="研发")
        cls.manager = User.objects.create(
            username="manager", display_name="部门经理",
            account_type=User.AccountType.BUSINESS,
            business_role=User.Role.DEPARTMENT_MANAGER,
            department=cls.department, manager=cls.founder,
        )

    def setUp(self):
        self.actor = self.founder
        self.client.force_authenticate(user=self.actor)

    def consent(self):
        AIConsentRecord.objects.get_or_create(
            user=self.actor, policy_version="1.0",
        )

    def conversation(self, owner=None, title=None, **fields):
        return AIConversation.objects.create(owner=owner or self.actor, title=title, **fields)

    def user_message(self, conversation, content="你好"):
        return AIMessage.objects.create(
            conversation=conversation, role=AIMessage.Role.USER, content=content,
            status=AIMessage.Status.COMPLETED,
        )

    def events(self, url, payload=None):
        response = self.client.post(url, payload or {}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "text/event-stream; charset=utf-8")
        self.assertEqual(response["X-Accel-Buffering"], "no")
        body = b"".join(response.streaming_content).decode("utf-8")
        events = []
        for block in [chunk for chunk in body.split("\n\n") if chunk.strip()]:
            lines = dict(line.split(": ", 1) for line in block.splitlines() if ": " in line)
            events.append((lines["event"], lines["data"]))
        return events

    def ready_attachment(self, conversation, *, uploader=None, name="plan.pdf",
                         size=1024, mime="application/pdf", status=AIAttachment.Status.READY):
        return AIAttachment.objects.create(
            uploader=uploader or self.actor,
            conversation=conversation,
            object_key=f"ai-attachments/{name}-{timezone.now().timestamp()}",
            original_name=name,
            mime_type=mime,
            size_bytes=size,
            status=status,
            uploaded_at=timezone.now(),
            intent_expires_at=timezone.now() + timedelta(minutes=15),
            orphan_expires_at=timezone.now() + timedelta(hours=1),
        )


class ConsentTests(AITestBase):
    def test_state_starts_unconsented(self):
        response = self.client.get(CONSENT_URL)
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.data["data"]["has_consented"])
        self.assertEqual(response.data["data"]["current_policy_version"], "1.0")
        self.assertIn("requestId", response.data)

    def test_records_consent_for_current_version(self):
        response = self.client.post(CONSENT_URL, {"policy_version": "1.0", "consent": True}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["data"]["has_consented"])
        self.assertEqual(response.data["data"]["policy_version"], "1.0")
        self.assertTrue(AIConsentRecord.objects.filter(user=self.actor, policy_version="1.0").exists())

    def test_rejects_stale_policy_version(self):
        response = self.client.post(CONSENT_URL, {"policy_version": "0.9", "consent": True}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertFalse(AIConsentRecord.objects.exists())

    def test_rejects_false_consent(self):
        response = self.client.post(CONSENT_URL, {"policy_version": "1.0", "consent": False}, format="json")
        self.assertEqual(response.status_code, 400)

    def test_send_without_consent_is_rejected_before_any_model_call(self):
        conversation = self.conversation()
        with patch("apps.ai.services.deepseek.stream_chat") as stream:
            response = self.client.post(messages_url(conversation.pk), {"content": "你好"}, format="json")
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.data["data"]["detail"], "请先阅读并同意 AI 数据处理说明。")
        stream.assert_not_called()
        self.assertFalse(AIMessage.objects.exists())


class ConversationTests(AITestBase):
    def test_create_list_and_detail(self):
        created = self.client.post(CONVERSATIONS_URL, {}, format="json")
        self.assertEqual(created.status_code, 200)
        self.assertIsNone(created.data["data"]["title"])
        self.assertFalse(created.data["data"]["title_is_edited"])

        listed = self.client.get(CONVERSATIONS_URL)
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(listed.data["data"]["count"], 1)

        detail = self.client.get(conversation_url(created.data["data"]["id"]))
        self.assertEqual(detail.status_code, 200)

    def test_list_only_returns_own_conversations(self):
        mine = self.conversation()
        self.conversation(owner=self.manager)
        response = self.client.get(CONVERSATIONS_URL)
        ids = [row["id"] for row in response.data["data"]["results"]]
        self.assertEqual(ids, [mine.pk])

    def test_other_users_conversation_is_not_found(self):
        other = self.conversation(owner=self.manager)
        for method, url, payload in (
            ("get", conversation_url(other.pk), None),
            ("patch", conversation_url(other.pk), {"title": "改个名"}),
            ("delete", conversation_url(other.pk), None),
            ("get", messages_url(other.pk), None),
        ):
            response = getattr(self.client, method)(url, payload, format="json") if payload else getattr(self.client, method)(url)
            self.assertEqual(response.status_code, 404, method)

    def test_title_edit_marks_manual_and_is_not_overwritten(self):
        conversation = self.conversation(title="自动标题")
        response = self.client.patch(conversation_url(conversation.pk), {"title": "  我的标题  "}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["data"]["title"], "我的标题")
        self.assertTrue(response.data["data"]["title_is_edited"])

        conversation.refresh_from_db()
        self.assertEqual(conversation.title, "我的标题")
        self.assertTrue(conversation.title_is_edited)

    def test_blank_title_rejected(self):
        conversation = self.conversation()
        response = self.client.patch(conversation_url(conversation.pk), {"title": "   "}, format="json")
        self.assertEqual(response.status_code, 400)

    def test_delete_removes_conversation_and_schedules_attachment_cleanup(self):
        conversation = self.conversation()
        attachment = self.ready_attachment(conversation)
        response = self.client.delete(conversation_url(conversation.pk))
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["data"]["deleted"])
        self.assertFalse(AIConversation.objects.filter(pk=conversation.pk).exists())
        self.assertFalse(AIMessage.objects.filter(conversation_id=conversation.pk).exists())
        attachment.refresh_from_db()
        self.assertEqual(attachment.status, AIAttachment.Status.DELETE_PENDING)
        self.assertIsNone(attachment.conversation_id)


class MessageValidationTests(AITestBase):
    def setUp(self):
        super().setUp()
        self.consent()
        self.conv = self.conversation()

    def test_empty_message_rejected(self):
        response = self.client.post(messages_url(self.conv.pk), {"content": "   "}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertFalse(AIMessage.objects.exists())

    def test_too_many_attachments_rejected(self):
        ids = [self.ready_attachment(self.conv, name=f"f{index}.pdf").pk for index in range(6)]
        response = self.client.post(
            messages_url(self.conv.pk), {"content": "", "attachment_ids": ids}, format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(AIMessage.objects.exists())

    def test_other_users_attachment_rejected(self):
        foreign = self.ready_attachment(self.conv, uploader=self.manager)
        response = self.client.post(
            messages_url(self.conv.pk), {"content": "看文件", "attachment_ids": [foreign.pk]}, format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("attachment_ids", response.data["data"])

    def test_attachment_from_another_conversation_rejected(self):
        other_conversation = self.conversation()
        attachment = self.ready_attachment(other_conversation)
        response = self.client.post(
            messages_url(self.conv.pk), {"content": "", "attachment_ids": [attachment.pk]}, format="json",
        )
        self.assertEqual(response.status_code, 400)


class AttachmentTests(AITestBase):
    def setUp(self):
        super().setUp()
        self.consent()
        self.conv = self.conversation()

    @override_settings(COS_UPLOAD_URL_TTL_SECONDS=900)
    def test_upload_intent_returns_signed_url(self):
        with patch("apps.ai.services.attachments.get_cos_client") as client_factory:
            client_factory.return_value.get_presigned_url.return_value = "https://cos.example/put"
            response = self.client.post(
                upload_intent_url(self.conv.pk),
                {"original_name": "plan.pdf", "mime_type": "application/pdf", "size_bytes": 1024},
                format="json",
            )
        self.assertEqual(response.status_code, 200)
        data = response.data["data"]
        self.assertEqual(data["upload_url"], "https://cos.example/put")
        self.assertEqual(data["headers"], {"Content-Type": "application/pdf"})
        attachment = AIAttachment.objects.get(pk=data["attachment_id"])
        self.assertEqual(attachment.status, AIAttachment.Status.PENDING)
        self.assertEqual(attachment.conversation_id, self.conv.pk)

    def test_upload_intent_rejects_unsupported_type(self):
        response = self.client.post(
            upload_intent_url(self.conv.pk),
            {"original_name": "virus.exe", "mime_type": "application/x-msdownload", "size_bytes": 10},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(AIAttachment.objects.exists())

    @override_settings(AI_ATTACHMENT_MAX_BYTES=1024)
    def test_upload_intent_rejects_oversize_file(self):
        response = self.client.post(
            upload_intent_url(self.conv.pk),
            {"original_name": "big.pdf", "mime_type": "application/pdf", "size_bytes": 2048},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(AIAttachment.objects.exists())

    def test_upload_intent_requires_matching_mime(self):
        response = self.client.post(
            upload_intent_url(self.conv.pk),
            {"original_name": "plan.pdf", "mime_type": "image/png", "size_bytes": 10},
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_complete_verifies_cos_object(self):
        attachment = self.ready_attachment(self.conv, status=AIAttachment.Status.PENDING)
        attachment.size_bytes = 1024
        attachment.save(update_fields=["size_bytes"])
        head = {"Content-Length": "1024", "Content-Type": "application/pdf"}
        with patch("apps.ai.services.attachments.get_cos_client") as client_factory:
            client_factory.return_value.head_object.return_value = head
            response = self.client.post(complete_url(attachment.pk))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["data"]["status"], AIAttachment.Status.READY)

    def test_complete_rejects_size_mismatch_and_queues_cleanup(self):
        attachment = self.ready_attachment(self.conv, status=AIAttachment.Status.PENDING)
        head = {"Content-Length": "999", "Content-Type": "application/pdf"}
        with patch("apps.ai.services.attachments.get_cos_client") as client_factory:
            client_factory.return_value.head_object.return_value = head
            response = self.client.post(complete_url(attachment.pk))
        self.assertEqual(response.status_code, 400)
        attachment.refresh_from_db()
        self.assertEqual(attachment.status, AIAttachment.Status.DELETE_PENDING)

    def test_cannot_complete_another_users_upload(self):
        attachment = self.ready_attachment(
            self.conv, uploader=self.manager, status=AIAttachment.Status.PENDING,
        )
        response = self.client.post(complete_url(attachment.pk))
        self.assertEqual(response.status_code, 404)


class StreamingAnswerTests(AITestBase):
    def setUp(self):
        super().setUp()
        self.consent()
        self.conv = self.conversation()

    def test_streams_deltas_and_completes(self):
        with patch("apps.ai.services.deepseek.stream_chat", return_value=iter(["文件", "主要说明"])), \
                patch("apps.ai.services.deepseek.complete_chat", return_value="项目计划摘要"):
            events = self.events(messages_url(self.conv.pk), {"content": "请总结这个文件。"})

        names = [name for name, _ in events]
        self.assertEqual(names[0], "message_started")
        self.assertEqual(names[-1], "message_completed")
        self.assertEqual(names.count("assistant_delta"), 2)
        self.assertIn('"delta": "文件"', events[1][1])
        self.assertIn('"title": "项目计划摘要"', events[-1][1])

        assistant = AIMessage.objects.get(pk=self.conv.messages.get(role=AIMessage.Role.ASSISTANT).pk)
        self.assertEqual(assistant.content, "文件主要说明")
        self.assertEqual(assistant.status, AIMessage.Status.COMPLETED)
        self.conv.refresh_from_db()
        self.assertEqual(self.conv.title, "项目计划摘要")
        self.assertFalse(self.conv.title_is_edited)
        self.assertEqual(AIMessage.objects.filter(role=AIMessage.Role.USER).count(), 1)

    def test_keeps_manually_edited_title(self):
        self.conv.title = "我自己起的"
        self.conv.title_is_edited = True
        self.conv.save(update_fields=["title", "title_is_edited"])
        with patch("apps.ai.services.deepseek.stream_chat", return_value=iter(["好"])), \
                patch("apps.ai.services.deepseek.complete_chat") as completion:
            self.events(messages_url(self.conv.pk), {"content": "你好"})
        completion.assert_not_called()
        self.conv.refresh_from_db()
        self.assertEqual(self.conv.title, "我自己起的")

    def test_model_failure_is_visible_and_not_completed(self):
        with patch("apps.ai.services.deepseek.stream_chat", side_effect=RuntimeError("boom")):
            events = self.events(messages_url(self.conv.pk), {"content": "你好"})
        names = [name for name, _ in events]
        self.assertEqual(names[-1], "error")
        self.assertNotIn("message_completed", names)
        assistant = self.conv.messages.get(role=AIMessage.Role.ASSISTANT)
        self.assertEqual(assistant.status, AIMessage.Status.FAILED)
        self.assertTrue(assistant.error_message)

    def test_client_disconnect_marks_stopped(self):
        from apps.ai.services import chat as chat_service

        conversation = self.conv
        user_message, assistant = chat_service.prepare_send(
            actor=self.actor, conversation=conversation, content="你好", attachment_ids=[],
        )

        def stream(_messages, **kwargs):
            yield "第一段"
            yield "第二段"

        with patch("apps.ai.services.deepseek.stream_chat", stream):
            generator = chat_service.stream_answer(
                conversation=conversation, user_message=user_message,
                assistant_message=assistant, request_id="req-1",
            )
            next(generator)  # message_started
            next(generator)  # assistant_delta(第一段)
            generator.close()  # 模拟客户端断开

        assistant.refresh_from_db()
        self.assertEqual(assistant.status, AIMessage.Status.STOPPED)
        self.assertEqual(assistant.content, "第一段")

    def test_regenerate_creates_new_answer_only(self):
        user_message = self.user_message(self.conv, "你好")
        previous = AIMessage.objects.create(
            conversation=self.conv, role=AIMessage.Role.ASSISTANT,
            content="旧回答", status=AIMessage.Status.COMPLETED, reply_to=user_message,
        )
        with patch("apps.ai.services.deepseek.stream_chat", return_value=iter(["新回答"])), \
                patch("apps.ai.services.deepseek.complete_chat", return_value="标题"):
            events = self.events(regenerate_url(self.conv.pk, user_message.pk))

        self.assertEqual([name for name, _ in events][-1], "message_completed")
        self.assertEqual(AIMessage.objects.filter(role=AIMessage.Role.USER).count(), 1)
        answers = AIMessage.objects.filter(role=AIMessage.Role.ASSISTANT).order_by("created_at", "id")
        self.assertEqual(answers.count(), 2)
        latest = answers.last()
        self.assertEqual(latest.content, "新回答")
        self.assertEqual(latest.regenerated_from_id, previous.pk)
        previous.refresh_from_db()
        self.assertEqual(previous.content, "旧回答")

    def test_regenerate_rejects_foreign_message(self):
        other = self.conversation(owner=self.manager)
        foreign_message = self.user_message(other)
        response = self.client.post(regenerate_url(self.conv.pk, foreign_message.pk))
        self.assertEqual(response.status_code, 404)


class AttachmentDrivenContextTests(AITestBase):
    def setUp(self):
        super().setUp()
        self.consent()
        self.conv = self.conversation()

    def test_message_attaches_ready_files_as_file_blocks(self):
        attachment = self.ready_attachment(self.conv)
        captured = {}

        def stream(messages, **kwargs):
            captured["messages"] = messages
            captured["kwargs"] = kwargs
            yield "收到"

        with patch("apps.ai.services.deepseek.stream_chat", stream), \
                patch("apps.ai.services.deepseek.complete_chat", return_value="标题"):
            attachment.deepseek_file_id = "file-1"
            attachment.deepseek_file_expires_at = timezone.now() + timedelta(hours=1)
            attachment.save(update_fields=["deepseek_file_id", "deepseek_file_expires_at"])
            self.events(messages_url(self.conv.pk), {"content": "总结", "attachment_ids": [attachment.pk]})

        user_turn = captured["messages"][-1]
        self.assertEqual(user_turn["role"], "user")
        self.assertEqual(user_turn["content"][0], {"type": "text", "text": "总结"})
        self.assertEqual(user_turn["content"][1], {"type": "file", "file_id": "file-1"})
        # 引用文件块时必须使用支持文件的模型
        self.assertEqual(captured["kwargs"]["model"], "deepseek-flash")
        attachment.refresh_from_db()
        self.assertEqual(attachment.status, AIAttachment.Status.LINKED)
        self.assertEqual(attachment.message.role, AIMessage.Role.USER)

    def test_attachment_only_message_has_no_text_block(self):
        attachment = self.ready_attachment(self.conv)
        attachment.deepseek_file_id = "file-2"
        attachment.deepseek_file_expires_at = timezone.now() + timedelta(hours=1)
        attachment.save(update_fields=["deepseek_file_id", "deepseek_file_expires_at"])
        captured = {}

        def stream(messages, **kwargs):
            captured["messages"] = messages
            yield "收到"

        with patch("apps.ai.services.deepseek.stream_chat", stream), \
                patch("apps.ai.services.deepseek.complete_chat", return_value="标题"):
            self.events(messages_url(self.conv.pk), {"content": "", "attachment_ids": [attachment.pk]})

        self.assertEqual(captured["messages"][-1]["content"], [{"type": "file", "file_id": "file-2"}])

    def test_expired_provider_file_is_reuploaded_from_cos(self):
        attachment = self.ready_attachment(self.conv)
        attachment.deepseek_file_id = "file-old"
        attachment.deepseek_file_expires_at = timezone.now() - timedelta(hours=1)
        attachment.save(update_fields=["deepseek_file_id", "deepseek_file_expires_at"])

        from apps.ai.services import context as context_service

        expires_at = int((timezone.now() + timedelta(hours=2)).timestamp())
        with patch("apps.ai.services.attachments.download_object_bytes", return_value=b"%PDF-1.4"), \
                patch("apps.ai.services.deepseek.upload_file", return_value={
                    "id": "file-new", "expires_at": expires_at, "purpose": "text_recognition",
                }):
            file_id = context_service.ensure_attachment_file(attachment)

        self.assertEqual(file_id, "file-new")
        attachment.refresh_from_db()
        self.assertEqual(attachment.deepseek_file_id, "file-new")
        self.assertGreater(attachment.deepseek_file_expires_at, timezone.now())

    def test_context_contains_only_current_conversation(self):
        other = self.conversation()
        self.user_message(other, "别的对话内容")
        self.user_message(self.conv, "本对话内容")
        captured = {}

        def stream(messages, **kwargs):
            captured["messages"] = messages
            yield "ok"

        with patch("apps.ai.services.deepseek.stream_chat", stream), \
                patch("apps.ai.services.deepseek.complete_chat", return_value="标题"):
            self.events(messages_url(self.conv.pk), {"content": "继续"})

        joined = "\n".join(message["content"] for message in captured["messages"])
        self.assertIn("本对话内容", joined)
        self.assertNotIn("别的对话内容", joined)


class CleanupTests(AITestBase):
    def test_expired_unlinked_attachments_enter_delete_queue(self):
        conversation = self.conversation()
        expired = self.ready_attachment(conversation)
        expired.orphan_expires_at = timezone.now() - timedelta(hours=1)
        expired.save(update_fields=["orphan_expires_at"])

        attachment_service.queue_expired_unlinked()

        expired.refresh_from_db()
        self.assertEqual(expired.status, AIAttachment.Status.DELETE_PENDING)

    def test_delete_queue_retries_and_removes_objects(self):
        conversation = self.conversation()
        attachment = self.ready_attachment(conversation)
        attachment.status = AIAttachment.Status.DELETE_PENDING
        attachment.save(update_fields=["status"])

        with patch("apps.ai.services.attachments.get_cos_client") as client_factory:
            client_factory.return_value.delete_object.return_value = {}
            deleted, failed = attachment_service.process_delete_queue()

        self.assertEqual((deleted, failed), (1, 0))
        self.assertFalse(AIAttachment.objects.filter(pk=attachment.pk).exists())

    def test_delete_failure_keeps_row_for_retry(self):
        conversation = self.conversation()
        attachment = self.ready_attachment(conversation)
        attachment.status = AIAttachment.Status.DELETE_PENDING
        attachment.save(update_fields=["status"])

        with patch("apps.ai.services.attachments.get_cos_client") as client_factory:
            client_factory.return_value.delete_object.side_effect = RuntimeError("cos down")
            deleted, failed = attachment_service.process_delete_queue()

        self.assertEqual((deleted, failed), (0, 1))
        attachment.refresh_from_db()
        self.assertEqual(attachment.delete_attempts, 1)
        self.assertEqual(attachment.status, AIAttachment.Status.DELETE_PENDING)


@override_settings(**AI_TEST_SETTINGS)
class AutocommitFlowTests(TransactionTestCase):
    """在生产式自动提交（非外层测试事务）下验证附件加锁路径不会报事务错误。"""

    client_class = APIClient

    def setUp(self):
        self.founder = User.objects.create(
            username="autocommit-founder",
            account_type=User.AccountType.BUSINESS, business_role=User.Role.FOUNDER,
        )
        AIConsentRecord.objects.create(user=self.founder, policy_version="1.0")
        self.conversation = AIConversation.objects.create(owner=self.founder)
        self.attachment = AIAttachment.objects.create(
            uploader=self.founder,
            conversation=self.conversation,
            object_key="ai-attachments/autocommit",
            original_name="plan.pdf",
            mime_type="application/pdf",
            size_bytes=1024,
            status=AIAttachment.Status.READY,
            uploaded_at=timezone.now(),
            orphan_expires_at=timezone.now() + timedelta(hours=1),
            deepseek_file_id="file-autocommit",
            deepseek_file_expires_at=timezone.now() + timedelta(hours=1),
        )
        self.client.force_authenticate(user=self.founder)

    def test_send_with_attachment_commits_outside_outer_transaction(self):
        with patch("apps.ai.services.deepseek.stream_chat", return_value=iter(["好"])), \
                patch("apps.ai.services.deepseek.complete_chat", return_value="标题"):
            response = self.client.post(
                messages_url(self.conversation.pk),
                {"content": "总结", "attachment_ids": [self.attachment.pk]},
                format="json",
            )
            self.assertEqual(response.status_code, 200)
            body = b"".join(response.streaming_content).decode("utf-8")

        self.assertIn("message_completed", body)
        self.attachment.refresh_from_db()
        self.assertEqual(self.attachment.status, AIAttachment.Status.LINKED)
        self.assertEqual(AIMessage.objects.filter(role=AIMessage.Role.USER).count(), 1)


@override_settings(**AI_TEST_SETTINGS)
class DeepSeekGatewayContractTests(SimpleTestCase):
    """锁定与 DeepSeek 官方 Files / Chat API 的调用契约（不产生外部请求）。"""

    def _response(self, *, status=200, json_data=None, lines=None):
        response = MagicMock()
        response.status_code = status
        response.json.return_value = json_data or {}
        response.text = str(json_data or "")
        response.iter_lines.return_value = [line.encode("utf-8") for line in (lines or [])]
        return response

    @override_settings(DEEPSEEK_FILE_TTL_SECONDS=172800, DEEPSEEK_DOCUMENT_PURPOSE="text_recognition")
    def test_document_upload_uses_recognition_purpose_and_expiry(self):
        response = self._response(json_data={"id": "file-api-1", "expires_at": 1700003600})
        with patch("apps.ai.services.deepseek.requests.post", return_value=response) as post:
            uploaded = deepseek.upload_file(
                filename="plan.pdf", content=b"%PDF-1.4", mime_type="application/pdf",
            )

        self.assertEqual(uploaded["id"], "file-api-1")
        self.assertEqual(uploaded["expires_at"], 1700003600)
        _, kwargs = post.call_args
        self.assertEqual(kwargs["data"]["purpose"], "text_recognition")
        self.assertEqual(kwargs["data"]["expires_after[anchor]"], "created_at")
        self.assertEqual(kwargs["data"]["expires_after[seconds]"], "172800")
        self.assertIn("file", kwargs["files"])

    def test_image_upload_uses_user_data_purpose(self):
        response = self._response(json_data={"id": "file-api-2"})
        with patch("apps.ai.services.deepseek.requests.post", return_value=response) as post:
            deepseek.upload_file(filename="shot.png", content=b"png", mime_type="image/png")
        _, kwargs = post.call_args
        self.assertEqual(kwargs["data"]["purpose"], "user_data")

    @override_settings(DEEPSEEK_FILE_TTL_SECONDS=99999999)
    def test_file_ttl_is_clamped_to_provider_limit(self):
        response = self._response(json_data={"id": "file-api-3"})
        with patch("apps.ai.services.deepseek.requests.post", return_value=response) as post:
            deepseek.upload_file(filename="plan.pdf", content=b"x", mime_type="application/pdf")
        _, kwargs = post.call_args
        self.assertEqual(kwargs["data"]["expires_after[seconds]"], "2592000")

    def test_stream_parses_sse_deltas(self):
        lines = [
            'data: {"choices":[{"delta":{"content":"你"}}]}',
            'data: {"choices":[{"delta":{"content":"好"}}]}',
            "data: [DONE]",
        ]
        response = self._response(lines=lines)
        with patch("apps.ai.services.deepseek.requests.post", return_value=response):
            pieces = list(deepseek.stream_chat([{"role": "user", "content": "hi"}], model="deepseek-flash"))
        self.assertEqual(pieces, ["你", "好"])

    def test_file_rejection_maps_to_retryable_error(self):
        response = self._response(
            status=400, json_data={"error": {"message": "file not found or expired"}},
        )
        with patch("apps.ai.services.deepseek.requests.post", return_value=response):
            with self.assertRaises(deepseek.DeepSeekFileRejected):
                list(deepseek.stream_chat([{"role": "user", "content": []}]))

    def test_missing_api_key_raises_not_configured(self):
        with override_settings(DEEPSEEK_API_KEY=""):
            with self.assertRaises(deepseek.DeepSeekNotConfigured):
                list(deepseek.stream_chat([{"role": "user", "content": "hi"}]))
