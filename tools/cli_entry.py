"""PyInstaller entry point for the bundled Codex Auto Resume backend."""

from codex_relay.cli import main


if __name__ == "__main__":
    raise SystemExit(main())
