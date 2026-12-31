from __future__ import annotations

import base64
import contextlib
import hashlib
import io
import json
import os
import signal
import socket
import stat
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from codex_relay import codex_env, guard_cli, threads
from desktop_guard.desktop import Desktop
from desktop_guard.policy import quota as guard_quota
from desktop_guard.remote import RemoteReadOnlyServer
from desktop_guard.rpc import ReadOnlyServer
from tests.helpers import make_auth


THREAD = "11111111-1111-4111-8111-111111111111"
REMOTE_HOST = "remote-ssh-discovered:example"
REMOTE_DESCRIPTOR = {
    "id": REMOTE_HOST,
    "name": "example",
    "target": "example",
    "alias": True,
    "port": None,
    "identity": None,
}


class GuardHttpAndEnvTests(unittest.TestCase):
    """P0-1: Local Guard prefers read-only HTTP when desktop runs; ReadOnlyServer strips env."""

    def test_guard_read_quota_prefers_http_when_desktop_running(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            auth = make_auth("acct-guard", "guard@example.com")
            (home / "auth.json").write_text(json.dumps(auth))
            future = int(time.time()) + 3600
            http_usage = {
                "checked_at": "2026-11-22T00:00:00Z",
                "source": "http",
                "primary": {"used_percent": 25, "window_minutes": 300, "resets_at": future},
                "secondary": {"used_percent": 40, "window_minutes": 10080, "resets_at": future + 1000},
                "rate_limit_reached_type": None,
                "ordinary_usage_allowed": True,
                "spend_control": None,
                "rate_limits_raw": {"allowed": True, "limit_reached": False},
            }
            args = SimpleNamespace(host="local", home=home, app=Path("/synthetic"), limit_id="codex")
            with patch.object(guard_cli, "_local_desktop_running", return_value=True), \
                 patch("codex_relay.usage.fetch_usage_http", return_value=http_usage) as http_call, \
                 patch.object(guard_cli, "server", side_effect=AssertionError("ReadOnlyServer must not be spawned")):
                raw = guard_cli.read_quota(args)
            http_call.assert_called_once()
            parsed = guard_quota(raw, time.time(), threshold=5, resume_remaining=10, limit_id="codex")
            self.assertTrue(parsed.known)
            self.assertFalse(parsed.low)
            self.assertTrue(parsed.ready)
            self.assertEqual(parsed.windows[0]["remaining"], 75)

    def test_guard_http_adapter_propagates_limit_reached_and_spend_control(self) -> None:
        future = int(time.time()) + 3600
        reached_raw = guard_cli._http_usage_to_rate_limits({
            "primary": {"used_percent": 10, "window_minutes": 300, "resets_at": future},
            "ordinary_usage_allowed": False,
        })
        q = guard_quota(reached_raw, time.time())
        self.assertTrue(q.known)
        self.assertFalse(q.ready)

        spend_raw = guard_cli._http_usage_to_rate_limits({
            "primary": {"used_percent": 10, "window_minutes": 300, "resets_at": future},
            "spend_control": {"reached": True},
        })
        q_spend = guard_quota(spend_raw, time.time())
        self.assertFalse(q_spend.known)

    def test_guard_read_quota_falls_back_when_desktop_stopped_or_custom_bucket(self) -> None:
        fake_result = {"rateLimits": {"primary": {"usedPercent": 10, "resetsAt": int(time.time()) + 300, "windowDurationMins": 300}}}

        class FakeReader:
            def bounded(self, _budget):
                return contextlib.nullcontext()
            def __enter__(self):
                return self
            def __exit__(self, *args):
                pass
            def query(self, method):
                assert method == "account/rateLimits/read"
                return fake_result

        # Case 1: desktop not running
        args = SimpleNamespace(host="local", home=Path("/synthetic"), app=Path("/synthetic"), limit_id="codex")
        with patch.object(guard_cli, "_local_desktop_running", return_value=False), \
             patch.object(guard_cli, "server", return_value=FakeReader()) as srv:
            self.assertEqual(guard_cli.read_quota(args), fake_result)
            srv.assert_called_once()

        # Case 2: desktop running, but explicit non-codex limit_id
        args_other = SimpleNamespace(host="local", home=Path("/synthetic"), app=Path("/synthetic"), limit_id="custom-bucket")
        with patch.object(guard_cli, "_local_desktop_running", return_value=True), \
             patch.object(guard_cli, "server", return_value=FakeReader()) as srv:
            self.assertEqual(guard_cli.read_quota(args_other), fake_result)
            srv.assert_called_once()

    def test_host_snapshot_local_uses_http_for_quota_when_desktop_running(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            future = int(time.time()) + 3600
            http_rpc_result = {
                "rateLimitsByLimitId": {
                    "codex": {
                        "primary": {"usedPercent": 20, "resetsAt": future, "windowDurationMins": 300}
                    }
                }
            }

            class FakeLocalReader:
                def bounded(self, _budget):
                    return contextlib.nullcontext()
                def __enter__(self):
                    return self
                def __exit__(self, *args):
                    pass
                def query(self, method, params=None):
                    if method == "account/rateLimits/read":
                        raise AssertionError("host_snapshot must not call account/rateLimits/read via RPC when desktop runs")
                    return {"data": [{"id": THREAD, "name": "Chat", "cwd": "/tmp"}]}

            args = SimpleNamespace(home=home, app=Path("/synthetic"))
            with patch.object(guard_cli, "binary_for", return_value=Path("/synthetic/codex")), \
                 patch.object(guard_cli, "ReadOnlyServer", return_value=FakeLocalReader()), \
                 patch.object(guard_cli, "_local_desktop_running", return_value=True), \
                 patch.object(guard_cli, "_read_local_quota_http", return_value=http_rpc_result) as http_q:
                snap = guard_cli.host_snapshot(args, {"id": "local", "name": "本机"})
            http_q.assert_called_once()
            self.assertTrue(snap["connected"])
            self.assertTrue(snap["quotaKnown"])
            self.assertEqual(snap["windows"][0]["remaining"], 80)

    def test_readonly_server_strips_openai_env_vars(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            binary = Path(tmp) / "fake-codex"
            binary.write_text(
                f"#!{sys.executable}\n"
                "import json, os, sys\n"
                "for line in sys.stdin:\n"
                "    msg = json.loads(line)\n"
                "    if 'id' not in msg: continue\n"
                "    if msg['method'] == 'initialize':\n"
                "        print(json.dumps({'id': msg['id'], 'result': {}}), flush=True)\n"
                "    else:\n"
                "        leaked = {k: os.environ.get(k) for k in ('OPENAI_API_KEY', 'CODEX_ACCESS_TOKEN', 'CODEX_API_KEY', 'OPENAI_BASE_URL') if k in os.environ}\n"
                "        print(json.dumps({'id': msg['id'], 'result': {'leaked': leaked, 'codex_home': os.environ.get('CODEX_HOME')}}), flush=True)\n",
                encoding="utf-8",
            )
            binary.chmod(0o700)
            injected = {
                "OPENAI_API_KEY": "sk-secret12345678",
                "CODEX_ACCESS_TOKEN": "tok-secret",
                "CODEX_API_KEY": "sk-codex12345678",
                "OPENAI_BASE_URL": "https://evil.example/v1",
            }
            with patch.dict(os.environ, injected, clear=False):
                with ReadOnlyServer(binary, tmp, timeout=5) as rpc:
                    result = rpc.query("thread/read")
            self.assertEqual(result["leaked"], {})
            self.assertEqual(result["codex_home"], tmp)


class RoleClassificationTests(unittest.TestCase):
    """P0-2: _role_for_command recognizes Contents/Resources/codex and paths with spaces."""

    def test_embedded_resources_codex_and_spaces(self) -> None:
        cases = [
            ("/Applications/ChatGPT.app/Contents/Resources/codex app-server --stdio", "desktop-app-server"),
            ("/Applications/ChatGPT.app/Contents/Resources/codex --version", "desktop-codex"),
            ("/Applications/Codex.app/Contents/Resources/codex app-server", "desktop-app-server"),
            ("/Applications/Codex.app/Contents/Resources/codex", "desktop-codex"),
            ("/Users/John Doe/Applications/ChatGPT.app/Contents/MacOS/ChatGPT --background", "desktop-main"),
            ("/Users/John Doe/Applications/Codex.app/Contents/MacOS/Codex", "desktop-main"),
            ("/Applications/Codex 2.app/Contents/MacOS/Codex --flag", "desktop-main"),
            ("/Users/John Doe/Applications/ChatGPT.app/Contents/Resources/codex app-server", "desktop-app-server"),
            ("/Users/John Doe/Applications/Codex.app/Contents/Resources/codex app-server", "desktop-app-server"),
            ("/Users/John Doe/Applications/ChatGPT.app/Contents/Resources/codex-cli/CodexCLI.app/Contents/MacOS/codex app-server", "desktop-app-server"),
            ("/Users/John Doe/Applications/Codex 2.app/Contents/Resources/codex-code-mode-host", "helper"),
            ("/Applications/ChatGPT 2.app/Contents/Frameworks/ChatGPT Helper", "other"),
            ('"/Users/John Doe/bin/codex" app-server --listen stdio://', "cli-app-server"),
            ("/Applications/ChatGPT.app/Contents/Resources/codex app-server daemon start", "daemon"),
        ]
        for command, expected in cases:
            with self.subTest(command=command):
                self.assertEqual(codex_env._role_for_command(command), expected)


class InstallerSmokeTests(unittest.TestCase):
    """P0-4: install.sh copies desktop_guard/ excluding __pycache__ and installed CLI runs guard."""

    def test_install_sh_isolated_smoke(self) -> None:
        if sys.platform == "win32":
            self.skipTest("POSIX installer smoke test")
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as tmp:
            share = Path(tmp) / "share"
            bin_dir = Path(tmp) / "bin"
            relay_home = Path(tmp) / "relay"
            codex_home = Path(tmp) / "codex"
            codex_home.mkdir()
            # Stage a complete release package: install.sh requires the
            # bundled runtime and GUI binary, so point runtime at the
            # test interpreter and add dummy GUI binaries.
            stage = Path(tmp) / "package"
            for name in ("codex_relay", "desktop_guard", "i18n"):
                shutil.copytree(root / name, stage / name,
                                ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
            shutil.copy2(root / "install.sh", stage / "install.sh")
            runtime = stage / "runtime" / "bin"
            runtime.mkdir(parents=True)
            os.symlink(sys.executable, runtime / "python3.14")
            for gui in ("codex-relay-gui", "codex-auto-resume-gui"):
                gui_path = stage / gui
                gui_path.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
                gui_path.chmod(0o755)
            env = dict(
                os.environ,
                CODEX_RELAY_SHARE=str(share),
                CODEX_RELAY_BIN_DIR=str(bin_dir),
            )
            env.pop("CODEX_RELAY_PYTHON", None)
            install = subprocess.run(
                ["/bin/sh", str(stage / "install.sh")],
                env=env,
                capture_output=True,
                text=True,
                timeout=30,
            )
            self.assertEqual(install.returncode, 0, install.stderr + install.stdout)
            self.assertTrue((share / "codex_relay" / "__init__.py").is_file())
            self.assertTrue((share / "desktop_guard" / "__init__.py").is_file())
            self.assertEqual(list(share.rglob("__pycache__")), [])

            run_env = {
                "PATH": "/usr/bin:/bin",
                "HOME": tmp,
                "CODEX_RELAY_HOME": str(relay_home),
                "CODEX_HOME": str(codex_home),
                "CODEX_RELAY_TEST_MODE": "1",
            }
            # Run from /tmp with no PYTHONPATH so imports MUST come from installed $SHARE.
            ver = subprocess.run(
                [str(bin_dir / "codex-auto-resume"), "--version"],
                cwd=tmp,
                env=run_env,
                capture_output=True,
                text=True,
                timeout=15,
            )
            self.assertEqual(ver.returncode, 0, ver.stderr + ver.stdout)
            guard_status = subprocess.run(
                [str(bin_dir / "codex-auto-resume"), "--lang", "en", "guard", "status"],
                cwd=tmp,
                env=run_env,
                capture_output=True,
                text=True,
                timeout=15,
            )
            self.assertEqual(guard_status.returncode, 0, guard_status.stderr + guard_status.stdout)
            self.assertEqual(json.loads(guard_status.stdout), [])
            self.assertTrue(any(p.name.endswith("-gui") and p.is_file() for p in bin_dir.iterdir()))

    def test_install_sh_rejects_incomplete_package_without_touching_install(self) -> None:
        if sys.platform == "win32":
            self.skipTest("POSIX installer smoke test")
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as tmp:
            share = Path(tmp) / "share"
            bin_dir = Path(tmp) / "bin"
            marker = share / "runtime" / "bin" / "python3.14"
            marker.parent.mkdir(parents=True)
            marker.write_text("existing\n", encoding="utf-8")
            stage = Path(tmp) / "package"
            stage.mkdir()
            shutil.copy2(root / "install.sh", stage / "install.sh")
            env = dict(os.environ, CODEX_RELAY_SHARE=str(share), CODEX_RELAY_BIN_DIR=str(bin_dir))
            env.pop("CODEX_RELAY_PYTHON", None)
            result = subprocess.run(
                ["/bin/sh", str(stage / "install.sh")],
                env=env, capture_output=True, text=True, timeout=30,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(marker.read_text(encoding="utf-8"), "existing\n")


    def test_guard_background_timeout_kills_process_group(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            state_dir = root / "guard"
            args = SimpleNamespace(
                host=REMOTE_HOST,
                thread_id=THREAD,
                app=root / "ChatGPT.app",
                home=root / "codex",
                state_dir=state_dir,
                threshold=5,
                resume_remaining=10,
                interval=10,
                limit_id="codex",
                max_resumes=0,
                requested_at_ns=1,
                continuation="continue",
                startup_timeout=0.15,
            )
            fake_cmd = [sys.executable, "-c", "import time; time.sleep(30)"]
            eligibility = {"kind": "running", "canMonitor": True, "turnId": "t1", "connectionKey": "k1"}
            with patch.object(guard_cli, "backend_command", return_value=fake_cmd[:1]), \
                 patch.object(guard_cli, "subprocess") as mock_sub, \
                 patch.object(guard_cli.os, "killpg") as mock_killpg:
                # Use a real Popen-like mock to verify os.killpg is called with process.pid on timeout
                mock_sub.DEVNULL = subprocess.DEVNULL
                mock_sub.TimeoutExpired = subprocess.TimeoutExpired
                proc = mock_sub.Popen.return_value
                proc.pid = 424242
                proc.poll.return_value = None
                proc.wait.return_value = 0
                with self.assertRaisesRegex(RuntimeError, "后台启动未确认"):
                    guard_cli._background_locked(args, eligibility)
                mock_killpg.assert_called_once_with(424242, signal.SIGTERM)


    def test_desktop_positive_timeout_guard_and_safe_close(self) -> None:
        d = Desktop(Path("/synthetic"))
        with d.bounded(0):
            with self.assertRaises(TimeoutError):
                d._remaining()

        # Socket always closes even if follow(False) raises
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        d.sock = sock
        d.owner = "owner"
        d.thread_id = THREAD
        with patch.object(d, "follow", side_effect=ValueError("boom")):
            d.close()
        self.assertIsNone(d.sock)
        self.assertIsNone(d.owner)
        self.assertEqual(sock.fileno(), -1)

    def test_remote_handshake_handles_latin1_banner_and_pre_http_crlfcrlf(self) -> None:
        seed = b"1" * 16
        key = base64.b64encode(seed).decode()
        accept = base64.b64encode(hashlib.sha1((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest()).decode()
        banner = "欢迎登录 café\r\n\r\n".encode("utf-8")
        response = (
            b"HTTP/1.1 101 Switching Protocols\r\n"
            b"Connection: Upgrade\r\n"
            b"Upgrade: websocket\r\n"
            b"X-Banner: caf\xe9\r\n"
            b"Sec-WebSocket-Accept: " + accept.encode("ascii") + b"\r\n\r\n"
        )
        reader = RemoteReadOnlyServer(REMOTE_DESCRIPTOR)
        reader.buffer = banner + response + b"\x81\x00"
        reader.process = SimpleNamespace(stdin=io.BytesIO())
        with patch("desktop_guard.remote.os.urandom", return_value=seed):
            reader._handshake()
        self.assertEqual(reader.buffer, b"\x81\x00")

    def test_rollout_utf8_byte_counts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            utf8_rollout = Path(tmp) / "utf8.jsonl"
            cjk = "中文内容"  # 4 code points, 12 UTF-8 bytes
            history = [{"type": "message", "text": cjk}]
            records = [
                {"type": "response_item", "payload": {"type": "reasoning", "encrypted_content": cjk}},
                {"type": "compacted", "timestamp": "2026-11-22T00:00:00Z", "payload": {"window_number": 1, "replacement_history": history}},
            ]
            utf8_rollout.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in records) + "\n", encoding="utf-8")
            metrics = threads.rollout_metrics(utf8_rollout)
            self.assertEqual(metrics.reasoning_encrypted_bytes, len(cjk.encode("utf-8")))
            self.assertEqual(metrics.compactions[0].serialized_bytes, len(json.dumps(history, ensure_ascii=False).encode("utf-8")))
