"""Django settings for the Pandora backend scaffold."""

import base64
import hashlib
import os
from pathlib import Path

from cryptography.fernet import Fernet
from dotenv import load_dotenv
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "unsafe-development-key-change-before-deploy")
DEBUG = os.getenv("DJANGO_DEBUG", "True").strip().lower() in {"1", "true", "yes", "on"}
IDENTITY_NUMBER_ENCRYPTION_KEY = os.getenv("IDENTITY_NUMBER_ENCRYPTION_KEY", "").strip()
if not IDENTITY_NUMBER_ENCRYPTION_KEY:
    if not DEBUG:
        raise ImproperlyConfigured("IDENTITY_NUMBER_ENCRYPTION_KEY is required when DEBUG is disabled.")
    derived_key = hashlib.sha256(f"ProjectPandora:id-number:{SECRET_KEY}".encode("utf-8")).digest()
    IDENTITY_NUMBER_ENCRYPTION_KEY = base64.urlsafe_b64encode(derived_key).decode("ascii")
try:
    Fernet(IDENTITY_NUMBER_ENCRYPTION_KEY.encode("ascii"))
except (UnicodeEncodeError, TypeError, ValueError) as exc:
    raise ImproperlyConfigured("IDENTITY_NUMBER_ENCRYPTION_KEY must be a URL-safe base64 Fernet key.") from exc
ALLOWED_HOSTS = [
    host.strip()
    for host in os.getenv("DJANGO_ALLOWED_HOSTS", "127.0.0.1,localhost").split(",")
    if host.strip()
]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "corsheaders",
    "rest_framework",
    "rest_framework_simplejwt",
    "drf_spectacular",
    "drf_spectacular_sidecar",
    "apps.accounts.apps.AccountsConfig",
    "apps.core.apps.CoreConfig",
    "apps.tags.apps.TagsConfig",
    "apps.logs.apps.LogsConfig",
    "apps.tasks.apps.TasksConfig",
    "apps.content.apps.ContentConfig",
    "apps.attachments.apps.AttachmentsConfig",
    "apps.push.apps.PushConfig",
    "apps.ai.apps.AiConfig",
    "apps.home.apps.HomeConfig",
    "apps.crm.apps.CrmConfig",
]

CRM_OFFLINE_APP = "apps.crm_offline.apps.CrmOfflineConfig"
# The offline migration requires the customer app delivered by the CRM orders PR.
if any(app == "apps.crm" or app.startswith("apps.crm.apps.") for app in INSTALLED_APPS):
    INSTALLED_APPS.append(CRM_OFFLINE_APP)

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

sqlite_path = os.getenv("SQLITE_PATH", "").strip()
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": Path(sqlite_path) if sqlite_path else BASE_DIR / "db.sqlite3",
    }
}

