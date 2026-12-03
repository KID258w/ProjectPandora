from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from apps.attachments.models import BusinessAttachment, CompanyItemAttachmentLink
from apps.attachments.services import new_object_key, validate_upload_metadata
from apps.attachments.storage import get_cos_client
from apps.content.models import CompanyItemAttachment


class Command(BaseCommand):
    help = "将旧版 MEDIA_ROOT 公司事项附件迁移到私有 COS，并建立新的附件关联。"

    def add_arguments(self, parser):
        parser.add_argument(
            "--prune-local", action="store_true",
            help="仅在新版本健康检查通过后清理已迁移的本地副本。",
        )

    @staticmethod
    def prune_local_copy(legacy):
        if not legacy.file_key:
            return
        legacy.file_key.delete(save=False)
        legacy.file_key = ""
        legacy.save(update_fields=["file_key"])

    def handle(self, *args, **options):
        rows = CompanyItemAttachment.objects.select_related("item").order_by("item_id", "uploaded_at", "pk")
        if not rows.exists():
            self.stdout.write(self.style.SUCCESS("没有旧版公司事项附件需要迁移。"))
            return

        try:
            client = get_cos_client()
        except Exception as exc:
            raise CommandError("请先配置 COS_SECRET_ID、COS_SECRET_KEY、COS_REGION 和 COS_BUCKET。") from exc

        migrated = 0
        for legacy in rows.iterator():
            now = timezone.now()
            existing = BusinessAttachment.objects.filter(legacy_source=legacy).first()
            if existing is not None:
                existing_link = CompanyItemAttachmentLink.objects.filter(attachment=existing).first()
                if existing.status == BusinessAttachment.Status.LINKED and existing_link is not None:
                    if options["prune_local"]:
                        self.prune_local_copy(legacy)
                    continue
                if existing.status != BusinessAttachment.Status.PENDING or existing_link is not None:
                    raise CommandError(f"旧附件记录 {legacy.pk} 的迁移状态不完整，请先检查 COS 对象后重试。")
                if existing.purpose != BusinessAttachment.Purpose.COMPANY_ITEM:
                    raise CommandError(f"旧附件记录 {legacy.pk} 对应的新附件用途不匹配，已停止迁移。")
                attachment = existing
            else:
                if not legacy.file_key:
                    raise CommandError(f"旧附件记录 {legacy.pk} 没有关联本地文件，已停止迁移。")
                original_name, mime_type = validate_upload_metadata(
                    legacy.original_name, legacy.mime_type, legacy.size_bytes,
                )
                with transaction.atomic():
                    attachment = BusinessAttachment.objects.create(
                        uploader=None,
                        legacy_source=legacy,
                        purpose=BusinessAttachment.Purpose.COMPANY_ITEM,
                        object_key=new_object_key(BusinessAttachment.Purpose.COMPANY_ITEM),
                        original_name=original_name,
                        mime_type=mime_type,
                        size_bytes=legacy.size_bytes,
                        status=BusinessAttachment.Status.PENDING,
                        intent_expires_at=now + timedelta(minutes=15),
                        orphan_expires_at=now + timedelta(hours=24),
                    )
            if not legacy.file_key:
                raise CommandError(f"旧附件记录 {legacy.pk} 没有可重试的本地文件。")
            original_name, mime_type = validate_upload_metadata(legacy.original_name, legacy.mime_type, legacy.size_bytes)
            storage = legacy.file_key.storage
            storage_name = legacy.file_key.name
            try:
                with storage.open(storage_name, "rb") as source:
                    body = source.read()
            except Exception as exc:
                raise CommandError(f"无法读取旧附件记录 {legacy.pk} 的本地文件，已停止迁移。") from exc
            if len(body) != legacy.size_bytes:
                raise CommandError(f"旧附件记录 {legacy.pk} 的文件大小与数据库不一致，已停止迁移。")

            try:
                client.put_object(
                    Bucket=settings.COS_BUCKET,
                    Key=attachment.object_key,
                    Body=body,
                    ContentType=mime_type,
                )
                head = client.head_object(
                    Bucket=settings.COS_BUCKET,
                    Key=attachment.object_key,
                )
                headers = {str(key).lower(): value for key, value in head.items()}
                actual_size = int(headers.get("content-length", -1))
                actual_mime = str(headers.get("content-type", "")).lower().split(";")[0].strip()
                if actual_size != len(body) or actual_mime != mime_type:
                    raise CommandError(f"旧附件记录 {legacy.pk} 上传后的 COS 校验失败。")
            except CommandError:
                raise
            except Exception as exc:
                raise CommandError(f"旧附件记录 {legacy.pk} 上传 COS 失败；原文件已保留，可重试迁移。") from exc

            with transaction.atomic():
                attachment.status = BusinessAttachment.Status.LINKED
                attachment.uploaded_at = timezone.now()
                attachment.intent_expires_at = None
                attachment.orphan_expires_at = None
                attachment.save(update_fields=["status", "uploaded_at", "intent_expires_at", "orphan_expires_at"])
                sort_order = CompanyItemAttachmentLink.objects.filter(item_id=legacy.item_id).count()
                CompanyItemAttachmentLink.objects.create(
                    item=legacy.item, attachment=attachment, sort_order=sort_order,
                )
            if options["prune_local"]:
                try:
                    self.prune_local_copy(legacy)
                except Exception as exc:
                    raise CommandError(
                        f"旧附件记录 {legacy.pk} 已在 COS 验证并关联，但本地副本清理失败；重新运行命令可重试清理。"
                    ) from exc
            migrated += 1

        local_state = "并清理本地副本" if options["prune_local"] else "；本地副本暂时保留以支持部署回滚"
        self.stdout.write(self.style.SUCCESS(f"旧版公司事项附件迁移完成：迁移 {migrated} 个文件{local_state}。"))
