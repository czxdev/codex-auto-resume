"""One local WebView request per process. No server or arbitrary shell commands."""
from __future__ import annotations

import contextlib
import io
import json
import sys
import uuid

from . import __version__, cli
from .config import load_config, save_config
from .util import RelayError
from .i18n import Translator


def invoke(op, argv, lang):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        if argv[0] == "guard":
            code = cli.main(["--lang", lang, *argv])
        else:
            code = cli.main(["--lang", lang, argv[0], "--json", *argv[1:]])
    if code:
        raise RelayError(err.getvalue().strip() or f"{op} ({code})")
    return json.loads(out.getvalue())


def dispatch(data):
    op = data["op"]
    lang = data.get("lang", "zh-Hans")
    def call(*args):
        return invoke(op, list(args), lang)

    if op == "boot":
        return {"dict": {lang: Translator(lang).messages for lang in ("zh-Hans", "zh-Hant", "ja", "en")},
                "version": __version__,
                "prefs": load_config().get("windows_ui", {})}
    if op in ("guard", "guard-progress", "guard-queue"):
        from .guard_cli import GuardQueue, default_state_dir
        queue = GuardQueue(default_state_dir())
        if op == "guard-queue":
            if data.get("confirmed") is not True:
                raise RelayError("Unconfirmed queue action")
            try:
                return queue.change(data["action"], data["previous"], data.get("index"), data.get("target"))
            except ValueError as exc:
                raise RelayError(Translator(lang).external(exc)) from exc
        snapshot = call("guard", "gui-snapshot") if op == "guard" else {"monitors": call("guard", "status")}
        return dict(snapshot, queue=queue.read())
    if op == "guard-check":
        return call("guard", "--host", data["host"], "check", str(uuid.UUID(data["thread"])))
    if op == "guard-status":
        return call("guard", "status")
    if op == "guard-settings":
        from desktop_guard import settings
        from .guard_cli import default_state_dir
        return settings.write(default_state_dir() / "settings.json", data["settings"])
    if op == "prefs":
        config = load_config()
        config["windows_ui"] = {key: data[key] for key in ("lang", "theme")}
        config["windows_ui"]["numbers"] = data.get("numbers", "full")
        save_config(config)
        return config["windows_ui"]
    if op == "sessions":
        result = call("sessions", "--limit", "0")
        if sys.platform.startswith("linux"):
            # WebKitGTK sizes the native popup from the longest option.
            for thread in result["threads"]:
                title = " ".join(thread["title"].split())
                thread["title"] = title if len(title) <= 128 else title[:125].rstrip() + "..."
        return result
    if op == "inspect":
        return call("inspect", "--", str(uuid.UUID(data["thread"])))
    if data.get("confirmed") is True:
        thread = str(uuid.UUID(data["thread"])) if data.get("thread") else "none"
        if op in ("guard-start", "guard-stop") and thread != "none":
            if op == "guard-stop":
                return call("guard", "--host", data["host"], "stop", thread)
            manual = data.get("interruptedIdentity")
            return call("guard", "--host", data["host"], "background", thread,
                        *(["--resume-interrupted", manual] if manual else []))
    raise RelayError("Unknown or unconfirmed action")


def main():
    try:
        result = {"value": dispatch(json.loads(sys.stdin.buffer.read()))}
    except (Exception, SystemExit) as exc:
        result = {"error": str(exc)}
    sys.stdout.buffer.write(json.dumps(result, allow_nan=False).encode("utf-8"))


if __name__ == "__main__":
    main()
