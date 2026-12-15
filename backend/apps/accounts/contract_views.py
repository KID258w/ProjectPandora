from drf_spectacular.utils import extend_schema
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response

from apps.attachments.models import BusinessAttachment, EmployeeContractAttachmentLink
from apps.attachments.serializers import AttachmentDownloadSerializer
from apps.attachments.services import CONTRACT_PREVIEW_TYPES, issue_download_url
from apps.core.api import AdministratorAPIView, NoStoreMixin

from .contract_ocr import recognize_employee_contract
from .contract_serializers import (
    ContractArchiveSerializer,
    ContractInputSerializer,
    ContractRecognitionRequestSerializer,
    ContractRecognitionResponseSerializer,
    ContractSerializer,
)
from .contracts import CONTRACT_PURPOSE, contract_archive, contract_data, employee_for_contracts, save_contract
from .models import User


def _save_contract_response(request, user_id, contract_id=None):
    serializer = ContractInputSerializer(data=request.data, partial=contract_id is not None)
    serializer.is_valid(raise_exception=True)
    contract = save_contract(
        user_id=user_id, contract_id=contract_id, actor=request.user, values=serializer.validated_data,
    )
    return contract_data(contract)


class EmployeeContractArchiveView(NoStoreMixin, AdministratorAPIView):
    serializer_class = ContractArchiveSerializer

    @extend_schema(tags=["员工合同"], summary="读取员工劳动合同档案", responses={200: ContractArchiveSerializer, 404: None})
    def get(self, request, user_id):
        return Response(contract_archive(employee_for_contracts(user_id)))

    @extend_schema(tags=["员工合同"], summary="登记劳动合同或续签",
                   request=ContractInputSerializer, responses={201: ContractSerializer, 404: None})
    def post(self, request, user_id):
        return Response(_save_contract_response(request, user_id), status=201)


class EmployeeContractEditView(NoStoreMixin, AdministratorAPIView):
    serializer_class = ContractSerializer

    @extend_schema(tags=["员工合同"], summary="编辑指定劳动合同",
                   request=ContractInputSerializer, responses={200: ContractSerializer, 404: None})
    def patch(self, request, user_id, contract_id):
        return Response(_save_contract_response(request, user_id, contract_id))


class EmployeeContractFileURLView(NoStoreMixin, AdministratorAPIView):
    serializer_class = AttachmentDownloadSerializer
    inline = False

    @extend_schema(
        tags=["员工合同"], summary="签发合同文件短时访问地址",
        description="仅 PDF、PNG、JPEG 支持 preview-url。download-url 支持所有允许的合同文件。",
        responses={200: AttachmentDownloadSerializer, 404: None, 503: None},
    )
    def get(self, request, user_id, contract_id, file_id):
        link = EmployeeContractAttachmentLink.objects.select_related("attachment").filter(
            contract_id=contract_id, contract__employee_id=user_id,
            contract__employee__account_type=User.AccountType.BUSINESS, attachment_id=file_id,
            attachment__purpose=CONTRACT_PURPOSE, attachment__status=BusinessAttachment.Status.LINKED,
        ).first()
        if link is None:
            raise NotFound("合同文件不存在。")
        if self.inline and link.attachment.mime_type not in CONTRACT_PREVIEW_TYPES:
            raise ValidationError("该文件不支持在线预览，请下载后查看。")
        return Response(issue_download_url(link.attachment, inline=self.inline))


class EmployeeContractRecognitionView(NoStoreMixin, AdministratorAPIView):
    serializer_class = ContractRecognitionRequestSerializer
    parser_classes = [MultiPartParser, FormParser]

    @extend_schema(
        tags=["员工合同"], summary="识别待归档的员工合同主文件",
        description=(
            "通过 multipart/form-data 直接接收本次请求的合同文件；识别时不访问 COS，也不创建附件记录。"
            "OCR 文本和模型原始输出仅在请求期间处理，不会写入数据库或日志。"
        ),
        request=ContractRecognitionRequestSerializer,
        responses={200: ContractRecognitionResponseSerializer, 400: None, 404: None, 502: None, 503: None},
    )
    def post(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result = recognize_employee_contract(
            uploaded_file=serializer.validated_data["file"],
            employee_id=serializer.validated_data.get("employee_id"),
        )
        return Response(result)
