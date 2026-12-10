"""DeepSeek 服务端网关。

约束：
- API Key 只从服务端环境变量读取，绝不下发客户端。
- 只发送调用方显式传入的消息与文件，本模块不查询任何 Pandora 业务数据。
- 文件引用（Files API）是服务商侧临时资源，过期后由调用方从 COS 原件重新上传。
"""
import json
import logging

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


class DeepSeekFileExpired(Exception):
    """服务商侧文件引用已过期或不存在，需要从 COS 原件重新上传。"""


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


def upload_file(*, filename, content, mime_type="application/octet-stream"):
    """把文件上传到 DeepSeek Files API，返回服务商文件 ID。"""
    _ensure_configured()
    try:
        response = requests.post(
            _url("/files"),
            headers=_headers(),
            files={"file": (filename, content, mime_type)},
            data={"purpose": "file-extract"},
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
    return str(file_id)


def fetch_file_text(file_id):
    """读取服务商解析后的文件文本；引用过期时抛出 DeepSeekFileExpired。"""
    _ensure_configured()
    try:
        response = requests.get(_url(f"/files/{file_id}/content"), headers=_headers(), timeout=_timeout())
    except requests.RequestException as exc:
        raise DeepSeekUnavailable() from exc
    if response.status_code in (400, 404, 410):
        raise DeepSeekFileExpired(file_id)
    if response.status_code >= 400:
        logger.warning("DeepSeek file content failed: %s %s", response.status_code, _error_detail(response))
        raise DeepSeekUnavailable(f"AI 文件内容读取失败：{_error_detail(response)}")
    return response.text or ""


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


def stream_chat(messages, *, max_tokens=None, temperature=None):
    """流式调用 /chat/completions，逐段产出回答文本。"""
    _ensure_configured()
    payload = {"model": settings.DEEPSEEK_CHAT_MODEL, "messages": messages, "stream": True}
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
        logger.warning("DeepSeek chat failed: %s %s", response.status_code, _error_detail(response))
        raise DeepSeekUnavailable(_error_detail(response) if response.status_code >= 500 else None)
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