AUTH_USER_MODEL = "accounts.User"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "zh-hans"
TIME_ZONE = "Asia/Shanghai"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
# 旧版公司事项附件字段仅用于数据迁移；新业务附件全部存放在私有 COS。
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"
# 业务附件限制与签名有效期；生产环境的 COS 凭据只从服务端环境读取。
BUSINESS_ATTACHMENT_MAX_BYTES = int(os.getenv(
    "BUSINESS_ATTACHMENT_MAX_BYTES",
    os.getenv("COMPANY_ITEM_ATTACHMENT_MAX_BYTES", str(10 * 1024 * 1024)),
))
# CRM imports are capped independently from attachment uploads. The 100 MiB
# default supports the agreed 50,000-row ceiling; tune it after a populated mall
# export is available.
CRM_IMPORT_MAX_FILE_BYTES = int(os.getenv(
    "CRM_IMPORT_MAX_FILE_BYTES",
    str(100 * 1024 * 1024),
))
# Allow a 10 MiB contract file plus multipart boundaries and form fields.
DATA_UPLOAD_MAX_MEMORY_SIZE = 12 * 1024 * 1024
BUSINESS_ATTACHMENT_COS_TIMEOUT_SECONDS = min(
    5, max(1, int(os.getenv("BUSINESS_ATTACHMENT_COS_TIMEOUT_SECONDS", "5"))),
)
BUSINESS_ATTACHMENT_MIME_TYPES = [
    item.strip().lower()
    for item in os.getenv(
        "BUSINESS_ATTACHMENT_MIME_TYPES",
        "application/pdf,image/png,image/jpeg,text/plain,"
        "application/msword,"
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document,"
        "application/vnd.ms-excel,"
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ).split(",")
    if item.strip()
]
COS_SECRET_ID = os.getenv("COS_SECRET_ID", "").strip()
COS_SECRET_KEY = os.getenv("COS_SECRET_KEY", "").strip()
COS_REGION = os.getenv("COS_REGION", "ap-beijing").strip()
COS_BUCKET = os.getenv("COS_BUCKET", "").strip()
COS_UPLOAD_URL_TTL_SECONDS = int(os.getenv("COS_UPLOAD_URL_TTL_SECONDS", "900"))
COS_DOWNLOAD_URL_TTL_SECONDS = int(os.getenv("COS_DOWNLOAD_URL_TTL_SECONDS", "300"))
BUSINESS_ATTACHMENT_ORPHAN_TTL_HOURS = int(os.getenv("BUSINESS_ATTACHMENT_ORPHAN_TTL_HOURS", "24"))
# EMAS OpenAPI server credentials are separate from the Android app and vendor-channel keys.
EMAS_PUSH_ENABLED = os.getenv("EMAS_PUSH_ENABLED", "true").strip().lower() in {"1", "true", "yes", "on"}
EMAS_PUSH_ACCESS_KEY_ID = os.getenv("EMAS_PUSH_ACCESS_KEY_ID", "").strip()
EMAS_PUSH_ACCESS_KEY_SECRET = os.getenv("EMAS_PUSH_ACCESS_KEY_SECRET", "").strip()
EMAS_PUSH_APP_KEY = os.getenv("EMAS_PUSH_APP_KEY", "").strip()
EMAS_PUSH_REGION_ID = os.getenv("EMAS_PUSH_REGION_ID", "cn-hangzhou").strip()
EMAS_PUSH_ENDPOINT = os.getenv("EMAS_PUSH_ENDPOINT", "cloudpush.aliyuncs.com").strip()

# AI 助手（DeepSeek）：密钥只保存在服务端环境变量中，绝不下发给 App 或 Web。
# DeepSeek 与 OpenAI 的接口兼容，BASE_URL 不要带 /v1，代码内统一拼接 /chat/completions
# 与 /files 等路径；请求走 httpx/urllib 之外的标准 requests，超时由这里控制。
DEEPSEEK_API_BASE_URL = os.getenv("DEEPSEEK_API_BASE_URL", "https://api.deepseek.com").strip().rstrip("/")
DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "").strip()
DEEPSEEK_CHAT_MODEL = os.getenv("DEEPSEEK_CHAT_MODEL", "deepseek-chat").strip()
DEEPSEEK_TITLE_MODEL = os.getenv("DEEPSEEK_TITLE_MODEL", DEEPSEEK_CHAT_MODEL).strip()
# 引用 Files API 的文件块时必须使用支持文件的模型（官方文档：deepseek-flash）。
DEEPSEEK_FILE_MODEL = os.getenv("DEEPSEEK_FILE_MODEL", "deepseek-flash").strip()
# 文档类附件（PDF/Word/PowerPoint）的上传 purpose：text_recognition 只解析文字，
# rich_layout_recognition 连图一起交给模型。禁止对文档使用 user_data（官方会返回 400）。
DEEPSEEK_DOCUMENT_PURPOSE = os.getenv("DEEPSEEK_DOCUMENT_PURPOSE", "text_recognition").strip()
DEEPSEEK_TIMEOUT_SECONDS = int(os.getenv("DEEPSEEK_TIMEOUT_SECONDS", "120"))
DEEPSEEK_CONNECT_TIMEOUT_SECONDS = int(os.getenv("DEEPSEEK_CONNECT_TIMEOUT_SECONDS", "10"))
DEEPSEEK_MAX_RETRIES = int(os.getenv("DEEPSEEK_MAX_RETRIES", "1"))
# Contract recognition is synchronous and best-effort. OCR (24s including
# streamed reads) and model extraction (15s) have bounded processing time.
# Multipart body receipt is subject to the request server/proxy timeout.
# Failures fall back to manual entry. The model defaults to the existing chat model.
DEEPSEEK_CONTRACT_MODEL = os.getenv("DEEPSEEK_CONTRACT_MODEL", DEEPSEEK_CHAT_MODEL).strip()
DEEPSEEK_CONTRACT_OCR_TIMEOUT_SECONDS = min(
    24, max(1, int(os.getenv("DEEPSEEK_CONTRACT_OCR_TIMEOUT_SECONDS", "24"))),
)
DEEPSEEK_CONTRACT_MODEL_TIMEOUT_SECONDS = min(
    15, max(1, int(os.getenv("DEEPSEEK_CONTRACT_MODEL_TIMEOUT_SECONDS", "15"))),
)
DEEPSEEK_CONTRACT_MAX_PAGES = min(100, max(1, int(os.getenv("DEEPSEEK_CONTRACT_MAX_PAGES", "100"))))
DEEPSEEK_CONTRACT_MAX_TEXT_CHARS = min(
    100000, max(1000, int(os.getenv("DEEPSEEK_CONTRACT_MAX_TEXT_CHARS", "100000"))),
)
# DeepSeek 文件接口的引用会过期（服务商侧约 48 小时），过期后从 COS 原件重新上传。
# 官方 expires_after[seconds] 允许 3600–2592000（1 小时–30 天）；不传则永久保留，故必须显式传。
DEEPSEEK_FILE_TTL_SECONDS = min(2592000, max(3600, int(os.getenv("DEEPSEEK_FILE_TTL_SECONDS", str(48 * 3600)))))

