"""DeepSeek 服务端网关。

约束：
- API Key 只从服务端环境变量读取，绝不下发客户端。
- 只发送调用方显式传入的消息与文件，本模块不查询任何 Pandora 业务数据。
- 文件引用（Files API）是服务商侧临时资源，过期后由调用方从 COS 原件重新上传。
"""
import json
import logging
import time
from io import BytesIO

import requests
from django.conf import settings
from rest_framework.exceptions import APIException

logger = logging.getLogger(__name__)


class DeepSeekUnavailable(APIException):
    status_code = 502
    default_detail = "AI 服务暂时不可用，请稍后重试。"
    default_code = "ai_service_unavailable"


class DeepSeekNotConfigured(APIException):
    status_code = 503
    default_detail = "服务器尚未完成 AI 服务配置。"
    default_code = "ai_service_not_configured"


class DeepSeekFileRejected(DeepSeekUnavailable):
    """服务商拒绝对话中的文件引用（通常是引用过期或被删除），可从 COS 原件重新上传后重试。"""


def is_configured():
    return bool(settings.DEEPSEEK_API_KEY)


def _ensure_configured():
    if not is_configured():
        raise DeepSeekNotConfigured()


def _headers(extra=None):
    headers = {
        "Authorization": f"Bearer {settings.DEEPSEEK_API_KEY}",
        "Accept": "application/json",
    }
    if extra:
        headers.update(extra)
    return headers


def _url(path):
    return f"{settings.DEEPSEEK_API_BASE_URL}{path}"


def _timeout():
    return (settings.DEEPSEEK_CONNECT_TIMEOUT_SECONDS, settings.DEEPSEEK_TIMEOUT_SECONDS)


def _error_detail(response):
    try:
        payload = response.json()
    except ValueError:
        return (response.text or "")[:300]
    error = payload.get("error") if isinstance(payload, dict) else None
    if isinstance(error, dict):
        return str(error.get("message") or error)[:300]
    return str(payload)[:300]


# 官方 Files API 的 purpose 取值：user_data / text_recognition / rich_layout_recognition。
# 文档类（PDF、Word、PowerPoint）必须用后两者，否则返回 400。
_DOCUMENT_MIME_TYPES = {
    "application/pdf",
    "application/msword",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/vnd.ms-powerpoint",
    "application/vnd.openxmlformats-officedocument.presentationml.presentation",
}


def upload_purpose(mime_type):
    if (mime_type or "").lower() in _DOCUMENT_MIME_TYPES:
        return settings.DEEPSEEK_DOCUMENT_PURPOSE
    # 图片、纯文本、表格（XLS/XLSX）与电子书使用 user_data。
    return "user_data"


def upload_file(*, filename, content, mime_type="application/octet-stream"):
    """上传文件到 DeepSeek Files API，返回服务商文件 ID 与到期时间。

    必须显式设置 expires_after：官方规定不传即永久保留，与我们的隐私承诺不符。
    multipart 中 purpose 必须排在 file 之前（requests 会先编码 data 再编码 files）。
    """
    _ensure_configured()
    purpose = upload_purpose(mime_type)
    # 官方允许 3600–2592000 秒；越界会直接 400，这里再兜一次。
    ttl = min(2592000, max(3600, int(settings.DEEPSEEK_FILE_TTL_SECONDS)))
    data = {
        "purpose": purpose,
        "expires_after[anchor]": "created_at",
        "expires_after[seconds]": str(ttl),
    }
    try:
        response = requests.post(
            _url("/files"),
            headers=_headers(),
            data=data,
            files={"file": (filename, content, mime_type)},
            timeout=_timeout(),
        )
    except requests.RequestException as exc:
        raise DeepSeekUnavailable() from exc
    if response.status_code >= 400:
        logger.warning("DeepSeek file upload failed: %s %s", response.status_code, _error_detail(response))
        raise DeepSeekUnavailable(f"AI 文件处理失败：{_error_detail(response)}")
    try:
        payload = response.json()
        file_id = payload["id"]
    except (ValueError, KeyError, TypeError) as exc:
        raise DeepSeekUnavailable("AI 文件处理返回异常。") from exc
    expires_at = payload.get("expires_at")
    return {"id": str(file_id), "expires_at": expires_at, "purpose": purpose}


