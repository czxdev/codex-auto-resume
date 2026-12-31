"""Compatibility/setuptools entry point for older pip/setuptools versions.

The canonical metadata lives in pyproject.toml. This file keeps `pip wheel .`
and `pip install .` reproducible on Python/pip combinations that do not apply
PEP 621 metadata when building a wheel.
"""
from pathlib import Path
from setuptools import setup

setup(
    name="codex-auto-resume",
    version="0.6.2",
    description="Pause Codex tasks when quota runs low and resume them when it resets.",
    long_description=(Path(__file__).resolve().parent / "README.md").read_text(encoding="utf-8"),
    long_description_content_type="text/markdown",
    license="MIT",
    packages=["codex_relay", "desktop_guard"],
    package_data={"codex_relay": ["resources/*.lproj/*.strings"]},
    python_requires=">=3.9",
    entry_points={
        "console_scripts": [
            "codex-auto-resume=codex_relay.cli:main",
        ],
    },
)
