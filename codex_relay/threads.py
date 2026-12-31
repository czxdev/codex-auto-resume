from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

from .store import RelayPaths
from .util import RelayError, human_bytes, local_time, parse_epoch_maybe_ms, sqlite_uri


@dataclass
class ThreadInfo:
    id: str
    rollout_path: str
    created_at: Optional[int]
    updated_at: Optional[int]
    cwd: str
    title: str
    preview: str
    source: str
    model: Optional[str]
    tokens_used: int
    archived: bool
    git_branch: Optional[str]
    reasoning_effort: Optional[str]
    name: Optional[str]

    @property
    def display_title(self) -> str:
        return self.name or self.title or self.preview or "(未命名会话)"

    @property
    def updated_epoch(self) -> Optional[int]:
        return parse_epoch_maybe_ms(self.updated_at)

    def as_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "rollout_path": self.rollout_path,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "updated_local": local_time(self.updated_epoch),
            "cwd": self.cwd,
            "title": self.display_title,
            "source": self.source,
            "model": self.model,
            "reasoning_effort": self.reasoning_effort,
            "tokens_used": self.tokens_used,
            "archived": self.archived,
            "git_branch": self.git_branch,
        }


@dataclass
class TurnUsage:
    turn_id: str
    first_ts: Optional[str] = None
    last_ts: Optional[str] = None
    requests: int = 0
    first_input: int = 0
    first_cached: int = 0
    last_input: int = 0
    last_cached: int = 0
    output_tokens: int = 0
    reasoning_tokens: int = 0
    cached_total: int = 0
    input_total: int = 0

    @property
    def first_cache_ratio(self) -> float:
        return (100.0 * self.first_cached / self.first_input) if self.first_input else 0.0

    @property
    def last_cache_ratio(self) -> float:
        return (100.0 * self.last_cached / self.last_input) if self.last_input else 0.0

    @property
    def total_cache_ratio(self) -> float:
        return (100.0 * self.cached_total / self.input_total) if self.input_total else 0.0

    def as_dict(self) -> Dict[str, Any]:
        return {
            "turn_id": self.turn_id,
            "first_timestamp": self.first_ts,
            "last_timestamp": self.last_ts,
            "requests": self.requests,
            "first_input_tokens": self.first_input,
            "first_cached_tokens": self.first_cached,
            "first_cache_ratio": round(self.first_cache_ratio, 2),
            "last_input_tokens": self.last_input,
            "last_cached_tokens": self.last_cached,
            "last_cache_ratio": round(self.last_cache_ratio, 2),
            "input_tokens_total": self.input_total,
            "cached_tokens_total": self.cached_total,
            "total_cache_ratio": round(self.total_cache_ratio, 2),
            "output_tokens": self.output_tokens,
            "reasoning_output_tokens": self.reasoning_tokens,
        }


@dataclass
class CompactionInfo:
    timestamp: Optional[str]
    window_number: Optional[int]
    item_count: int
    item_types: Dict[str, int]
    serialized_bytes: int
    has_encrypted_reasoning: bool
    has_compaction_item: bool
    summary_chars: int

    def as_dict(self) -> Dict[str, Any]:
        return {
            "timestamp": self.timestamp,
            "window_number": self.window_number,
            "item_count": self.item_count,
            "item_types": self.item_types,
            "serialized_bytes": self.serialized_bytes,
            "has_encrypted_reasoning": self.has_encrypted_reasoning,
            "has_compaction_item": self.has_compaction_item,
            "summary_chars": self.summary_chars,
        }


@dataclass
class RolloutMetrics:
    path: str
    size_bytes: int
    session_id: Optional[str] = None
    created_at: Optional[str] = None
    model_provider: Optional[str] = None
    record_types: Dict[str, int] = field(default_factory=dict)
    response_item_types: Dict[str, int] = field(default_factory=dict)
    reasoning_items: int = 0
    reasoning_encrypted_items: int = 0
    reasoning_encrypted_bytes: int = 0
    compactions: List[CompactionInfo] = field(default_factory=list)
    turns: List[TurnUsage] = field(default_factory=list)
    malformed_lines: int = 0

    def totals(self) -> Dict[str, Any]:
        input_tokens = sum(turn.input_total for turn in self.turns)
        cached_tokens = sum(turn.cached_total for turn in self.turns)
        output_tokens = sum(turn.output_tokens for turn in self.turns)
        reasoning_tokens = sum(turn.reasoning_tokens for turn in self.turns)
        requests = sum(turn.requests for turn in self.turns)
        return {
            "turns": len(self.turns),
            "requests": requests,
            "input_tokens": input_tokens,
            "cached_input_tokens": cached_tokens,
            "output_tokens": output_tokens,
            "reasoning_output_tokens": reasoning_tokens,
            "total_tokens": input_tokens + output_tokens,
            "cache_ratio": round(100.0 * cached_tokens / input_tokens, 2) if input_tokens else 0.0,
        }

    def as_dict(self) -> Dict[str, Any]:
        return {
            "path": self.path,
            "size_bytes": self.size_bytes,
            "size_human": human_bytes(self.size_bytes),
            "session_id": self.session_id,
            "created_at": self.created_at,
            "model_provider": self.model_provider,
            "record_types": self.record_types,
            "response_item_types": self.response_item_types,
            "reasoning_items": self.reasoning_items,
            "reasoning_encrypted_items": self.reasoning_encrypted_items,
            "reasoning_encrypted_bytes": self.reasoning_encrypted_bytes,
            "compactions": [c.as_dict() for c in self.compactions],
            "turns": [t.as_dict() for t in self.turns],
            "totals": self.totals(),
            "malformed_lines": self.malformed_lines,
        }