def recognize_document_text(*, filename, content, mime_type, timeout_seconds):
    """Call the standalone OCR API and return its page-oriented JSON result.

    This intentionally does not use Files API: the caller sends the selected
    multipart upload directly for recognition and handles the transient text
    in memory.
    """
    _ensure_configured()
    timeout_seconds = max(1, float(timeout_seconds))
    connect_timeout = min(float(settings.DEEPSEEK_CONNECT_TIMEOUT_SECONDS), timeout_seconds / 3)
    # Keep each streamed read short so repeated OCR keep-alive newlines cannot
    # extend the total request indefinitely past the monotonic deadline.
    read_timeout = min(5, max(1, timeout_seconds - connect_timeout))
    deadline = time.monotonic() + timeout_seconds
    response = None
    try:
        response = requests.post(
            _url("/v1/tools/ocr"),
            headers=_headers(),
            data={"purpose": "text_recognition"},
            files={"file": (filename, BytesIO(content), mime_type)},
            stream=True,
            timeout=(connect_timeout, read_timeout),
        )
        if response.status_code >= 400:
            logger.warning("DeepSeek OCR failed with HTTP status %s", response.status_code)
            raise DeepSeekUnavailable("合同文字识别暂时不可用，请手工填写或稍后重试。")

        response_body = bytearray()
        max_response_bytes = settings.DEEPSEEK_CONTRACT_MAX_TEXT_CHARS * 6 + 1_000_000
        for chunk in response.iter_content(chunk_size=1024):
            if time.monotonic() > deadline:
                raise DeepSeekUnavailable("合同文字识别超时，请手工填写或稍后重试。")
            if chunk:
                response_body.extend(chunk)
                if len(response_body) > max_response_bytes:
                    raise DeepSeekUnavailable("合同识别结果超出处理范围，请手工填写或稍后重试。")
        if time.monotonic() > deadline:
            raise DeepSeekUnavailable("合同文字识别超时，请手工填写或稍后重试。")
        payload = json.loads(response_body.decode("utf-8"))
    except DeepSeekUnavailable:
        raise
    except (requests.RequestException, UnicodeDecodeError, ValueError, TypeError) as exc:
        raise DeepSeekUnavailable("合同文字识别暂时不可用，请手工填写或稍后重试。") from exc
    finally:
        if response is not None:
            response.close()

    if not isinstance(payload, dict) or "error" in payload:
        raise DeepSeekUnavailable("合同文字识别暂时不可用，请手工填写或稍后重试。")
    return payload


