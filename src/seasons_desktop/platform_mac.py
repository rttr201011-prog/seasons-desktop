from __future__ import annotations

import plistlib
import sys
from pathlib import Path


def set_macos_autostart(enabled: bool) -> None:
    if sys.platform != "darwin":
        return
    agents_dir = Path.home() / "Library" / "LaunchAgents"
    plist_path = agents_dir / "com.seasonsdesktop.app.plist"

    if not enabled:
        plist_path.unlink(missing_ok=True)
        return

    agents_dir.mkdir(parents=True, exist_ok=True)
    args = [sys.executable] if getattr(sys, "frozen", False) else [sys.executable, "-m", "seasons_desktop.main"]
    data = {
        "Label": "com.seasonsdesktop.app",
        "ProgramArguments": args,
        "RunAtLoad": True,
        "KeepAlive": False,
    }
    with plist_path.open("wb") as fp:
        plistlib.dump(data, fp)
