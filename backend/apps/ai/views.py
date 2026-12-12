import uuid

from django.http import StreamingHttpResponse
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import generics
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from apps.accounts.authentication import IsBusinessUser, ScopedJWTAuthentication
from apps.ai.models import AIMessage
from apps.ai.serializers import (
    AIConsentInputSerializer,
    AIConsentRecordedSerializer,
    AIConsentSerializer,
    AIConversationDeleteSerializer,
    AIConversationListSerializer,
    AIConversationPageSerializer,
    AIConversationSerializer,
    AIConversationTitleSerializer,
    AIConversationTitleInputSerializer,
    AIMessageCreateInputSerializer,
    AIMessagePageSerializer,
    AIMessageSerializer,
    AIUploadCompleteSerializer,
    AIUploadIntentInputSerializer,
    AIUploadIntentSerializer,
)
from apps.ai.services import attachments as attachment_service
from apps.ai.services import chat as chat_service
from apps.ai.services import consent as consent_service
from apps.ai.services import conversations as conversation_service
from apps.core.api import (
    BusinessAPIView,
    EnvelopeSchema,
    StandardPagination,
    paginated_response,
)

AI_TAG = "AI 助手"

SSE_DESCRIPTION = """模型回答以 `text/event-stream` 逐步返回，事件序列固定为：

```
event: message_started
data: {"user_message_id":702,"assistant_message_id":703,"requestId":"<uuid>"}

event: assistant_delta
data: {"delta":"文件主要说明了……","assistant_message_id":703,"requestId":"<uuid>"}

event: message_completed
data: {"assistant_message_id":703,"status":"completed","conversation":{"id":700,"title":"项目计划摘要","title_is_edited":false},"requestId":"<uuid>"}

event: error
data: {"code":502,"message":"AI 服务暂时不可用","requestId":"<uuid>"}
```

失败时发送 `event: error` 并把 AI 消息标记为 `failed`；客户端断开或主动停止时后端把消息标记为
`stopped` 并尽可能中止上游请求。生成过程中不会把失败结果伪装成完整回答。
"""


def _validated(serializer_class, data):
    serializer = serializer_class(data=data)
    serializer.is_valid(raise_exception=True)
    return serializer.validated_data


def _streaming_response(generator):
    response = StreamingHttpResponse(generator, content_type="text/event-stream; charset=utf-8")
    # 逐段推送：禁止缓存，并告知 nginx 关闭代理缓冲（否则 App 收不到增量）。
    response["Cache-Control"] = "no-cache, no-store"
    response["X-Accel-Buffering"] = "no"
    return response


class StreamingBusinessAPIView(generics.GenericAPIView):
    """业务用户接口：SSE 响应不再包 code/message/data 外壳，其余错误仍使用统一结构。"""

    schema = EnvelopeSchema()
    authentication_classes = [ScopedJWTAuthentication]
    permission_classes = [IsBusinessUser]

    def finalize_response(self, request, response, *args, **kwargs):
        response = super().finalize_response(request, response, *args, **kwargs)
        if isinstance(response, StreamingHttpResponse):
            return response
        response.data = {
            "code": response.status_code,
            "message": "success" if response.status_code < 400 else "请求失败",
            "data": response.data,
            "requestId": str(uuid.uuid4()),
        }
        return response


class AIConsentView(BusinessAPIView):
    @extend_schema(
        tags=[AI_TAG], summary="查看 AI 数据处理同意状态",
        responses=AIConsentSerializer, operation_id="ai_consent_retrieve",
    )
    def get(self, request):
        return Response(consent_service.consent_state(request.user))

    @extend_schema(
        tags=[AI_TAG], summary="记录 AI 数据处理同意",
        description="首次使用 AI 前必须明确同意当前版本的数据处理说明；未同意时后端不会将消息或附件发送给 DeepSeek。",
        request=AIConsentInputSerializer, responses=AIConsentRecordedSerializer,
        operation_id="ai_consent_create",
    )
    def post(self, request):
        values = _validated(AIConsentInputSerializer, request.data)
        if not values["consent"]:
            raise ValidationError({"consent": "需要明确同意数据处理说明后才能使用 AI 助手。"})
        state = consent_service.record_consent(request.user, values["policy_version"])
        return Response({
            "has_consented": state["has_consented"],
            "policy_version": state["current_policy_version"],
            "consented_at": state["consented_at"],
        })


class AIConversationListCreateView(BusinessAPIView):
    pagination_class = StandardPagination

    @extend_schema(
        tags=[AI_TAG], summary="列出本人的 AI 对话",
        responses={200: AIConversationPageSerializer}, operation_id="ai_conversation_list",
    )
    def get(self, request):
        queryset = conversation_service.list_conversations(request.user)
        return paginated_response(
            self, request, queryset,
            lambda rows: AIConversationListSerializer(rows, many=True).data,
        )

    @extend_schema(
        tags=[AI_TAG], summary="新建 AI 对话",
        description="新建对话不继承任何其他对话的消息或附件。",
        request=None, responses=AIConversationSerializer, operation_id="ai_conversation_create",
    )
    def post(self, request):
        conversation = conversation_service.create_conversation(request.user)
        return Response(AIConversationSerializer(conversation).data)


