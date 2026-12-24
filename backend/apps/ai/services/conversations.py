"""对话的归属校验与增删改查（全部仅限本人）。"""
from django.db.models import OuterRef, Subquery
from django.utils import timezone
from rest_framework.exceptions import NotFound, ValidationError

from apps.ai.models import AIConversation, AIMessage

TITLE_MAX_CHARS = 120
PREVIEW_MAX_CHARS = 80


def list_conversations(actor):
    latest = AIMessage.objects.filter(conversation=OuterRef("pk")).order_by("-created_at", "-id")
    return AIConversation.objects.filter(owner=actor).annotate(
        last_message_content=Subquery(latest.values("content")[:1]),
        last_message_role=Subquery(latest.values("role")[:1]),
        last_message_status=Subquery(latest.values("status")[:1]),
    )


def owned_conversation(actor, conversation_id):
    conversation = AIConversation.objects.filter(pk=conversation_id, owner=actor).first()
    if conversation is None:
        # 不区分「不存在」和「不属于你」，避免泄露他人对话是否存在。
        raise NotFound("对话不存在。")
    return conversation


def create_conversation(actor):
    return AIConversation.objects.create(owner=actor)


def last_message_preview(conversation):
    content = getattr(conversation, "last_message_content", None)
    status = getattr(conversation, "last_message_status", None)
    if status == AIMessage.Status.GENERATING:
        return "正在生成回答…"
    if status == AIMessage.Status.FAILED:
        return "上次回答生成失败"
    if not content:
        return ""
    return " ".join(str(content).split())[:PREVIEW_MAX_CHARS]


def update_title(conversation, title):
    text = " ".join(str(title or "").split())
    if not text:
        raise ValidationError({"title": "标题不能为空。"})
    if len(text) > TITLE_MAX_CHARS:
        raise ValidationError({"title": f"标题不能超过 {TITLE_MAX_CHARS} 个字符。"})
    conversation.title = text
    conversation.title_is_edited = True
    conversation.save(update_fields=["title", "title_is_edited", "updated_at"])
    return conversation


def delete_conversation(conversation):
    from apps.ai.services import attachments

    cleaned = attachments.queue_conversation_attachments(conversation)
    conversation.delete()
    return cleaned


def touch(conversation):
    conversation.updated_at = timezone.now()
    conversation.save(update_fields=["updated_at"])
