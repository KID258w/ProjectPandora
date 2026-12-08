from types import SimpleNamespace
from unittest.mock import patch

from django.test import SimpleTestCase, TestCase, override_settings

from .services import (
    PANDORA_ANDROID_CHANNEL_ID,
    PANDORA_PUSH_BODY,
    PANDORA_PUSH_TITLE,
    PushConfigurationError,
    dispatch_task_notification_push,
    send_push_to_account,
)


@override_settings(
    EMAS_PUSH_ENABLED=True,
    EMAS_PUSH_ACCESS_KEY_ID="test-access-key-id",
    EMAS_PUSH_ACCESS_KEY_SECRET="test-access-key-secret",
    EMAS_PUSH_APP_KEY="123456789",
    EMAS_PUSH_REGION_ID="cn-hangzhou",
    EMAS_PUSH_ENDPOINT="cloudpush.aliyuncs.com",
)
class PushClientTests(SimpleTestCase):
    @patch("apps.push.services.PushClient")
    def test_push_targets_one_android_account_and_stores_offline(self, client_class):
        client = client_class.return_value
        client.push_with_options.return_value = SimpleNamespace(
            body=SimpleNamespace(request_id="request-123")
        )

        request_id = send_push_to_account(
            42,
            "Pandora 工作提醒",
            "打开 Pandora 查看。",
            extra_parameters={"notificationId": "7", "taskId": "19"},
        )

        self.assertEqual(request_id, "request-123")
        request = client.push_with_options.call_args.args[0]
        self.assertEqual(request.app_key, 123456789)
        self.assertEqual(request.push_type, "NOTICE")
        self.assertEqual(request.device_type, "ANDROID")
        self.assertEqual(request.target, "ACCOUNT")
        self.assertEqual(request.target_value, "42")
        self.assertTrue(request.store_offline)
        self.assertEqual(request.android_notification_channel, PANDORA_ANDROID_CHANNEL_ID)
        self.assertEqual(request.android_popup_title, "Pandora 工作提醒")
        self.assertEqual(request.android_popup_body, "打开 Pandora 查看。")

    @override_settings(EMAS_PUSH_ACCESS_KEY_SECRET="", EMAS_PUSH_APP_KEY="")
    @patch("apps.push.services.PushClient")
    def test_missing_credentials_fail_before_provider_call(self, client_class):
        with self.assertRaises(PushConfigurationError):
            send_push_to_account(42, PANDORA_PUSH_TITLE, PANDORA_PUSH_BODY)
        client_class.assert_not_called()


class TaskNotificationDispatchTests(TestCase):
    def setUp(self):
        from apps.accounts.models import User
        from apps.tasks.models import Task

        self.user = User.objects.create_user(
            username="push-test-user",
            password="not-used",
            account_type=User.AccountType.BUSINESS,
            business_role=User.Role.FOUNDER,
        )
        self.task = Task.objects.create(
            creator=self.user,
            assignee=self.user,
            title="受限任务标题",
            description="受限任务正文",
            due_at="2026-12-31T12:00:00Z",
            approval_status=Task.Approval.APPROVED,
        )

    def test_new_notification_dispatches_after_commit_once(self):
        from apps.tasks.models import TaskNotification
        from apps.tasks.services import create_task_notification

        with patch("apps.tasks.services._dispatch_task_notification_push") as dispatch:
            with self.captureOnCommitCallbacks(execute=True) as callbacks:
                notification = create_task_notification(
                    self.task,
                    self.user,
                    TaskNotification.Type.ASSIGNMENT_RECEIVED,
                    "push-test-event",
                )
                duplicate = create_task_notification(
                    self.task,
                    self.user,
                    TaskNotification.Type.ASSIGNMENT_RECEIVED,
                    "push-test-event",
                )

            self.assertEqual(notification.pk, duplicate.pk)
            self.assertEqual(len(callbacks), 1)
            dispatch.assert_called_once_with(notification.pk)

    def test_rolled_back_notification_does_not_dispatch(self):
        from django.db import transaction

        from apps.tasks.models import TaskNotification
        from apps.tasks.services import create_task_notification

        with patch("apps.tasks.services._dispatch_task_notification_push") as dispatch:
            with self.captureOnCommitCallbacks(execute=True) as callbacks:
                try:
                    with transaction.atomic():
                        create_task_notification(
                            self.task,
                            self.user,
                            TaskNotification.Type.ASSIGNMENT_RECEIVED,
                            "rolled-back-event",
                        )
                        raise RuntimeError("rollback")
                except RuntimeError:
                    pass

            self.assertEqual(callbacks, [])
            dispatch.assert_not_called()

    @override_settings(
        EMAS_PUSH_ENABLED=True,
        EMAS_PUSH_ACCESS_KEY_ID="",
        EMAS_PUSH_ACCESS_KEY_SECRET="",
        EMAS_PUSH_APP_KEY="",
    )
    @patch("apps.push.services.send_push_to_account", side_effect=PushConfigurationError("missing config"))
    def test_provider_configuration_failure_keeps_in_app_notification(self, send_push):
        from apps.tasks.models import TaskNotification
        from apps.tasks.services import create_task_notification

        notification = create_task_notification(
            self.task,
            self.user,
            TaskNotification.Type.ASSIGNMENT_RECEIVED,
            "preserved-in-app-event",
        )

        dispatch_task_notification_push(notification.pk)

        self.assertTrue(TaskNotification.objects.filter(pk=notification.pk).exists())
        send_push.assert_called_once()
