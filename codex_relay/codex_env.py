from __future__ import annotations

import csv
import io
import json
import os
import plistlib
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from .util import RelayError, run_capture, version_of


IS_WINDOWS = sys.platform == "win32"
IS_MACOS = sys.platform == "darwin"
IS_LINUX = sys.platform.startswith("linux")


def _desktop_candidates() -> List[Path]:
    if IS_MACOS:
        return [
            Path("/Applications/ChatGPT.app"),
            Path("/Applications/Codex.app"),
            Path.home() / "Applications/ChatGPT.app",
            Path.home() / "Applications/Codex.app",
        ]
    if IS_WINDOWS:
        candidates: List[Path] = []
        # Store packages live under a versioned, non-enumerable WindowsApps folder.
        try:
            result = run_capture(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                "[Console]::OutputEncoding=[Text.UTF8Encoding]::new(); "
                "(Get-AppxPackage -Name OpenAI.Codex | Select-Object -First 1).InstallLocation"], timeout=10)
            location = result.stdout.strip()
            if result.returncode == 0 and location:
                candidates.append(Path(location) / "app" / "Codex.exe")
        except (RelayError, OSError):
            pass
        for env_name in ("LOCALAPPDATA", "PROGRAMFILES", "PROGRAMFILES(X86)"):
            root = os.environ.get(env_name)
            if not root:
                continue
            base = Path(root)
            for name in ("Codex",):
                candidates.extend(
                    [
                        base / "Programs" / name / f"{name}.exe",
                        base / name / f"{name}.exe",
                        base / "Programs" / name / f"{name.lower()}.exe",
                    ]
                )
        # The standalone ChatGPT client and generic CLI are not Codex Desktop.
        return candidates
    return [
        Path("/opt/ChatGPT/ChatGPT"),
        Path("/opt/chatgpt/chatgpt"),
        Path.home() / "Applications" / "ChatGPT.AppImage",
        Path("/usr/bin/chatgpt"),
        Path("/usr/lib/chatgpt/ChatGPT"),
    ]


@dataclass
class DesktopInfo:
    path: Optional[Path]
    bundle_id: Optional[str]
    display_name: Optional[str]
    version: Optional[str]
    embedded_cli: Optional[Path]

    @property
    def installed(self) -> bool:
        return bool(self.path and self.path.exists())

    @property
    def embedded_cli_version(self) -> Optional[str]:
        if not self.embedded_cli or not self.embedded_cli.exists():
            return None
        return version_of(str(self.embedded_cli))


@dataclass
class ProcessInfo:
    pid: int
    ppid: int
    started: Optional[datetime]
    command: str
    role: str

    @property
    def short_command(self) -> str:
        return " ".join(self.command.split())


def discover_desktop() -> DesktopInfo:
    for candidate in _desktop_candidates():
        if IS_MACOS:
            if any(part.casefold() in {"codex api runtime", "codex api.app", ".codex-api"}
                   for part in candidate.resolve().parts):
                continue
            info_plist = candidate / "Contents/Info.plist"
            if not info_plist.exists():
                continue
            try:
                with info_plist.open("rb") as handle:
                    plist = plistlib.load(handle)
            except (OSError, ValueError):
                plist = {}
            bundle_id = plist.get("CFBundleIdentifier")
            if bundle_id != "com.openai.codex":
                continue
            display = plist.get("CFBundleDisplayName") or plist.get("CFBundleName")
            version = plist.get("CFBundleShortVersionString")
            embedded = next((candidate / item for item in (
                "Contents/Resources/codex-cli/CodexCLI.app/Contents/MacOS/codex",
                "Contents/Resources/codex") if (candidate / item).is_file()), None)
            return DesktopInfo(
                path=candidate,
                bundle_id=bundle_id,
                display_name=display,
                version=version,
                embedded_cli=embedded,
            )
        if candidate.exists() and candidate.is_file():
            return DesktopInfo(
                path=candidate,
                bundle_id=None,
                display_name=candidate.stem,
                version=None,
                embedded_cli=None,
            )
    return DesktopInfo(None, None, None, None, None)


def _parse_lstart(value: str) -> Optional[datetime]:
    value = " ".join(value.split())
    for fmt in ("%a %b %d %H:%M:%S %Y", "%a %b %e %H:%M:%S %Y"):
        try:
            return datetime.strptime(value, fmt)
        except ValueError:
            continue
    return None


