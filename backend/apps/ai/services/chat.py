"""发送消息、流式回答与重新生成的编排。

消息先落库再调模型；回答状态（生成中/已完成/失败/已停止）与内容一并持久化，
失败时绝不伪造完整回答。
"""
import json
import logging
import time

from django.conf import settings
from django.db import transaction
from rest_framework.exceptions import NotFound, ValidationError

from apps.ai.models import AIMessage
from apps.ai.services import attachments as attachment_service
from apps.ai.services import context as context_service
from apps.ai.services import conversations as conversation_service
from apps.ai.services import deepseek, titles

logger = logging.getLogger(__name__)

FLUSH_INTERVAL_SECONDS = 1.0


def sse_event(event, payload):
    return f"event: {event}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"


def _clean_content(content):
    text = (content or "").strip()
    if len(text) > settings.AI_MESSAGE_MAX_CHARS:
        raise ValidationError({"content": f"单条消息不能超过 {settings.AI_MESSAGE_MAX_CHARS} 个字符。"})
    return text


def prepare_send(*, actor, conversation, content, attachment_ids):
    """校验并落库：一条用户消息 + 一条待生成的助手消息。"""
    text = _clean_content(content)
    if not text and not attachment_ids:
        raise ValidationError({"content": "消息不能为空：请填写文字或添加附件。"})
    with transaction.atomic():
        # 附件行必须在事务内加锁，避免同一附件被并发请求关联到两条消息。
        selected = attachment_service.select_sendable_attachments(
            conversation=conversation, actor=actor, attachment_ids=attachment_ids,
        )
        if not text and not selected:
            raise ValidationError({"content": "消息不能为空：请填写文字或添加附件。"})
        user_message = AIMessage.objects.create(
            conversation=conversation,
            role=AIMessage.Role.USER,
            content=text,
            status=AIMessage.Status.COMPLETED,
        )
        if selected:
            attachment_service.link_attachments(user_message, selected)
        assistant_message = AIMessage.objects.create(
            conversation=conversation,
            role=AIMessage.Role.ASSISTANT,
            status=AIMessage.Status.GENERATING,
            reply_to=user_message,
            model_name=settings.DEEPSEEK_CHAT_MODEL,
        )
        conversation_service.touch(conversation)
    return user_message, assistant_message


def prepare_regeneration(*, conversation, user_message_id):
    """为已有用户消息新建回答，不重复创建用户消息。"""
    user_message = AIMessage.objects.filter(
        pk=user_message_id, conversation=conversation, role=AIMessage.Role.USER,
    ).first()
    if user_message is None:
        raise NotFound("消息不存在。")
    previous = AIMessage.objects.filter(
        conversation=conversation, role=AIMessage.Role.ASSISTANT, reply_to=user_message,
    ).order_by("-created_at", "-id").first()
    assistant_message = AIMessage.objects.create(
        conversation=conversation,
        role=AIMessage.Role.ASSISTANT,
        status=AIMessage.Status.GENERATING,
        reply_to=user_message,
        regenerated_from=previous,
        model_name=settings.DEEPSEEK_CHAT_MODEL,
    )
    conversation_service.touch(conversation)
    return user_message, assistant_message


def _save_partial(assistant_message, content):
    assistant_message.content = content
    assistant_message.save(update_fields=["content", "updated_at"])


def _finish(assistant_message, *, status, content=None, error_message=""):
    fields = ["status", "error_message", "updated_at"]
    assistant_message.status = status
    assistant_message.error_message = error_message[:300]
    if content is not None:
        assistant_message.content = content
        fields.append("content")
    assistant_message.save(update_fields=fields)


def _user_facing_error(exc):
    detail = getattr(exc, "detail", None)
    if isinstance(detail, str):
        text = detail
    elif detail is not None:
        text = json.dumps(detail, ensure_ascii=False, default=str)
    else:
        text = ""
    return (text or "AI 服务暂时不可用，请稍后重试。")[:300]


def stream_answer(*, conversation, user_message, assistant_message, request_id, regenerate=False):
    """SSE 生成器：message_started → assistant_delta* → message_completed | error。"""
    pieces = []
    last_flush = time.monotonic()
    attempt = 0
    try:
        # Keep the first yield inside the guarded section too: a client may disconnect
        # before it receives this event, and that must not leave the row GENERATING.
        yield sse_event("message_started", {
            "user_message_id": user_message.pk,
            "assistant_message_id": assistant_message.pk,
            "requestId": request_id,
        })
        selected = list(user_message.attachments.order_by("created_at", "id"))
        while True:
            # 重新生成时不把该消息的旧回答再喂回模型。
            messages, needs_file_model = context_service.build_chat_messages(
                conversation=conversation,
                user_message=user_message,
                attachments=selected,
                excluded_reply_to=user_message if regenerate else None,
            )
            model = settings.DEEPSEEK_FILE_MODEL if needs_file_model else None
            try:
                for piece in deepseek.stream_chat(messages, model=model):
                    pieces.append(piece)
                    yield sse_event("assistant_delta", {
                        "delta": piece,
                        "assistant_message_id": assistant_message.pk,
                        "requestId": request_id,
                    })
                    now = time.monotonic()
                    if now - last_flush >= FLUSH_INTERVAL_SECONDS:
                        _save_partial(assistant_message, "".join(pieces))
                        last_flush = now
            except deepseek.DeepSeekFileRejected:
                # 服务商文件引用过期/被删除：从 COS 原件重新上传后重试一次。
                if attempt >= 1 or not selected:
                    raise
                attempt += 1
                logger.info("Retrying AI answer after re-uploading attachments (message %s)", assistant_message.pk)
                for attachment in selected:
                    context_service.invalidate_attachment_file(attachment)
                continue
            break
    except GeneratorExit:
        # 客户端主动停止或断开：保留已生成内容并标记为已停止。
        _finish(
            assistant_message,
            status=AIMessage.Status.STOPPED,
            content="".join(pieces),
            error_message="用户已停止生成。",
        )
        raise
    except Exception as exc:  # noqa: BLE001 - 上游任何失败都要转成可重试状态
        logger.warning("AI answer generation failed for message %s", assistant_message.pk, exc_info=True)
        message = _user_facing_error(exc)
        _finish(
            assistant_message,
            status=AIMessage.Status.FAILED,
            content="".join(pieces),
            error_message=message,
        )
        yield sse_event("error", {
            "code": getattr(exc, "status_code", 502) or 502,
            "message": message,
            "assistant_message_id": assistant_message.pk,
            "requestId": request_id,
        })
        return

    content = "".join(pieces)
    if not content.strip():
        _finish(
            assistant_message,
            status=AIMessage.Status.FAILED,
            content=content,
            error_message="AI 未返回任何内容，请重试。",
        )
        yield sse_event("error", {
            "code": 502,
            "message": "AI 未返回任何内容，请重试。",
            "assistant_message_id": assistant_message.pk,
            "requestId": request_id,
        })
        return

    _finish(assistant_message, status=AIMessage.Status.COMPLETED, content=content)
    conversation = titles.maybe_generate_title(conversation, user_message, content)
    yield sse_event("message_completed", {
        "assistant_message_id": assistant_message.pk,
        "status": AIMessage.Status.COMPLETED,
        "conversation": {
            "id": conversation.pk,
            "title": conversation.title,
            "title_is_edited": conversation.title_is_edited,
        },
        "requestId": request_id,
    })
