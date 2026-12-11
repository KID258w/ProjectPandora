"""对话标题：首轮回答后自动生成，用户改过之后不再覆盖。"""
import logging
import re

from django.conf import settings

from apps.ai.models import AIConversation, AIMessage
from apps.ai.services import deepseek

logger = logging.getLogger(__name__)

_TITLE_PROMPT = (
    "为下面这段对话生成一个简洁的中文标题，不超过 {limit} 个字符。"
    "只输出标题本身，不要引号、不要句号、不要解释。"
)


def _clean(text):
    value = " ".join(str(text or "").split())
    value = value.strip(" \t\"'“”‘’。.,，:：;；!！?？")
    return value[: settings.AI_TITLE_MAX_CHARS]


def _fallback_title(user_message):
    if user_message.content and user_message.content.strip():
        first_line = user_message.content.strip().splitlines()[0]
        return _clean(first_line)
    attachment = user_message.attachments.order_by("created_at", "id").first()
    if attachment is not None:
        base = re.sub(r"\.[A-Za-z0-9]+$", "", attachment.original_name)
        return _clean(base)
    return ""


def maybe_generate_title(conversation, user_message, answer_text):
    """首轮对话完成后生成标题；已手动编辑或已有标题时不动。"""
    conversation.refresh_from_db(fields=["title", "title_is_edited"])
    if conversation.title_is_edited or (conversation.title or "").strip():
        return conversation
    if conversation.messages.filter(role=AIMessage.Role.USER).count() != 1:
        return conversation

    title = ""
    try:
        prompt = _TITLE_PROMPT.format(limit=settings.AI_TITLE_MAX_CHARS)
        raw = deepseek.complete_chat(
            [
                {"role": "system", "content": prompt},
                {
                    "role": "user",
                    "content": (
                        f"用户：{(user_message.content or '').strip()[:500]}\n"
                        f"助手：{(answer_text or '').strip()[:500]}"
                    ),
                },
            ],
            max_tokens=48,
        )
        title = _clean(raw)
    except Exception:  # 标题生成失败不能影响回答本身
        logger.warning("AI title generation failed for conversation %s", conversation.pk, exc_info=True)
    if not title:
        title = _fallback_title(user_message)
    if not title:
        return conversation

    # 仅在用户尚未手动改过、且仍无标题时写入，避免并发覆盖人工标题。
    updated = AIConversation.objects.filter(
        pk=conversation.pk, title_is_edited=False,
    ).filter(title__isnull=True).update(title=title)
    if not updated:
        AIConversation.objects.filter(
            pk=conversation.pk, title_is_edited=False, title="",
        ).update(title=title)
    conversation.refresh_from_db(fields=["title", "title_is_edited"])
    return conversation
