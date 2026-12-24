"""AI 数据处理说明的同意状态与门禁。"""
from django.conf import settings
from rest_framework.exceptions import APIException, ValidationError

from apps.ai.models import AIConsentRecord


class ConsentRequired(APIException):
    """未同意当前版本数据处理说明时禁止调用模型。"""

    status_code = 403
    default_detail = "请先阅读并同意 AI 数据处理说明。"
    default_code = "ai_consent_required"


def current_policy_version():
    return settings.AI_CONSENT_POLICY_VERSION


def consent_state(user):
    version = current_policy_version()
    record = (
        AIConsentRecord.objects.filter(user=user, policy_version=version)
        .order_by("-consented_at", "-id")
        .first()
    )
    return {
        "has_consented": record is not None,
        "current_policy_version": version,
        "consented_at": record.consented_at if record else None,
    }


def record_consent(user, policy_version):
    version = current_policy_version()
    if policy_version != version:
        raise ValidationError({"policy_version": f"当前数据处理说明版本为 {version}，请刷新后重新确认。"})
    AIConsentRecord.objects.get_or_create(user=user, policy_version=version)
    return consent_state(user)


def require_consent(user):
    if not AIConsentRecord.objects.filter(user=user, policy_version=current_policy_version()).exists():
        raise ConsentRequired()
