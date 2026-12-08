import json
import logging

from alibabacloud_push20160801.client import Client as PushClient
from alibabacloud_push20160801.models import PushRequest
from alibabacloud_tea_openapi import models as open_api_models
from darabonba.runtime import RuntimeOptions
from django.conf import settings

logger = logging.getLogger(__name__)

PANDORA_PUSH_TITLE = "Pandora 工作提醒"
PANDORA_PUSH_BODY = "你有一条新的任务提醒，打开 Pandora 查看。"
PANDORA_TEST_PUSH_TITLE = "Pandora 推送测试"
PANDORA_TEST_PUSH_BODY = "这是一条 Pandora 系统推送测试消息。"
PANDORA_ANDROID_CHANNEL_ID = "pandora_task_notifications_high"
PANDORA_HUAWEI_MESSAGE_CATEGORY = "WORK"
PANDORA_OPPO_MESSAGE_CATEGORY = "TODO"
PANDORA_OPPO_NOTIFY_LEVEL = 16
PANDORA_VIVO_MESSAGE_CATEGORY = "TODO"
PANDORA_POPUP_ACTIVITY = "com.projectpandora.app.push.PandoraPushPopupActivity"


class PushConfigurationError(RuntimeError):
    """Raised when server-side EMAS credentials are missing or invalid."""


def _required_settings():
    missing = [
        name
        for name, value in (
            ("EMAS_PUSH_ACCESS_KEY_ID", settings.EMAS_PUSH_ACCESS_KEY_ID),
            ("EMAS_PUSH_ACCESS_KEY_SECRET", settings.EMAS_PUSH_ACCESS_KEY_SECRET),
            ("EMAS_PUSH_APP_KEY", settings.EMAS_PUSH_APP_KEY),
        )
        if not value
    ]
    if not settings.EMAS_PUSH_ENABLED:
        raise PushConfigurationError("EMAS 推送已通过 EMAS_PUSH_ENABLED 关闭。")
    if missing:
        raise PushConfigurationError(f"缺少 EMAS 配置：{', '.join(missing)}。")
    try:
        app_key = int(settings.EMAS_PUSH_APP_KEY)
    except (TypeError, ValueError) as exc:
        raise PushConfigurationError("EMAS_PUSH_APP_KEY 必须是数字。") from exc
    return app_key


def send_push_to_account(account_id, title, body, *, extra_parameters=None):
    """Send one Android system notification to devices bound to a Pandora user ID."""
    app_key = _required_settings()
    config = open_api_models.Config(
        access_key_id=settings.EMAS_PUSH_ACCESS_KEY_ID,
        access_key_secret=settings.EMAS_PUSH_ACCESS_KEY_SECRET,
        region_id=settings.EMAS_PUSH_REGION_ID,
        endpoint=settings.EMAS_PUSH_ENDPOINT,
    )
    client = PushClient(config)
    request = PushRequest(
        app_key=app_key,
        push_type="NOTICE",
        device_type="ANDROID",
        target="ACCOUNT",
        target_value=str(account_id),
        title=title,
        body=body,
        store_offline=True,
        android_notification_channel=PANDORA_ANDROID_CHANNEL_ID,
        android_message_huawei_category=PANDORA_HUAWEI_MESSAGE_CATEGORY,
        android_message_oppo_category=PANDORA_OPPO_MESSAGE_CATEGORY,
        android_message_oppo_notify_level=PANDORA_OPPO_NOTIFY_LEVEL,
        android_message_vivo_category=PANDORA_VIVO_MESSAGE_CATEGORY,
        android_open_type="APPLICATION",
        android_popup_activity=PANDORA_POPUP_ACTIVITY,
        android_popup_title=title,
        android_popup_body=body,
        android_ext_parameters=json.dumps(extra_parameters or {}, ensure_ascii=False),
    )
    response = client.push_with_options(
        request,
        RuntimeOptions(connect_timeout=3000, read_timeout=5000),
    )
    response_body = getattr(response, "body", None)
    return getattr(response_body, "request_id", None)


def send_test_push_to_account(account_id):
    return send_push_to_account(
        account_id,
        PANDORA_TEST_PUSH_TITLE,
        PANDORA_TEST_PUSH_BODY,
        extra_parameters={"type": "pandora_push_test"},
    )


def dispatch_task_notification_push(notification_id):
    """Best-effort post-commit delivery; the in-app row remains authoritative."""
    from apps.tasks.models import TaskNotification

    try:
        notification = TaskNotification.objects.only("id", "recipient_id", "task_id").get(
            pk=notification_id
        )
    except TaskNotification.DoesNotExist:
        logger.warning("Skipping EMAS push for missing task notification id=%s", notification_id)
        return

    try:
        request_id = send_push_to_account(
            notification.recipient_id,
            PANDORA_PUSH_TITLE,
            PANDORA_PUSH_BODY,
            extra_parameters={
                "type": "task_notification",
                "notificationId": str(notification.pk),
                "taskId": str(notification.task_id),
            },
        )
        logger.info(
            "Submitted EMAS task notification push id=%s request_id=%s",
            notification.pk,
            request_id or "unknown",
        )
    except PushConfigurationError as exc:
        logger.warning("Skipping EMAS task notification push id=%s: %s", notification.pk, exc)
    except Exception:
        logger.exception("EMAS task notification push failed id=%s", notification.pk)
