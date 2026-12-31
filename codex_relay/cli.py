from __future__ import annotations

import argparse
import json
import os
import sys
from typing import List, Optional

from . import __version__
from .i18n import Translator, resolve_language
from .reporting import inspect_thread
from .store import default_paths
from .threads import list_threads
from .util import RelayError, ensure_tls_certificates


def _configure_stdio() -> None:
    """Use UTF-8 and consistent newline handling on Windows/Linux terminals."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError, OSError):
            pass


def _extract_lang(argv: List[str]) -> Optional[str]:
    value = None
    for index, arg in enumerate(argv):
        if arg == "--": break
        if arg == "--lang" and index + 1 < len(argv):
            value = argv[index + 1]
        elif arg.startswith("--lang="):
            value = arg.split("=", 1)[1]
    return value


def _guard_argv(args_list: List[str]) -> Optional[List[str]]:
    """Extract subcommand arguments when invoking `guard` (with optional `--lang`)."""
    index = 0
    while index < len(args_list):
        arg = args_list[index]
        if arg == "--lang" and index + 1 < len(args_list):
            index += 2
            continue
        if arg.startswith("--lang="):
            index += 1
            continue
        if arg in ("guard", "auto-resume"):
            tail: List[str] = []
            pos = index + 1
            while pos < len(args_list):
                item = args_list[pos]
                if item == "--lang" and pos + 1 < len(args_list):
                    pos += 2
                    continue
                if item.startswith("--lang="):
                    pos += 1
                    continue
                tail.append(item)
                pos += 1
            return tail
        break
    return None


def _main(argv: Optional[List[str]] = None) -> int:
    _configure_stdio()
    ensure_tls_certificates()
    args_list = list(sys.argv[1:] if argv is None else argv)
    explicit_lang = _extract_lang(args_list)
    language = resolve_language(explicit_lang)
    tr = Translator(language)
    guard_args = _guard_argv(args_list)
    if guard_args is not None:
        from .guard_cli import main as guard_main
        previous_lang = os.environ.get("CODEX_RELAY_LANG")
        if explicit_lang:
            os.environ["CODEX_RELAY_LANG"] = language
        try:
            guard_main(guard_args)
            return 0
        except (RuntimeError, ValueError, OSError) as exc:
            print(f"codex-auto-resume: {tr.external(str(exc))}", file=sys.stderr)
            return 1
        finally:
            if explicit_lang:
                if previous_lang is None:
                    os.environ.pop("CODEX_RELAY_LANG", None)
                else:
                    os.environ["CODEX_RELAY_LANG"] = previous_lang
    parser = argparse.ArgumentParser(prog="codex-auto-resume", description="Codex Auto Resume")
    parser.add_argument("--version", action="version", version="%(prog)s " + __version__)
    parser.add_argument("--lang")
    commands = parser.add_subparsers(dest="command")
    commands.add_parser("auto-resume", help=tr.t("自动续跑"))
    sessions = commands.add_parser("sessions", help=tr.t("会话"))
    sessions.add_argument("--limit", type=int, default=20)
    sessions.add_argument("--search")
    inspect = commands.add_parser("inspect", help=tr.t("会话详情"))
    inspect.add_argument("thread")
    for command in (sessions, inspect):
        command.add_argument("--json", action="store_true")
    args = parser.parse_args(args_list)
    paths = default_paths()
    try:
        if args.command == "sessions":
            rows = list_threads(paths, limit=args.limit, search=args.search) if paths.state_db.exists() else []
            if not args.json:
                for thread in rows:
                    print(thread.id, thread.title)
                return 0
            value = {"threads": [row.as_dict() for row in rows]}
        elif args.command == "inspect":
            value = inspect_thread(paths, args.thread, allow_missing_rollout=True)
        else:
            parser.print_help()
            return 0
        print(json.dumps(value, ensure_ascii=False, indent=None if args.json else 2))
        return 0
    except (RelayError, ValueError, OSError) as exc:
        print(tr.external(str(exc)), file=sys.stderr)
        return 1


def main(argv: Optional[List[str]] = None) -> int:
    import signal
    import threading
    if threading.current_thread() is not threading.main_thread(): return _main(argv)
    previous = signal.getsignal(signal.SIGTERM)
    def cancel(signum, frame): raise KeyboardInterrupt()
    signal.signal(signal.SIGTERM, cancel)
    try: return _main(argv)
    finally: signal.signal(signal.SIGTERM, previous)


if __name__ == "__main__":
    raise SystemExit(main())
