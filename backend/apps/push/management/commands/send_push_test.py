from django.core.management.base import BaseCommand, CommandError

from apps.accounts.models import User
from apps.push.services import (
    PushConfigurationError,
    PANDORA_TEST_PUSH_BODY,
    PANDORA_TEST_PUSH_TITLE,
    send_test_push_to_account,
)


class Command(BaseCommand):
    help = "Send a local EMAS test notification to one active Pandora business account."

    def add_arguments(self, parser):
        parser.add_argument("--user-id", type=int, required=True, help="Pandora business user ID")

    def handle(self, *args, **options):
        user_id = options["user_id"]
        if not User.objects.filter(
            pk=user_id,
            account_type=User.AccountType.BUSINESS,
            is_active=True,
        ).exists():
            raise CommandError("找不到启用中的业务账号；请确认 --user-id 是 Pandora 用户 ID。")

        try:
            request_id = send_test_push_to_account(user_id)
        except PushConfigurationError as exc:
            raise CommandError(str(exc)) from exc
        except Exception as exc:
            raise CommandError(f"EMAS 推送请求失败：{exc}") from exc

        self.stdout.write(self.style.SUCCESS(
            f"已提交推送：account_id={user_id}, title={PANDORA_TEST_PUSH_TITLE!r}, "
            f"body={PANDORA_TEST_PUSH_BODY!r}, request_id={request_id or 'unknown'}"
        ))
