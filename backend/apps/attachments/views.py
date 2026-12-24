from drf_spectacular.utils import extend_schema
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.response import Response

from apps.core.api import AdministratorAPIView, BusinessAPIView, NoStoreMixin
from apps.tasks.models import Task, TaskSubmission
from apps.tasks.services import require_creator, require_executable, visible_task

from .models import (
    BusinessAttachment,
    CompanyItemAttachmentLink,
    TaskAttachmentLink,
    TaskSubmissionAttachmentLink,
)
from .serializers import (
    ADMIN_UPLOAD_PURPOSES,
    APP_UPLOAD_PURPOSES,
    AdminUploadIntentInputSerializer,
    AppUploadIntentInputSerializer,
    AttachmentDownloadSerializer,
    UploadCompleteSerializer,
    UploadIntentSerializer,
)
from .services import confirm_upload, issue_download_url, issue_upload_intent


def _validated(serializer_class, data):
    serializer = serializer_class(data=data)
    serializer.is_valid(raise_exception=True)
    return serializer.validated_data


def _validate_task_definition_upload(request, task_id):
    if task_id is None:
        return
    task = visible_task(request, task_id)
    require_creator(task, request.user)
    if task.lifecycle_status != Task.Lifecycle.ACTIVE or task.completion_status != Task.Completion.UNFINISHED:
        raise ValidationError("已完成或取消的任务不能修改定义。")
    if task.submissions.filter(review_status=TaskSubmission.Review.WAITING).exists():
        raise ValidationError("待验收任务不能修改定义。")


def _validate_submission_upload(request, task_id):
    if task_id is None:
        raise ValidationError({"task_id": "任务成果附件必须指定任务。"})
    task = visible_task(request, task_id)
    require_executable(task, request.user)
    first_submission = task.submissions.order_by("submitted_at", "pk").first()
    latest_submission = task.submissions.order_by("submitted_at", "pk").last()
    if latest_submission and latest_submission.review_status == TaskSubmission.Review.WAITING:
        raise ValidationError("已有待验收的完成提交。")
    if first_submission and (
        latest_submission.review_status != TaskSubmission.Review.RETURNED
        or first_submission.submitted_by_id != request.user.pk
    ):
        raise PermissionDenied("成果被退回后，只能由首次提交的负责人修改并重新提交。")


def _create_upload_intent(request, *, admin):
    serializer = AdminUploadIntentInputSerializer if admin else AppUploadIntentInputSerializer
    values = _validated(serializer, request.data)
    purpose = values["purpose"]
    if purpose == BusinessAttachment.Purpose.TASK_DEFINITION:
        _validate_task_definition_upload(request, values.get("task_id"))
    elif purpose == BusinessAttachment.Purpose.TASK_SUBMISSION:
        _validate_submission_upload(request, values.get("task_id"))
    result = issue_upload_intent(
        actor=request.user,
        purpose=purpose,
        original_name=values["original_name"],
        mime_type=values.get("mime_type", ""),
        size_bytes=values["size_bytes"],
    )
    return Response(result, status=201)


class AdminUploadIntentView(NoStoreMixin, AdministratorAPIView):
    serializer_class = UploadIntentSerializer

    @extend_schema(
        tags=["业务附件"], summary="签发公司事件或员工合同附件上传地址",
        description="Web 管理员可上传公司事件或员工合同文件。PUT 时须携带响应中的 headers。",
        request=AdminUploadIntentInputSerializer, responses={201: UploadIntentSerializer, 503: None},
        operation_id="admin_attachment_upload_intent",
    )
    def post(self, request):
        return _create_upload_intent(request, admin=True)


class AppUploadIntentView(BusinessAPIView):
    serializer_class = UploadIntentSerializer

    @extend_schema(
        tags=["业务附件"], summary="签发任务附件上传地址",
        description="仅可为本人可创建/编辑的任务或本人可提交成果的任务上传。返回的 PUT 地址仅针对单个对象和指定 Content-Type，有效期 15 分钟。",
        request=AppUploadIntentInputSerializer, responses={201: UploadIntentSerializer},
        operation_id="app_attachment_upload_intent",
    )
    def post(self, request):
        return _create_upload_intent(request, admin=False)


