from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from .config import relay_codex_home


@dataclass
class RelayPaths:
    relay_home: Path
    codex_home: Path

    def __post_init__(self):
        self.codex_home = relay_codex_home(self.codex_home)
        if any(part.casefold() == ".codex-api" for part in self.relay_home.resolve().parts):
            self.relay_home = Path.home() / ".codex-relay"

    @property
    def state_db(self) -> Path:
        return self.codex_home / "state_5.sqlite"


def default_paths() -> RelayPaths:
    codex_home = relay_codex_home()
    relay_home = Path(
        os.environ.get("CODEX_RELAY_HOME", str(Path.home() / ".codex-relay"))
    ).expanduser()
    return RelayPaths(relay_home=relay_home, codex_home=codex_home)
