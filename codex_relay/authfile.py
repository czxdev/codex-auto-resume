from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict

from .jwt import extract_identity
from .util import RelayError, read_bytes


def read_auth(path: Path) -> Dict[str, Any]:
    try:
        raw = read_bytes(path)
    except FileNotFoundError as exc:
        raise RelayError(f"找不到认证文件：{path}") from exc
    except OSError as exc:
        raise RelayError(f"无法读取认证文件：{path}（{exc}）") from exc
    try:
        value = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as exc:
        raise RelayError(f"认证文件不是有效 JSON：{path}") from exc
    if not isinstance(value, dict):
        raise RelayError(f"认证文件结构异常：{path}")
    return value


def validate_auth(auth: Dict[str, Any]) -> Dict[str, Any]:
    if not isinstance(auth, dict):
        raise RelayError("认证数据必须是 JSON 对象")
    mode = auth.get("auth_mode")
    tokens = auth.get("tokens")
    if not isinstance(tokens, dict):
        raise RelayError("请先登录 Codex")
    for key in ("access_token", "id_token"):
        if not isinstance(tokens.get(key), str) or not tokens[key].strip():
            raise RelayError(f"认证文件缺少 {key}")
    if mode not in (None, "chatgpt", "chatgptAuthTokens"):
        raise RelayError(f"不支持的认证模式：{mode}")
    identity = extract_identity(auth)
    if not identity.get("account_id"):
        raise RelayError("无法从 JWT 中解析 chatgpt_account_id，认证文件可能不完整")
    return identity