def _connect_readonly(path: Path) -> sqlite3.Connection:
    if not path.exists():
        raise RelayError(f"数据库不存在：{path}")
    uri = sqlite_uri(path)
    connection = sqlite3.connect(uri, uri=True, timeout=10)
    connection.row_factory = sqlite3.Row
    return connection


def _table_columns(connection: sqlite3.Connection, table: str) -> set:
    try:
        rows = connection.execute(f"PRAGMA table_info({table})").fetchall()
    except sqlite3.DatabaseError:
        return set()
    return {str(row[1]) for row in rows}


def list_threads(
    paths: RelayPaths,
    *,
    limit: int = 20,
    cwd: Optional[str] = None,
    search: Optional[str] = None,
    include_archived: bool = False,
) -> List[ThreadInfo]:
    connection = _connect_readonly(paths.state_db)
    try:
        columns = _table_columns(connection, "threads")
        if not columns:
            raise RelayError("state 数据库缺少 threads 表")
        select = [
            "id",
            "rollout_path",
            "created_at",
            "updated_at",
            "cwd",
            "title",
            "preview" if "preview" in columns else "'' AS preview",
            "source",
            "model" if "model" in columns else "NULL AS model",
            "tokens_used",
            "archived",
            "git_branch" if "git_branch" in columns else "NULL AS git_branch",
            "reasoning_effort" if "reasoning_effort" in columns else "NULL AS reasoning_effort",
            "name" if "name" in columns else "NULL AS name",
        ]
        sql = f"SELECT {', '.join(select)} FROM threads WHERE 1=1"
        params: List[Any] = []
        if not include_archived:
            sql += " AND archived = 0"
        if cwd:
            sql += " AND cwd = ?"
            params.append(cwd)
        if search:
            searchable = [name for name in ("title", "preview", "name") if name in columns]
            sql += " AND (" + " OR ".join(name + " LIKE ?" for name in searchable) + ")"
            params.extend([f"%{search}%"] * len(searchable))
        sql += " ORDER BY updated_at DESC"
        if limit > 0:
            sql += " LIMIT ?"
            params.append(limit)
        rows = connection.execute(sql, params).fetchall()
        return [
            ThreadInfo(
                id=str(row["id"]),
                rollout_path=str(row["rollout_path"]),
                created_at=row["created_at"],
                updated_at=row["updated_at"],
                cwd=str(row["cwd"] or ""),
                title=str(row["title"] or ""),
                preview=str(row["preview"] or ""),
                source=str(row["source"] or ""),
                model=row["model"],
                tokens_used=int(row["tokens_used"] or 0),
                archived=bool(row["archived"]),
                git_branch=row["git_branch"],
                reasoning_effort=row["reasoning_effort"],
                name=row["name"],
            )
            for row in rows
        ]
    finally:
        connection.close()


def get_thread(paths: RelayPaths, thread_id: str) -> Optional[ThreadInfo]:
    connection = _connect_readonly(paths.state_db)
    try:
        columns = _table_columns(connection, "threads")
        if not columns:
            return None
        row = connection.execute("SELECT * FROM threads WHERE id = ?", (thread_id,)).fetchone()
        if row is None:
            return None
        keys = set(row.keys())
        return ThreadInfo(
            id=str(row["id"]),
            rollout_path=str(row["rollout_path"]),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            cwd=str(row["cwd"] or ""),
            title=str(row["title"] or ""),
            preview=str(row["preview"] or "") if "preview" in keys else "",
            source=str(row["source"] or ""),
            model=row["model"] if "model" in keys else None,
            tokens_used=int(row["tokens_used"] or 0),
            archived=bool(row["archived"]),
            git_branch=row["git_branch"] if "git_branch" in keys else None,
            reasoning_effort=row["reasoning_effort"] if "reasoning_effort" in keys else None,
            name=row["name"] if "name" in keys else None,
        )
    finally:
        connection.close()


