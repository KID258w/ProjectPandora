from django.core.management.base import BaseCommand

from apps.crm.authorization import cleanup_expired_authorizations


class Command(BaseCommand):
    help = "Delete expired single-customer CRM authorization grants."

    def handle(self, *args, **options):
        deleted = cleanup_expired_authorizations()
        self.stdout.write(self.style.SUCCESS(f"已清理 {deleted} 条过期客户授权。"))
