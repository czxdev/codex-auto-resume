from __future__ import annotations

import base64
import json
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from .util import RelayError


OPENAI_AUTH_CLAIM = "https://api.openai.com/auth"


def _b64url_decode(segment: str) -> bytes:
    padding = "=" * (-len(segment) % 4)
    try:
        return base64.urlsafe_b64decode(segment + padding)
    except Exception as exc:  # noqa: BLE001 - user-facing parse error
        raise RelayError("无法解析 JWT 载荷：base64 解码失败") from exc


def decode_jwt_payload(token: Optional[str]) -> Dict[str, Any]:
    if not token or not isinstance(token, str):
        return {}
    parts = token.split(".")
    if len(parts) < 2:
        return {}
    try:
        payload = json.loads(_b64url_decode(parts[1]).decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def _auth_claims(payload: Dict[str, Any]) -> Dict[str, Any]:
    claims = payload.get(OPENAI_AUTH_CLAIM)
    return claims if isinstance(claims, dict) else {}


def _first_nonempty(*values: Any) -> Optional[str]:
    for value in values:
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def extract_identity(auth: Dict[str, Any]) -> Dict[str, Any]:
    tokens = auth.get("tokens") if isinstance(auth.get("tokens"), dict) else {}
    access = decode_jwt_payload(tokens.get("access_token"))
    id_token = decode_jwt_payload(tokens.get("id_token"))
    access_auth = _auth_claims(access)
    id_auth = _auth_claims(id_token)
    account_id = _first_nonempty(
        id_auth.get("chatgpt_account_id"),
        access_auth.get("chatgpt_account_id"),
        tokens.get("account_id"),
    )
    access_exp = None
    if isinstance(access.get("exp"), (int, float)):
        try:
            access_exp = datetime.fromtimestamp(float(access["exp"]), tz=timezone.utc)
        except (OverflowError, OSError, ValueError):
            access_exp = None

    return {
        "account_id": account_id,
        "access_expired": bool(access_exp and access_exp.timestamp() <= datetime.now(tz=timezone.utc).timestamp()),
    }
