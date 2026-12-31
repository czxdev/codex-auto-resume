from __future__ import annotations

from typing import Any, Dict

from .store import RelayPaths
from .threads import get_thread, rollout_metrics, rollout_path_for
from .util import RelayError


def inspect_thread(paths: RelayPaths, thread_id: str, *, allow_missing_rollout: bool = False) -> Dict[str, Any]:
    thread = get_thread(paths, thread_id)
    if not thread:
        raise RelayError(f"找不到会话：{thread_id}")
    path = rollout_path_for(paths, thread)
    if allow_missing_rollout and not path.exists():
        return {
            "thread": thread.as_dict(),
            "metrics": None,
            "available": False,
            "reason": f"rollout 文件不存在：{path}",
        }
    metrics = rollout_metrics(path)
    return {
        "thread": thread.as_dict(),
        "metrics": metrics.as_dict(),
        "available": True,
    }
