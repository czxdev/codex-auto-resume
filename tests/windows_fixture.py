"""Synthetic data for an isolated CI window only."""
import os
import time
from compression import zstd
from pathlib import Path

from codex_relay.guard_queue import GuardQueue
from codex_relay.store import RelayPaths
from tests.helpers import write_rollout, write_state_db


def seed():
    if os.environ.get("CODEX_RELAY_TEST_MODE") != "1":
        raise RuntimeError("Requires test mode")
    paths = RelayPaths(Path(os.environ["CODEX_RELAY_HOME"]), Path(os.environ["CODEX_HOME"]))
    for root in (paths.relay_home, paths.codex_home):
        root.mkdir(parents=True, exist_ok=False)
    queue = GuardQueue(paths.relay_home / "guard")
    queue.change("queue", queue.read())
    for i in range(2):
        queue.join(["local", f"11111111-1111-4111-8111-11111111111{i}"])
    rollout = paths.codex_home / "example.jsonl"
    write_rollout(rollout)
    rollout.with_suffix(".jsonl.zst").write_bytes(zstd.compress(rollout.read_bytes()))
    rollout.unlink()
    write_state_db(paths, [dict(id=f"11111111-1111-4111-8111-11111111111{i}", rollout_path=str(rollout),
                                title=title, cwd="C:/Workspace/Studio",
                                updated_at=int(time.time())-3600*i)
                           for i, title in enumerate(["Design system", "Desktop integration", "Review tests", "Cache metrics"])])


if __name__ == "__main__":
    seed()