def rollout_path_for(paths: RelayPaths, thread: ThreadInfo) -> Path:
    path = Path(thread.rollout_path)
    if not path.is_absolute():
        path = paths.codex_home / path
    if path.suffix == ".jsonl" and not path.exists():
        compressed = path.with_suffix(".jsonl.zst")
        if compressed.is_file():
            return compressed
    return path


def _read_lines(path: Path) -> Iterable[str]:
    if path.suffix == ".zst":
        try:
            from compression import zstd
        except ImportError as exc:
            raise RelayError("Reading .zst sessions requires Python 3.14 or the packaged desktop app") from exc
        try:
            with zstd.open(path, "rt", encoding="utf-8", errors="replace") as handle:
                yield from handle
        except (zstd.ZstdError, EOFError, OSError) as exc:
            raise RelayError(f"Cannot read compressed rollout {path.name}: {exc}") from exc
        return
    with path.open("r", encoding="utf-8", errors="replace") as handle:
        for line in handle:
            yield line


def rollout_metrics(path: Path, *, max_turns: Optional[int] = None) -> RolloutMetrics:
    if not path.exists():
        raise RelayError(f"rollout 文件不存在：{path}")
    metrics = RolloutMetrics(path=str(path), size_bytes=path.stat().st_size)
    turns: Dict[str, TurnUsage] = {}
    turn_order: List[str] = []
    for line in _read_lines(path):
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except ValueError:
            metrics.malformed_lines += 1
            continue
        if not isinstance(record, dict):
            metrics.malformed_lines += 1
            continue
        rtype = str(record.get("type") or "")
        metrics.record_types[rtype] = metrics.record_types.get(rtype, 0) + 1
        payload = record.get("payload")
        if not isinstance(payload, dict):
            continue
        if rtype == "session_meta":
            metrics.session_id = payload.get("id") or payload.get("session_id")
            metrics.created_at = payload.get("timestamp")
            metrics.model_provider = payload.get("model_provider")
        elif rtype == "response_item":
            item_type = str(payload.get("type") or "")
            metrics.response_item_types[item_type] = metrics.response_item_types.get(item_type, 0) + 1
            if item_type == "reasoning":
                metrics.reasoning_items += 1
                encrypted = payload.get("encrypted_content")
                if isinstance(encrypted, str) and encrypted:
                    metrics.reasoning_encrypted_items += 1
                    metrics.reasoning_encrypted_bytes += len(encrypted.encode("utf-8"))
        elif rtype == "compacted":
            history = payload.get("replacement_history")
            if not isinstance(history, list):
                history = []
            item_types: Dict[str, int] = {}
            has_reasoning = False
            has_compaction = False
            for item in history:
                if not isinstance(item, dict):
                    continue
                item_type = str(item.get("type") or "unknown")
                item_types[item_type] = item_types.get(item_type, 0) + 1
                if item_type == "reasoning" and item.get("encrypted_content"):
                    has_reasoning = True
                if item_type in ("compaction", "context_compaction"):
                    has_compaction = True
            summary = payload.get("message")
            metrics.compactions.append(
                CompactionInfo(
                    timestamp=record.get("timestamp"),
                    window_number=payload.get("window_number"),
                    item_count=len(history),
                    item_types=item_types,
                    serialized_bytes=len(json.dumps(history, ensure_ascii=False).encode("utf-8")),
                    has_encrypted_reasoning=has_reasoning,
                    has_compaction_item=has_compaction,
                    summary_chars=len(summary) if isinstance(summary, str) else 0,
                )
            )
        elif rtype == "token_usage_record":
            turn_id = str(payload.get("turn_id") or payload.get("root_turn_id") or "unknown")
            usage = payload.get("usage") if isinstance(payload.get("usage"), dict) else {}
            if turn_id not in turns:
                turns[turn_id] = TurnUsage(turn_id=turn_id)
                turn_order.append(turn_id)
            turn = turns[turn_id]
            turn.requests += 1
            timestamp = record.get("timestamp")
            if turn.first_ts is None:
                turn.first_ts = timestamp
            turn.last_ts = timestamp
            input_tokens = int(usage.get("input_tokens") or 0)
            cached_tokens = int(usage.get("cached_input_tokens") or 0)
            turn.input_total += input_tokens
            turn.cached_total += cached_tokens
            turn.output_tokens += int(usage.get("output_tokens") or 0)
            turn.reasoning_tokens += int(usage.get("reasoning_output_tokens") or 0)
            if turn.requests == 1:
                turn.first_input = input_tokens
                turn.first_cached = cached_tokens
            turn.last_input = input_tokens
            turn.last_cached = cached_tokens
    metrics.turns = [turns[tid] for tid in turn_order]
    if max_turns is not None:
        metrics.turns = metrics.turns[-max_turns:]
    return metrics
