from __future__ import annotations

import os
import sys
from pathlib import Path


def set_linux_autostart(enabled: bool) -> None:
    if sys.platform == "win32":
        return
    autostart_dir = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "autostart"
    desktop_file = autostart_dir / "seasons-desktop.desktop"

    if not enabled:
        if desktop_file.exists():
            desktop_file.unlink(missing_ok=True)
        return

    autostart_dir.mkdir(parents=True, exist_ok=True)
    if getattr(sys, "frozen", False):
        exec_cmd = f'"{sys.executable}"'
    else:
        exec_cmd = f'"{sys.executable}" -m seasons_desktop.main'

    content = (
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Name=Seasons Desktop\n"
        "Comment=Living weather-synced seasons desktop overlay\n"
        f"Exec={exec_cmd}\n"
        "Terminal=false\n"
        "X-GNOME-Autostart-enabled=true\n"
    )
    desktop_file.write_text(content, encoding="utf-8")