def _role_for_command(command: str) -> str:
    # Classify by executable name rather than substrings. Commands differ
    # across macOS, Windows and Linux, especially around .exe and path slashes.
    normalized = command.replace("\\", "/").strip() if command else ""
    if normalized.startswith(('"', "'")):
        quote = normalized[0]
        end = normalized.find(quote, 1)
        first = normalized[1:end] if end > 0 else normalized[1:]
    else:
        first = normalized.split(None, 1)[0] if normalized else ""
        first = first.strip("'\"")
    first_lower = first.lower()
    name = Path(first).name.lower()
    lowered = normalized.lower()
    if re.search(r"(?:^|/)(?:codex[ _-]?api(?:\.app|\.exe)?|\.codex-api)(?:/|$|[\s\x22])", lowered):
        return "other"
    # Electron main and renderer processes share the executable name with the CLI.
    if re.match(r'^["\']?[a-z]:/[^"\']*?/(?:windowsapps/openai\.codex_[^/]+/app|programs/codex|program files/codex)/codex\.exe(?:["\']?)(?:\s|$)', lowered) and " app-server" not in lowered:
        return "desktop-helper" if " --type=" in lowered else "desktop-main"
    # Exclude helper processes before matching paths that contain spaces.
    if (
        "/.codex/computer-use/" in lowered
        or "/.codex/plugins/" in lowered
        or "chatgpt for chrome" in lowered
        or "/chatgpt.app/contents/frameworks/" in lowered
        or bool(re.search(r"(?:^|/)(?:chatgpt|codex)[^/]*\.app/contents/frameworks/", lowered))
        or "codex framework.framework" in lowered
        or ("/codex auto resume" in lowered and (".app/" in lowered or "/contents/macos/" in lowered))
        or name.startswith("codexautoresume")
        or "codex helper" in lowered
        or name in ("ssh", "ssh.exe")
    ):
        return "other"
    if first_lower in ("/usr/lib/chatgpt/chatgpt", "/opt/chatgpt/chatgpt", "/usr/bin/chatgpt") or first_lower.endswith("/chatgpt.appimage"):
        return "desktop-helper" if " --type=" in lowered else "desktop-main"
    if (
        "chatgpt.exe" in lowered
        or first == "/Applications/ChatGPT.app/Contents/MacOS/ChatGPT"
        or first_lower.endswith("/macos/chatgpt")
        or bool(re.search(r"(?:^|/)chatgpt[^/]*\.app/contents/macos/chatgpt(?=$|[\s\"'])", lowered))
        or bool(re.search(r"/chatgpt\.appimage(?=$|[\s\"'])", lowered))
    ):
        return "desktop-main"
    if (
        "/applications/codex.app/contents/macos/codex" in lowered
        or bool(re.search(r"(?:^|/)codex(?:\s[^/]*)?\.app/contents/macos/codex(?=$|[\s\"'])", lowered))
    ):
        return "desktop-main"
    is_desktop_embedded_codex = bool(
        re.search(
            r"(?:codexcli\.app/contents/macos/codex|"
            r"(?:chatgpt|codex)[^/]*\.app/contents/resources/codex)(?=$|[\s\"'])",
            lowered,
        )
    )
    if is_desktop_embedded_codex or "codex.exe" in lowered or name in ("codex.exe", "codex"):
        if " app-server daemon" in lowered:
            return "daemon"
        if " app-server" in lowered:
            return "desktop-app-server" if is_desktop_embedded_codex else "cli-app-server"
        if " exec-server" in lowered:
            return "desktop-exec-server"
        return "desktop-codex" if is_desktop_embedded_codex else "cli"
    if (
        name in ("codex-code-mode-host", "codex-code-mode-host.exe")
        or bool(re.search(r"(?:^|/)codex-code-mode-host(?:\.exe)?(?=$|[\s\"'])", lowered))
    ):
        return "helper"
    if re.search(r"(^|/)codex( |$)", first):
        return "cli"
    return "other"


def _windows_process_table() -> List[ProcessInfo]:
    powershell = shutil.which("powershell.exe") or shutil.which("powershell") or shutil.which("pwsh")
    if not powershell:
        return []
    script = (
        "[Console]::OutputEncoding=[Text.UTF8Encoding]::new(); "
        "$OutputEncoding=[Text.UTF8Encoding]::new(); "
        "Get-CimInstance Win32_Process -Filter \"Name LIKE 'codex%.exe'\" | "
        "Select-Object ProcessId,ParentProcessId,CommandLine,@{n='Started';e={$_.CreationDate.ToString('s')}} | "
        "ConvertTo-Json -Compress"
    )
    try:
        result = subprocess.run(
            [powershell, "-NoProfile", "-NonInteractive", "-Command", script],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
            check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.TimeoutExpired):
        return []
    try:
        data = json.loads((result.stdout or "[]").lstrip("\ufeff"))
    except ValueError:
        return []
    if data is None:
        return []
    if isinstance(data, dict):
        data = [data]
    if not isinstance(data, list):
        return []
    processes: List[ProcessInfo] = []
    for item in data:
        if not isinstance(item, dict):
            continue
        command = str(item.get("CommandLine") or "")
        if not command:
            continue
        try:
            pid = int(item.get("ProcessId"))
            ppid = int(item.get("ParentProcessId") or 0)
        except (TypeError, ValueError):
            continue
        role = _role_for_command(command)
        if role == "other":
            continue
        try:
            started = datetime.fromisoformat(item.get("Started") or "")
        except (TypeError, ValueError):
            started = None
        processes.append(ProcessInfo(pid=pid, ppid=ppid, started=started, command=command, role=role))
    return _classify_children(processes)


