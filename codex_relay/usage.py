from __future__ import annotations

import json
import math
import urllib.error
import urllib.request
from typing import Any, Dict, Optional

from .authfile import validate_auth
from .i18n import Translator
from .util import RelayError, redact


def _is_finite_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _window_from_http(value: Any) -> Optional[Dict[str, Any]]:
    if not isinstance(value, dict):
        return None
    seconds = value.get("limit_window_seconds")
    minutes = None
    if _is_finite_number(seconds):
        minutes = int(seconds // 60)
    return {
        "used_percent": value.get("used_percent"),
        "window_minutes": minutes,
        "resets_at": value.get("reset_at"),
    }


def fetch_usage_http(
    auth: Dict[str, Any],
    *,
    timeout: float = 15.0,
    translator: Optional[Translator] = None,
) -> Dict[str, Any]:
    """Read live usage without refreshing or mutating OAuth credentials.

    This is the only safe path for the account currently owned by a running
    Codex app-server: a second process refreshing the same rotating refresh
    token would invalidate the live process.
    """
    tr = translator or Translator()
    identity = validate_auth(auth)
    access_token = auth["tokens"]["access_token"]
    if identity.get("access_expired"):
        raise RelayError(tr.t("请重新登录 Codex"))
    request = urllib.request.Request(
        "https://chatgpt.com/backend-api/wham/usage",
        headers={
            "Authorization": f"Bearer {access_token}",
            "chatgpt-account-id": str(identity.get("account_id")),
            "User-Agent": "codex-auto-resume/0.1",
            "Accept": "application/json",
        },
        method="GET",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        body = str(redact(exc.read().decode("utf-8", errors="replace")))[:500]
        if exc.code == 401:
            raise RelayError(tr.t("请重新登录 Codex")) from exc
        raise RelayError(tr.t("用量接口 HTTP {code}：{body}", code=exc.code, body=body)) from exc
    except Exception as exc:  # noqa: BLE001 - network diagnostics
        raise RelayError(tr.t("用量接口请求失败：{error}", error=redact(str(exc)))) from exc
    try:
        data = json.loads(raw)
    except ValueError as exc:
        raise RelayError(tr.t("用量接口返回了非 JSON 数据")) from exc
    if not isinstance(data, dict):
        raise RelayError(tr.t("用量接口返回结构异常"))
    response_account = data.get("account_id")
    if response_account and response_account != identity.get("account_id"):
        raise RelayError(
            tr.t(
                "用量接口返回的 account_id 与当前凭据不一致，已拒绝使用该结果：{expected} -> {actual}",
                expected=identity.get("account_id"),
                actual=response_account,
            )
        )
    rate_limit = data.get("rate_limit") if isinstance(data.get("rate_limit"), dict) else {}
    spend_control = data.get("spend_control") if isinstance(data.get("spend_control"), dict) else None
    return {
        "primary": _window_from_http(rate_limit.get("primary_window")),
        "secondary": _window_from_http(rate_limit.get("secondary_window")),
        "rate_limit_reached_type": data.get("rate_limit_reached_type"),
        "spend_control": spend_control,
        "ordinary_usage_allowed": rate_limit.get("allowed"),
        "rate_limits_raw": {
            "allowed": rate_limit.get("allowed"),
            "limit_reached": rate_limit.get("limit_reached"),
            "primary_window": rate_limit.get("primary_window"),
            "secondary_window": rate_limit.get("secondary_window"),
        },
    }
