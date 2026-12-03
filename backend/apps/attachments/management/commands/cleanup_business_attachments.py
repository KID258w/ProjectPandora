from django.core.management.base import BaseCommand

from apps.attachments.services import process_delete_queue, queue_expired_unlinked


class Command(BaseCommand):
    help = "删除超过保留期的未关联 COS 附件并重试已排队删除的对象。"

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=500)

    def handle(self, *args, **options):
        queue_expired_unlinked()
        deleted, failed = process_delete_queue(limit=max(1, options["limit"]))
        self.stdout.write(self.style.SUCCESS(f"附件清理完成：已删除 {deleted} 个对象，失败 {failed} 个，失败项保留待重试。"))
