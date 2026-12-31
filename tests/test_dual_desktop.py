import contextlib
import io
import json
import os
import tempfile
import unittest
from argparse import Namespace
from pathlib import Path
from unittest.mock import patch

from codex_relay import codex_env
from codex_relay.util import RelayError, redact
from codex_relay.guard_cli import backend_command, child_environment, default_state_dir
from desktop_guard import settings
from codex_relay.windows_bridge import dispatch
from tests.helpers import make_paths, write_state_db


class DesktopRegressionTests(unittest.TestCase):
    def setUp(self):
        self.paths = make_paths(Path(self.enterContext(tempfile.TemporaryDirectory())))
        self.enterContext(patch.dict(os.environ, CODEX_HOME=str(self.paths.codex_home),
                                     CODEX_RELAY_HOME=str(self.paths.relay_home), CODEX_RELAY_TEST_MODE="1"))

    def test_packaged_process_family_and_independent_cli(self):
        commands = [
            '"C:/Program Files/WindowsApps/OpenAI.Codex_1_x64__test/app/Codex.exe"',
            '"C:/Program Files/WindowsApps/OpenAI.Codex_1_x64__test/app/Codex.exe" --type=renderer',
            'C:/Local/OpenAI/Codex/bin/hash/codex.exe app-server --listen stdio://',
            'C:/Tools/codex.exe app-server',
        ]
        data = [{"ProcessId": i+1, "ParentProcessId": parent, "CommandLine": cmd}
                for i, (parent, cmd) in enumerate(zip([0, 1, 1, 0], commands))]
        with patch("shutil.which", return_value="powershell.exe"), patch("subprocess.run", return_value=Namespace(stdout=json.dumps(data))):
            roles = [p.role for p in codex_env._windows_process_table()]
        self.assertEqual(roles, ["desktop-main", "desktop-helper", "desktop-app-server", "cli-app-server"])

    def test_linux_session_labels_fit_native_popup(self):
        from codex_relay.threads import list_threads
        title = "会话\n" + "x" * 41545
        write_state_db(self.paths, [dict(id="long", title=title, rollout_path="a.jsonl"),
                                    dict(id="short", title="y" * 128, rollout_path="b.jsonl")])
        with patch("sys.platform", "linux"):
            labels = {t["id"]: t["title"] for t in dispatch(dict(op="sessions"))["threads"]}
        self.assertEqual(labels["long"], "会话 " + "x" * 122 + "...")
        self.assertEqual(labels["short"], "y" * 128)
        self.assertEqual(next(t.title for t in list_threads(self.paths) if t.id == "long"), title)

    def test_bridge_rejects_removed_commands(self):
        for op in ("switch", "auto", "add", "capture", "list", "export", "label", "avatar", "settings"):
            with self.subTest(op=op), self.assertRaises(RelayError):
                dispatch(dict(op=op, confirmed=True))

    def test_preferences(self):
        dispatch(dict(op="prefs", lang="ja", theme="light"))
        boot = dispatch(dict(op="boot"))
        self.assertNotIn("auto", boot)
        self.assertEqual(boot["dict"]["en"]["自动续跑"], "Auto Resume")
        self.assertEqual(boot["prefs"]["lang"], "ja")
        self.assertEqual(boot["dict"]["en"]["设置"], "Settings")

    @unittest.skipUnless(__import__("sys").version_info >= (3, 14), "stdlib zstd")
    def test_rollout_metrics_survive_compression_and_detect_corruption(self):
        from compression import zstd
        from tests.helpers import write_rollout
        from codex_relay.reporting import inspect_thread
        file = self.paths.codex_home / "demo.jsonl"
        write_state_db(self.paths, [dict(id="thread", rollout_path=str(file))])
        write_rollout(file)
        old = inspect_thread(self.paths, "thread")["metrics"]
        packed = file.with_suffix(".jsonl.zst")
        packed.write_bytes(zstd.compress(file.read_bytes()))
        file.unlink()
        new = inspect_thread(self.paths, "thread")["metrics"]
        self.assertEqual(new["totals"], old["totals"])
        self.assertEqual(new["turns"], old["turns"])
        packed.write_bytes(b"broken")
        with self.assertRaises(RelayError):
            inspect_thread(self.paths, "thread")

    def test_resume_settings_and_confirmation(self):
        from tests.guard.fixture import THREAD
        config = dict(threshold=4, resumeRemaining=9, interval=2.5, continuation="继续测试")
        self.assertEqual(dispatch(dict(op="guard-settings", settings=config)), config)
        self.assertEqual(dispatch(dict(op="guard-status")), [])
        with self.assertRaisesRegex(RelayError, "The queue has changed"):
            dispatch(dict(op="guard-queue", lang="en", confirmed=True, action="start", previous={}))
        with patch("codex_relay.windows_bridge.invoke", return_value={}) as invoke:
            dispatch(dict(op="guard-start", host="local", thread=THREAD, confirmed=True,
                          interruptedIdentity="selected"))
            self.assertEqual(invoke.call_args.args[1][-4:],
                             ["background", THREAD, "--resume-interrupted", "selected"])
        with self.assertRaises(RelayError):
            dispatch(dict(op="guard-start", host="local", thread=THREAD))

    def test_guard_uses_same_frozen_entrypoint_and_fresh_runtime(self):
        with patch('sys.frozen', True, create=True), patch('codex_relay.guard_cli.ENTRY', Path('/fixture/codex-auto-resume')):
            self.assertEqual(backend_command(), [str(Path('/fixture/codex-auto-resume')), 'guard'])
            self.assertEqual(child_environment()['PYINSTALLER_RESET_ENVIRONMENT'], '1')

    def test_guard_isolates_state_and_accepts_long_prompt_and_unbounded_interval(self):
        with patch.dict(os.environ, {'CODEX_RELAY_HOME':'/fixture/relay'}, clear=True):
            self.assertEqual(default_state_dir(), Path('/fixture/relay/guard'))
        self.assertEqual(settings.validate({'interval': 0.25, 'continuation':'x'*5000})['interval'], 0.25)
        self.assertEqual(settings.validate({'interval': 9999})['interval'], 9999)

    def test_embedded_credentials_redacted_in_diagnostics(self):
        self.assertNotIn('abcdefgh.ijklmnop.qrstuvwx', redact('failure abcdefgh.ijklmnop.qrstuvwx tail'))
        self.assertNotIn('private-token', redact('HTTP Authorization: Bearer private-token'))

    def test_empty_sessions_do_not_create_local_files(self):
        self.assertEqual(dispatch({"op": "sessions"}), {"threads": []})
        self.assertFalse(self.paths.relay_home.exists())
        self.assertFalse(self.paths.codex_home.exists())

    def test_resume_status_is_read_only(self):
        from codex_relay.cli import main
        with contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(main(["auto-resume", "status"]), 0)
        self.assertEqual(json.loads(output.getvalue()), [])
        self.assertFalse(self.paths.relay_home.exists())

    def test_only_session_and_resume_commands_are_available(self):
        from codex_relay.cli import main
        for command in ("add", "switch", "list", "auto", "import", "export", "capture", "label", "remove", "sync"):
            with self.subTest(command=command), contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as error:
                main([command])
            self.assertEqual(error.exception.code, 2)
        self.assertFalse(self.paths.relay_home.exists())