def complete_json_chat(messages, *, model, max_tokens=512, timeout_seconds=15):
    """Request a JSON-mode completion for a bounded, explicit extraction task."""
    _ensure_configured()
    timeout_seconds = max(1, float(timeout_seconds))
    connect_timeout = min(float(settings.DEEPSEEK_CONNECT_TIMEOUT_SECONDS), timeout_seconds / 3)
    read_timeout = max(1, timeout_seconds - connect_timeout)
    payload = {
        "model": model,
        "messages": messages,
        "stream": False,
        "max_tokens": max_tokens,
        "temperature": 0,
        "response_format": {"type": "json_object"},
    }
    try:
        response = requests.post(
            _url("/chat/completions"),
            headers=_headers({"Content-Type": "application/json"}),
            json=payload,
            timeout=(connect_timeout, read_timeout),
        )
    except requests.RequestException as exc:
        raise DeepSeekUnavailable("合同字段抽取暂时不可用，请手工填写或稍后重试。") from exc
    try:
        if response.status_code >= 400:
            logger.warning("DeepSeek contract field extraction failed with HTTP status %s", response.status_code)
            raise DeepSeekUnavailable("合同字段抽取暂时不可用，请手工填写或稍后重试。")
        try:
            result = response.json()
            content = result["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise DeepSeekUnavailable("合同字段抽取返回内容异常，请手工填写或稍后重试。") from exc
    finally:
        response.close()
    if not isinstance(content, str) or not content.strip():
        raise DeepSeekUnavailable("合同字段抽取未返回有效内容，请手工填写或稍后重试。")
    return content.strip()


def delete_file(file_id):
    """尽力删除服务商侧文件；失败只记录日志。"""
    if not file_id or not is_configured():
        return False
    try:
        response = requests.delete(_url(f"/files/{file_id}"), headers=_headers(), timeout=_timeout())
    except requests.RequestException:
        logger.info("DeepSeek file delete failed for %s", file_id)
        return False
    return response.status_code < 400


def stream_chat(messages, *, model=None, max_tokens=None, temperature=None):
    """流式调用 /chat/completions，逐段产出回答文本。

    引用 Files API 文件块时必须使用支持文件的模型（deepseek-flash）。
    """
    _ensure_configured()
    payload = {"model": model or settings.DEEPSEEK_CHAT_MODEL, "messages": messages, "stream": True}
    if max_tokens is not None:
        payload["max_tokens"] = max_tokens
    if temperature is not None:
        payload["temperature"] = temperature
    try:
        response = requests.post(
            _url("/chat/completions"),
            headers=_headers({"Content-Type": "application/json", "Accept": "text/event-stream"}),
            json=payload,
            stream=True,
            timeout=_timeout(),
        )
    except requests.RequestException as exc:
        raise DeepSeekUnavailable() from exc
    if response.status_code >= 400:
        detail = _error_detail(response)
        logger.warning("DeepSeek chat failed: %s %s", response.status_code, detail)
        if response.status_code in (400, 404, 409, 422) and "file" in str(detail).lower():
            raise DeepSeekFileRejected(detail or None)
        raise DeepSeekUnavailable(detail if response.status_code >= 500 else None)
    try:
        for raw_line in response.iter_lines(decode_unicode=False):
            if not raw_line:
                continue
            line = raw_line.decode("utf-8", errors="ignore").strip()
            if not line.startswith("data:"):
                continue
            data = line[5:].strip()
            if data == "[DONE]":
                break
            try:
                chunk = json.loads(data)
            except ValueError:
                continue
            for choice in chunk.get("choices") or []:
                delta = choice.get("delta") or {}
                piece = delta.get("content")
                if piece:
                    yield piece
    except requests.RequestException as exc:
        raise DeepSeekUnavailable() from exc
    finally:
        response.close()


def complete_chat(messages, *, max_tokens=64, temperature=0.2):
    """非流式调用，用于标题生成等短文本场景。"""
    _ensure_configured()
    payload = {
        "model": settings.DEEPSEEK_TITLE_MODEL,
        "messages": messages,
        "stream": False,
        "max_tokens": max_tokens,
        "temperature": temperature,
    }
    last_error = None
    for attempt in range(settings.DEEPSEEK_MAX_RETRIES + 1):
        try:
            response = requests.post(
                _url("/chat/completions"),
                headers=_headers({"Content-Type": "application/json"}),
                json=payload,
                timeout=_timeout(),
            )
        except requests.RequestException as exc:
            last_error = exc
            continue
        if response.status_code >= 400:
            logger.warning("DeepSeek completion failed: %s %s", response.status_code, _error_detail(response))
            last_error = DeepSeekUnavailable(_error_detail(response))
            if response.status_code >= 500 and attempt < settings.DEEPSEEK_MAX_RETRIES:
                continue
            raise last_error
        try:
            payload_json = response.json()
            return (payload_json["choices"][0]["message"]["content"] or "").strip()
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise DeepSeekUnavailable("AI 返回内容异常。") from exc
    raise DeepSeekUnavailable() from last_error
