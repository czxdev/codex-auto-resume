from __future__ import annotations

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from codex_relay.reporting import inspect_thread
from codex_relay.threads import get_thread, list_threads, rollout_metrics
from codex_relay.util import RelayError

from tests.helpers import make_paths, write_rollout, write_state_db


class ThreadTests(unittest.TestCase):
    def setUp(self) -> None:
        self.paths = make_paths(Path(self.enterContext(TemporaryDirectory())))
        self.rollout = self.paths.codex_home / "sessions" / "rollout-test.jsonl"
        write_rollout(self.rollout)
        write_state_db(
            self.paths,
            [
                {
                    "id": "thread-1",
                    "rollout_path": str(self.rollout),
                    "title": "Thread One",
                    "updated_at": 1700000000,
                }
            ],
        )

    def test_list_and_get_thread(self) -> None:
        threads = list_threads(self.paths)
        self.assertEqual(len(threads), 1)
        self.assertEqual(threads[0].id, "thread-1")
        self.assertEqual(get_thread(self.paths, "thread-1").title, "Thread One")

    def test_rollout_metrics(self) -> None:
        metrics = rollout_metrics(self.rollout)
        self.assertEqual(metrics.reasoning_items, 1)
        self.assertEqual(metrics.reasoning_encrypted_items, 1)
        self.assertEqual(metrics.reasoning_encrypted_bytes, 1000)
        self.assertEqual(len(metrics.compactions), 1)
        self.assertEqual(len(metrics.turns), 2)
        first, second = metrics.turns
        self.assertEqual(first.first_cached, 9000)
        self.assertEqual(second.first_cached, 0)
        self.assertEqual(second.last_cached, 21000)
        self.assertAlmostEqual(second.first_cache_ratio, 0.0)
        self.assertGreater(second.last_cache_ratio, 95.0)
        totals = metrics.as_dict()["totals"]
        self.assertEqual(totals["requests"], 3)
        self.assertEqual(totals["input_tokens"], 52000)
        self.assertEqual(totals["cached_input_tokens"], 30000)
        self.assertEqual(totals["output_tokens"], 350)
        self.assertEqual(totals["reasoning_output_tokens"], 55)
        self.assertEqual(totals["total_tokens"], 52350)
        self.assertGreater(totals["cache_ratio"], 50)

    def test_missing_rollout_is_reported(self) -> None:
        with self.assertRaises(RelayError):
            rollout_metrics(self.paths.codex_home / "missing.jsonl")

    def test_inspect_can_report_missing_rollout_without_raising(self) -> None:
        self.rollout.unlink()
        report = inspect_thread(self.paths, "thread-1", allow_missing_rollout=True)
        self.assertFalse(report["available"])
        self.assertIn("rollout 文件不存在", report["reason"])
        self.assertIsNone(report["metrics"])


if __name__ == "__main__":
    unittest.main()