def _classify_children(processes: List[ProcessInfo]) -> List[ProcessInfo]:
    # Only claim a CLI as embedded when its parent is the desktop application.
    owners = {p.pid for p in processes if p.role in ("desktop-main", "desktop-helper")}
    for proc in processes:
        if proc.ppid in owners and proc.role in ("cli-app-server", "cli"):
            proc.role = "desktop-app-server" if proc.role == "cli-app-server" else "desktop-codex"
    return processes


def _windows_tasklist_processes() -> List[ProcessInfo]:
    """Fallback when PowerShell/CIM is unavailable.

    Tasklist does not expose command lines, but it is enough to detect a
    running ChatGPT desktop process so desktop switches do not start a second
    instance. Command-line based roles remain the primary source.
    """
    try:
        result = subprocess.run(
            ["tasklist", "/FO", "CSV", "/NH"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
            check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.TimeoutExpired):
        return []
    processes: List[ProcessInfo] = []
    for row in csv.reader(io.StringIO(result.stdout or "")):
        if len(row) < 2:
            continue
        image = row[0].strip().lower()
        try:
            pid = int(row[1].strip())
        except ValueError:
            continue
        if image == "chatgpt.exe" and not IS_WINDOWS:
            processes.append(
                ProcessInfo(pid=pid, ppid=0, started=None, command=row[0], role="desktop-main")
            )
        elif image == "codex.exe":
            # Without a command line this could be either the CLI or a desktop
            # app. Mark it as a CLI writer so a switch refuses rather than
            # silently racing an unknown process for auth.json.
            processes.append(
                ProcessInfo(pid=pid, ppid=0, started=None, command=row[0], role="cli")
            )
    return processes


def process_table() -> List[ProcessInfo]:
    if IS_WINDOWS:
        processes = _windows_process_table()
        known_pids = {p.pid for p in processes}
        for proc in _windows_tasklist_processes():
            if proc.pid not in known_pids:
                processes.append(proc)
        return processes
    options = ["-u", str(os.getuid()), "-ww", "-o"] if IS_LINUX else ["-axo"]
    try:
        result = subprocess.run(
            ["ps", *options, "pid=,ppid=,lstart=,command="],
            env=dict(os.environ, LC_ALL="C"),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return []
    processes: List[ProcessInfo] = []
    mac_apps = _desktop_candidates() if IS_MACOS else []
    for line in result.stdout.splitlines():
        line = line.rstrip()
        if not line:
            continue
        parts = line.split(None, 7)
        if len(parts) < 8:
            continue
        pid_s, ppid_s, dow, mon, day, clock, year, command = parts
        try:
            pid = int(pid_s)
            ppid = int(ppid_s)
        except ValueError:
            continue
        started = _parse_lstart(f"{dow} {mon} {day} {clock} {year}")
        if "grep" in command and "codex" not in command:
            continue
        role = _role_for_command(command)
        if IS_MACOS and (role.startswith("desktop") or role == "helper"):
            # Both profiles use an identically signed ChatGPT.app. Only the
            # installed desktop bundle can own processes used by Auto Resume.
            if not command.startswith(tuple(str(path / "Contents") + "/" for path in mac_apps)):
                continue
        if role == "other":
            continue
        processes.append(ProcessInfo(pid=pid, ppid=ppid, started=started, command=command, role=role))
    if IS_LINUX and not IS_MACOS:
        _classify_children(processes)
        owners = {p.pid for p in processes if p.role.startswith("desktop") and p.role != "desktop-exec-server"}
        for proc in processes:
            if proc.role in ("helper", "desktop-exec-server") and proc.ppid not in owners:
                proc.role = "cli"
    return processes


def codex_processes() -> List[ProcessInfo]:
    return [p for p in process_table() if p.role != "other"]


def desktop_main_processes() -> List[ProcessInfo]:
    return [p for p in codex_processes() if p.role == "desktop-main"]


def app_running() -> bool:
    if desktop_main_processes():
        return True
    return _launch_services_registered()


def _launch_services_registered() -> bool:
    if not IS_MACOS:
        return False
    try:
        path = discover_desktop().path
        if not path:
            return False
        result = run_capture(["lsappinfo", "find", f"bundlepath={path}"], timeout=5)
    except RelayError:
        return False
    return result.returncode == 0 and bool(result.stdout.strip())
