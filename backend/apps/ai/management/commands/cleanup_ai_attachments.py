from django.core.management.base import BaseCommand

from apps.ai.services.attachments import process_delete_queue, queue_expired_unlinked


class Command(BaseCommand):
    help = "清理 AI 聊天附件：过期未关联的附件入队，并重试已排队的 COS 删除。"

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=200)

    def handle(self, *args, **options):
        queued = queue_expired_unlinked()
        deleted, failed = process_delete_queue(limit=max(1, options["limit"]))
        self.stdout.write(self.style.SUCCESS(
            f"AI 附件清理完成：新入队 {queued} 个，已删除 {deleted} 个对象，失败 {failed} 个（保留待重试）。"
        ))