class AdminUploadCompleteView(AdministratorAPIView):
    serializer_class = UploadCompleteSerializer

    @extend_schema(
        tags=["业务附件"], summary="确认公司事件或员工合同附件上传",
        description="后端使用 COS HEAD 核对上传对象大小和 Content-Type。校验成功后文件可关联到对应业务。",
        request=None, responses={200: UploadCompleteSerializer, 404: None, 503: None},
        operation_id="admin_attachment_upload_complete",
    )
    def post(self, request, pk):
        result = confirm_upload(attachment_id=pk, actor=request.user, purposes=ADMIN_UPLOAD_PURPOSES)
        return Response(result)


class AppUploadCompleteView(BusinessAPIView):
    serializer_class = UploadCompleteSerializer

    @extend_schema(
        tags=["业务附件"], summary="确认任务附件上传",
        description="后端使用 COS HEAD 核对对象大小与 Content-Type；校验成功后附件可关联到匹配的任务记录。",
        request=None, responses=UploadCompleteSerializer, operation_id="app_attachment_upload_complete",
    )
    def post(self, request, pk):
        result = confirm_upload(attachment_id=pk, actor=request.user, purposes=APP_UPLOAD_PURPOSES)
        return Response(result)


def _issue_download(request, pk, *, admin):
    attachment = BusinessAttachment.objects.filter(pk=pk).first()
    if attachment is None or attachment.status != BusinessAttachment.Status.LINKED:
        raise NotFound("附件不存在。")
    if attachment.purpose == BusinessAttachment.Purpose.COMPANY_ITEM:
        link = CompanyItemAttachmentLink.objects.select_related("item").filter(attachment=attachment).first()
        if link is None:
            raise NotFound("附件不存在。")
        if not admin and link.item.status != link.item.Status.PUBLISHED:
            raise NotFound("附件不存在。")
    elif attachment.purpose == BusinessAttachment.Purpose.TASK_DEFINITION:
        if admin:
            raise NotFound("附件不存在。")
        link = TaskAttachmentLink.objects.filter(attachment=attachment).first()
        if link is None:
            raise NotFound("附件不存在。")
        visible_task(request, link.task_id)
    elif attachment.purpose == BusinessAttachment.Purpose.TASK_SUBMISSION:
        if admin:
            raise NotFound("附件不存在。")
        link = TaskSubmissionAttachmentLink.objects.select_related("submission").filter(
            attachment=attachment,
        ).first()
        if link is None:
            raise NotFound("附件不存在。")
        visible_task(request, link.submission.task_id)
    else:
        raise NotFound("附件不存在。")
    return Response(issue_download_url(attachment))


class AdminAttachmentDownloadView(AdministratorAPIView):
    serializer_class = AttachmentDownloadSerializer

    @extend_schema(
        tags=["业务附件"], summary="获取公司事件附件下载地址",
        description="管理员可下载任意状态公司事件中关联的文件；地址有效期 5 分钟，业务详情不返回 COS 地址。",
        responses=AttachmentDownloadSerializer, operation_id="admin_attachment_download_url",
    )
    def get(self, request, pk):
        return _issue_download(request, pk, admin=True)


class AppAttachmentDownloadView(BusinessAPIView):
    serializer_class = AttachmentDownloadSerializer

    @extend_schema(
        tags=["业务附件"], summary="获取任务或已发布事件附件下载地址",
        description="每次签发前重新校验当前业务对象可见权限。地址有效期 5 分钟，业务详情不返回 COS 地址。",
        responses=AttachmentDownloadSerializer, operation_id="app_attachment_download_url",
    )
    def get(self, request, pk):
        return _issue_download(request, pk, admin=False)