class AIConversationDetailView(BusinessAPIView):
    @extend_schema(
        tags=[AI_TAG], summary="查看本人 AI 对话",
        responses=AIConversationSerializer, operation_id="ai_conversation_retrieve",
    )
    def get(self, request, pk):
        conversation = conversation_service.owned_conversation(request.user, pk)
        return Response(AIConversationSerializer(conversation).data)

    @extend_schema(
        tags=[AI_TAG], summary="修改对话标题",
        description="用户修改后的标题会被标记为人工标题，后续自动生成不会覆盖。",
        request=AIConversationTitleInputSerializer, responses=AIConversationTitleSerializer,
        operation_id="ai_conversation_update_title",
    )
    def patch(self, request, pk):
        conversation = conversation_service.owned_conversation(request.user, pk)
        values = _validated(AIConversationTitleInputSerializer, request.data)
        conversation = conversation_service.update_title(conversation, values["title"])
        data = AIConversationSerializer(conversation).data
        return Response({
            "id": data["id"], "title": data["title"],
            "title_is_edited": data["title_is_edited"], "updated_at": data["updated_at"],
        })

    @extend_schema(
        tags=[AI_TAG], summary="删除对话",
        description="对话立即从列表和后续模型上下文中移除；关联 COS 原件进入可重试的清理流程。",
        responses=AIConversationDeleteSerializer, operation_id="ai_conversation_destroy",
    )
    def delete(self, request, pk):
        conversation = conversation_service.owned_conversation(request.user, pk)
        conversation_service.delete_conversation(conversation)
        return Response({"deleted": True, "attachment_cleanup": "scheduled"})


class AIMessageCollectionView(StreamingBusinessAPIView):
    pagination_class = StandardPagination

    @extend_schema(
        tags=[AI_TAG], summary="查询对话消息历史",
        description="按时间正序返回消息及附件展示元数据；只包含本人当前对话的内容。",
        responses={200: AIMessagePageSerializer}, operation_id="ai_message_list",
    )
    def get(self, request, pk):
        conversation = conversation_service.owned_conversation(request.user, pk)
        queryset = (
            AIMessage.objects.filter(conversation=conversation)
            .prefetch_related("attachments")
            .order_by("created_at", "id")
        )
        return paginated_response(
            self, request, queryset,
            lambda rows: AIMessageSerializer(rows, many=True).data,
        )

    @extend_schema(
        tags=[AI_TAG], summary="发送消息并流式获得回答",
        description=(
            "消息至少包含非空文本或一个已完成上传的附件；每条消息最多 5 个附件，单个文件不超过 20 MB。"
            "附件必须属于当前用户和当前对话。\n\n" + SSE_DESCRIPTION
        ),
        request=AIMessageCreateInputSerializer,
        responses={(200, "text/event-stream"): OpenApiResponse(
            response=OpenApiTypes.STR, description=SSE_DESCRIPTION,
        )},
        operation_id="ai_message_create",
    )
    def post(self, request, pk):
        conversation = conversation_service.owned_conversation(request.user, pk)
        values = _validated(AIMessageCreateInputSerializer, request.data)
        consent_service.require_consent(request.user)
        user_message, assistant_message = chat_service.prepare_send(
            actor=request.user,
            conversation=conversation,
            content=values.get("content", ""),
            attachment_ids=values.get("attachment_ids", []),
        )
        request_id = str(uuid.uuid4())
        return _streaming_response(chat_service.stream_answer(
            conversation=conversation,
            user_message=user_message,
            assistant_message=assistant_message,
            request_id=request_id,
        ))


class AIMessageRegenerateView(StreamingBusinessAPIView):
    @extend_schema(
        tags=[AI_TAG], summary="重新生成回答",
        description="为已有用户消息生成新的回答，不重复创建用户消息；旧回答保留为历史记录。\n\n" + SSE_DESCRIPTION,
        request=None,
        responses={(200, "text/event-stream"): OpenApiResponse(
            response=OpenApiTypes.STR, description=SSE_DESCRIPTION,
        )},
        operation_id="ai_message_regenerate",
    )
    def post(self, request, pk, message_id):
        conversation = conversation_service.owned_conversation(request.user, pk)
        consent_service.require_consent(request.user)
        user_message, assistant_message = chat_service.prepare_regeneration(
            conversation=conversation, user_message_id=message_id,
        )
        request_id = str(uuid.uuid4())
        return _streaming_response(chat_service.stream_answer(
            conversation=conversation,
            user_message=user_message,
            assistant_message=assistant_message,
            request_id=request_id,
            regenerate=True,
        ))


class AIAttachmentUploadIntentView(BusinessAPIView):
    @extend_schema(
        tags=[AI_TAG], summary="申请 AI 附件上传地址",
        description=(
            "返回私有 COS 的短时 PUT 地址；客户端直接 PUT 文件后调用完成确认接口。"
            "仅支持图片、PDF、Word、Excel、PowerPoint 与 TXT，单个文件不超过 20 MB。"
        ),
        request=AIUploadIntentInputSerializer, responses=AIUploadIntentSerializer,
        operation_id="ai_attachment_upload_intent",
    )
    def post(self, request, pk):
        conversation = conversation_service.owned_conversation(request.user, pk)
        consent_service.require_consent(request.user)
        values = _validated(AIUploadIntentInputSerializer, request.data)
        intent = attachment_service.issue_upload_intent(
            actor=request.user,
            conversation=conversation,
            original_name=values["original_name"],
            mime_type=values.get("mime_type", ""),
            size_bytes=values["size_bytes"],
        )
        return Response(AIUploadIntentSerializer(intent).data)


class AIAttachmentCompleteView(BusinessAPIView):
    @extend_schema(
        tags=[AI_TAG], summary="确认 AI 附件上传完成",
        description="后端用 COS HEAD 核对对象存在、大小与类型后，附件才可与消息关联。",
        request=None, responses=AIUploadCompleteSerializer, operation_id="ai_attachment_complete",
    )
    def post(self, request, pk):
        attachment = attachment_service.confirm_upload(attachment_id=pk, actor=request.user)
        return Response({
            "attachment_id": attachment.pk,
            "status": attachment.status,
            "original_name": attachment.original_name,
            "mime_type": attachment.mime_type,
            "size_bytes": attachment.size_bytes,
        })