# AI 对话与附件限制（服务端为准，客户端校验只是提前提示）。
AI_CONSENT_POLICY_VERSION = os.getenv("AI_CONSENT_POLICY_VERSION", "1.0").strip()
AI_MESSAGE_MAX_CHARS = int(os.getenv("AI_MESSAGE_MAX_CHARS", "8000"))
AI_ATTACHMENTS_PER_MESSAGE = int(os.getenv("AI_ATTACHMENTS_PER_MESSAGE", "5"))
AI_ATTACHMENT_MAX_BYTES = int(os.getenv("AI_ATTACHMENT_MAX_BYTES", str(20 * 1024 * 1024)))
AI_ATTACHMENT_MIME_TYPES = [
    item.strip().lower()
    for item in os.getenv(
        "AI_ATTACHMENT_MIME_TYPES",
        "application/pdf,image/png,image/jpeg,image/gif,image/webp,text/plain,"
        "application/msword,"
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document,"
        "application/vnd.ms-excel,"
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet,"
        "application/vnd.ms-powerpoint,"
        "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    ).split(",")
    if item.strip()
]
AI_ATTACHMENT_ORPHAN_TTL_HOURS = int(os.getenv("AI_ATTACHMENT_ORPHAN_TTL_HOURS", "24"))
# 上下文预算：只重放当前对话的历史，按条数与字符数双重裁剪，超限时明确提示而不是静默丢弃。
AI_CONTEXT_MAX_MESSAGES = int(os.getenv("AI_CONTEXT_MAX_MESSAGES", "40"))
AI_CONTEXT_MAX_CHARS = int(os.getenv("AI_CONTEXT_MAX_CHARS", "24000"))
AI_TITLE_MAX_CHARS = int(os.getenv("AI_TITLE_MAX_CHARS", "30"))
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

CORS_ALLOWED_ORIGINS = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ALLOWED_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173",
    ).split(",")
    if origin.strip()
]

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
}

SPECTACULAR_SETTINGS = {
    "TITLE": "Project Pandora 后端接口文档",
    "DESCRIPTION": "Pandora 企业工作管理系统后端 API。当前提供健康检查与身份认证基础接口，业务接口将随功能模块逐步补充。",
    "VERSION": "0.1.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "SWAGGER_UI_DIST": "SIDECAR",
    "REDOC_DIST": "SIDECAR",
    "TAGS": [
        {"name": "基础服务", "description": "服务运行状态与基础信息。"},
        {"name": "身份认证", "description": "账号登录及 JWT 令牌管理。"},
    ],
    # 两组审计枚举同名不同值，显式命名避免 OpenAPI 组件名冲突。
    "ENUM_NAME_OVERRIDES": {
        "AdminAuditModuleEnum": "apps.accounts.models.AdminAuditLog.Module",
        "AdminAuditResultEnum": "apps.accounts.models.AdminAuditLog.Result",
        "EmployeeContractStatusEnum": "apps.accounts.contracts.CONTRACT_STATUS_CHOICES",
        "AppOperationAuditModuleEnum": "apps.accounts.models.AppOperationAuditLog.Module",
        "AppOperationAuditResultEnum": "apps.accounts.models.AppOperationAuditLog.Result",
        "CRMOrderStatusEnum": "apps.crm.models.OnlineOrder.OrderStatus",
        "CRMPaymentStatusEnum": "apps.crm.models.OnlineOrder.PaymentStatus",
    },
}

