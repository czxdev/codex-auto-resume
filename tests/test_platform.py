from __future__ import annotations

import os
import socket
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from codex_relay import codex_env, util
from codex_relay.util import RelayError


class PlatformTests(unittest.TestCase):
    @unittest.skipUnless(sys.platform.startswith("linux"), "Linux desktop")
    def test_chatgpt_share_starts_daemon_before_chatgpt(self):
        launcher = Path(__file__).resolve().parents[1] / "linux/chatgpt-share"
        with tempfile.TemporaryDirectory() as tmp, socket.socket(socket.AF_UNIX) as server:
            home = Path(tmp)
            cli = home / ".local/bin/codex"
            cli.parent.mkdir(parents=True)
            cli.write_text('#!/bin/sh\necho "$@"\n')
            app = home / "ChatGPT Test"
            app.write_text('#!/bin/sh\necho "$CODEX_APP_SERVER_USE_LOCAL_DAEMON" "$CODEX_APP_SERVER_WS_URL" "$1"\n')
            for path in (cli, app):
                path.chmod(0o755)
            endpoint = home / ".codex/app-server-control/app-server-control.sock"
            endpoint.parent.mkdir(parents=True)
            server.bind(str(endpoint))
            result = subprocess.run([launcher, "test argument"], capture_output=True, text=True, check=True,
                                    env={"HOME": tmp, "CHATGPT_BIN": str(app), "PATH": "/usr/bin:/bin"})
            self.assertEqual(result.stdout.splitlines(),
                             ["app-server daemon start", f"1 ws+unix://localhost{endpoint}:/rpc test argument"])

    @unittest.skipUnless(sys.platform.startswith("linux"), "Linux desktop")
    def test_linux_official_installer_layout_without_desktop(self):
        from codex_relay.guard_cli import default_app
        from codex_relay.windows_bridge import dispatch
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {"HOME": tmp, "PATH": ""}, clear=True):
            root = Path(tmp)
            for custom in (False, True):
                home = root / ("custom-home" if custom else ".codex")
                install = root / ("custom-bin" if custom else ".local/bin")
                if custom:
                    os.environ.update(CODEX_HOME=str(home), CODEX_INSTALL_DIR=str(install))
                bundle = home / "packages/standalone"
                release = bundle / "releases/test"
                release.mkdir(parents=True)
                (bundle / "current").symlink_to(release)
                binary = release / ("codex" if custom else "bin/codex")
                binary.parent.mkdir(exist_ok=True)
                binary.touch(mode=0o755)
                install.mkdir(parents=True)
                link = install / "codex"
                link.symlink_to(bundle / "current" / binary.relative_to(release))
                with patch.object(codex_env, "_desktop_candidates", return_value=[]):
                    self.assertEqual(default_app(), link)
                    self.assertFalse(codex_env.discover_desktop().installed)
                    with self.assertRaises(RelayError), patch("codex_relay.windows_bridge.invoke") as invoke:
                        dispatch(dict(op="switch", confirmed=True, desktop=True, alias="work"))
                    invoke.assert_not_called()
                link.unlink()
                self.assertEqual(default_app().resolve(), binary)

    @unittest.skipUnless(sys.platform.startswith("linux"), "Linux desktop")
    def test_linux_standalone_and_guard(self):
        from codex_relay.guard_cli import binary_for, default_app
        from desktop_guard.desktop import check_version, open_selected_thread, AppError

        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {"HOME": tmp}, clear=True):
            root = Path(tmp)
            bundle = root / ".codex/packages/standalone"
            binary = bundle / "current/bin/codex"
            binary.parent.mkdir(parents=True)
            binary.touch(mode=0o755)
            embedded = root / "chatgpt/resources/codex"
            embedded.parent.mkdir(parents=True)
            embedded.touch(mode=0o755)
            link = root / "codex"
            link.symlink_to(embedded)
            os.environ["PATH"] = tmp
            self.assertEqual(default_app(), binary)
            self.assertEqual(binary_for(bundle), binary)
            self.assertEqual(binary_for(default_app()), binary)
            with self.assertRaises(AppError):
                check_version(link)
            with self.assertRaises(AppError):
                check_version(root / "chatgpt")
            tid = "11111111-1111-4111-8111-111111111111"
            with patch("subprocess.run") as run:
                open_selected_thread(bundle, tid)
            self.assertEqual(run.call_args.args[0], ["xdg-open", "codex://threads/" + tid])
            binary.chmod(0o644)
            self.assertIsNone(util.which_codex())
            other = root / "other/codex"
            other.parent.mkdir()
            other.touch(mode=0o755)
            os.environ["PATH"] += os.pathsep + str(other.parent)
            self.assertEqual(default_app(), other)

    @unittest.skipUnless(sys.platform.startswith("linux"), "Linux desktop")
    def test_linux_desktop_owns_only_its_child_server(self):
        rows = [(10, 1, "/usr/lib/chatgpt/ChatGPT"),
                (11, 10, "/usr/lib/chatgpt/ChatGPT --type=renderer"),
                (12, 10, "/usr/lib/chatgpt/resources/codex app-server"),
                (13, 1, "/usr/lib/chatgpt/resources/codex app-server"),
                (14, 13, "/home/me/.codex/packages/standalone/current/bin/codex-code-mode-host"),
                (15, 13, "/home/me/.local/bin/codex exec-server")]
        listing = "".join(f"{pid} {parent} Mon Dec  7 01:02:03 2026 {cmd}\n" for pid, parent, cmd in rows)
        with patch("subprocess.run", return_value=subprocess.CompletedProcess([], 0, listing)):
            self.assertEqual([p.role for p in codex_env.process_table()],
                             ["desktop-main", "desktop-helper", "desktop-app-server", "cli-app-server", "cli", "cli"])

    def test_process_roles_accept_windows_and_posix_paths(self) -> None:
        self.assertEqual(
            codex_env._role_for_command(r"C:\Program Files\ChatGPT\ChatGPT.exe --background"),
            "desktop-main",
        )
        self.assertEqual(
            codex_env._role_for_command(r"C:\Program Files\Codex\codex.exe app-server --listen stdio://"),
            "cli-app-server",
        )
        self.assertEqual(
            codex_env._role_for_command("/Applications/ChatGPT.app/Contents/Resources/codex-cli/CodexCLI.app/Contents/MacOS/codex app-server"),
            "desktop-app-server",
        )
        self.assertEqual(codex_env._role_for_command("/opt/ChatGPT/ChatGPT --background"), "desktop-main")
        self.assertEqual(codex_env._role_for_command("/home/me/Applications/ChatGPT.AppImage"), "desktop-main")
        self.assertEqual(codex_env._role_for_command("/usr/bin/ssh host"), "other")
        self.assertEqual(
            codex_env._role_for_command("/Applications/ChatGPT.app/Contents/Frameworks/Codex Framework.framework/Versions/1/Codex Helper"),
            "other",
        )
        self.assertEqual(
            codex_env._role_for_command("/Users/me/Applications/Codex Auto Resume.app/Contents/MacOS/Codex"),
            "other",
        )
        # Finder can place a second copy under a numbered bundle name; the
        # space in the path must not make the app binary look like Codex CLI.
        self.assertEqual(
            codex_env._role_for_command(
                "/private/var/folders/x/Codex Auto Resume 2.app/Contents/MacOS/CodexAutoResume"
            ),
            "other",
        )
        self.assertEqual(
            codex_env._role_for_command("/Users/me/.codex/plugins/cache/openai-bundled/chrome/latest/ChatGPT for Chrome chrome-extension://x"),
            "other",
        )

    def test_tls_certificate_fallback_for_frozen_backend(self) -> None:
        with unittest.mock.patch.dict(os.environ, {}, clear=True), unittest.mock.patch.object(
            util.os.path, "isfile", side_effect=lambda value: value == "/etc/ssl/cert.pem"
        ):
            util.ensure_tls_certificates()
            self.assertEqual(os.environ.get("SSL_CERT_FILE"), "/etc/ssl/cert.pem")

    def test_windows_script_shims_are_wrapped_for_createprocess(self) -> None:
        with patch.object(util.sys, "platform", "win32"):
            self.assertEqual(
                util.executable_command([r"C:\\Tools\\codex.cmd", "--version"]),
                ["cmd", "/c", r"C:\\Tools\\codex.cmd", "--version"],
            )

    def test_windows_process_json_is_classified(self) -> None:
        completed = subprocess.CompletedProcess(
            args=[],
            returncode=0,
            stdout=(
                '[{"ProcessId": 10, "ParentProcessId": 1, '
                '"CommandLine": "C:\\\\Apps\\\\ChatGPT.exe --background"}, '
                '{"ProcessId": 11, "ParentProcessId": 1, '
                '"CommandLine": "C:\\\\Tools\\\\codex.exe app-server --listen stdio://"}]'
            ),
            stderr="",
        )
        with patch.object(codex_env.shutil, "which", side_effect=lambda name: "powershell.exe" if name == "powershell.exe" else None), \
             patch.object(codex_env.subprocess, "run", return_value=completed):
            table = codex_env._windows_process_table()
        roles = {item.pid: item.role for item in table}
        self.assertEqual(roles[10], "desktop-main")
        self.assertEqual(roles[11], "cli-app-server")

    def test_windows_tasklist_fallback_detects_desktop_and_cli_writers(self) -> None:
        completed = subprocess.CompletedProcess(
            args=[],
            returncode=0,
            stdout='"ChatGPT.exe","123","Console","1","10 K"\n"codex.exe","124","Console","1","10 K"\n',
            stderr="",
        )
        with patch.object(codex_env.subprocess, "run", return_value=completed):
            table = codex_env._windows_tasklist_processes()
        roles = {item.pid: item.role for item in table}
        self.assertEqual(roles[123], "desktop-main")
        self.assertEqual(roles[124], "cli")

    def test_non_macos_desktop_discovery_accepts_executable(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            executable = Path(directory) / "ChatGPT.exe"
            executable.write_text("", encoding="utf-8")
            with patch.object(codex_env, "IS_MACOS", False), \
                 patch.object(codex_env, "_desktop_candidates", return_value=[executable]):
                info = codex_env.discover_desktop()
            self.assertTrue(info.installed)
            self.assertEqual(info.display_name, "ChatGPT")
            self.assertIsNone(info.bundle_id)

    def test_packaged_localization_matches_desktop_resources(self) -> None:
        root = Path(__file__).resolve().parent.parent
        for language in ("zh-Hans", "zh-Hant", "en", "ja"):
            desktop = root / "desktop" / "Resources" / f"{language}.lproj" / "Localizable.strings"
            packaged = root / "codex_relay" / "resources" / f"{language}.lproj" / "Localizable.strings"
            self.assertTrue(packaged.exists(), packaged)
            self.assertEqual(packaged.read_text(encoding="utf-8"), desktop.read_text(encoding="utf-8"))

    def test_sqlite_uri_is_absolute_and_read_only(self) -> None:
        uri = util.sqlite_uri(Path("relative.sqlite"))
        self.assertTrue(uri.startswith("file://"))
        self.assertTrue(uri.endswith("?mode=ro"))

    def test_android_irrelevant_paths_are_not_platform_constants(self) -> None:
        # Sanity check that path handling is pathlib-based on the current OS.
        self.assertEqual(Path("a") / "b", Path("a/b"))
