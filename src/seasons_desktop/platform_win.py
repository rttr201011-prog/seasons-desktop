from __future__ import annotations

import ctypes
import sys
from pathlib import Path

if sys.platform == "win32":
    import winreg

    user32 = ctypes.windll.user32
    GWL_EXSTYLE = -20
    WS_EX_LAYERED = 0x00080000
    WS_EX_TRANSPARENT = 0x00000020
    WS_EX_TOOLWINDOW = 0x00000080
    WS_EX_NOACTIVATE = 0x08000000
    HWND_BOTTOM = 1
    SWP_NOSIZE = 0x0001
    SWP_NOMOVE = 0x0002
    SWP_NOACTIVATE = 0x0010


def make_click_through(hwnd: int) -> None:
    if sys.platform != "win32" or not hwnd:
        return
    try:
        style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        style |= WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE
        user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style)
    except Exception:
        pass


def send_to_bottom(hwnd: int) -> None:
    """Keep the overlay behind all normal application windows (on the desktop level)."""
    if sys.platform != "win32" or not hwnd:
        return
    try:
        user32.SetWindowPos(hwnd, HWND_BOTTOM, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)
    except Exception:
        pass


def attach_to_desktop_wallpaper_layer(hwnd: int) -> bool:
    """Attach a window behind desktop icons via Windows WorkerW (Wallpaper Engine technique)."""
    if sys.platform != "win32" or not hwnd:
        return False
    try:
        progman = user32.FindWindowW("Progman", None)
        if not progman:
            return False

        result = ctypes.c_ulong(0)
        user32.SendMessageTimeoutW(progman, 0x052C, 0, 0, 0, 1000, ctypes.byref(result))

        workerw_holder = [0]
        WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

        def enum_cb(top_hwnd, _lparam):
            shell_view = user32.FindWindowExW(top_hwnd, 0, "SHELLDLL_DefView", None)
            if shell_view:
                workerw = user32.FindWindowExW(0, top_hwnd, "WorkerW", None)
                if workerw:
                    workerw_holder[0] = workerw
            return True

        user32.EnumWindows(WNDENUMPROC(enum_cb), 0)
        target = workerw_holder[0]
        if target:
            user32.SetParent(hwnd, target)
            return True
    except Exception:
        pass
    return False


def set_windows_autostart(enabled: bool, app_name: str = "SeasonsDesktop") -> None:
    if sys.platform != "win32":
        return
    key_path = r"Software\Microsoft\Windows\CurrentVersion\Run"
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_SET_VALUE) as key:
            if enabled:
                if getattr(sys, "frozen", False):
                    cmd = f'"{sys.executable}"'
                else:
                    cmd = f'"{sys.executable}" -m seasons_desktop.main'
                winreg.SetValueEx(key, app_name, 0, winreg.REG_SZ, cmd)
            else:
                try:
                    winreg.DeleteValue(key, app_name)
                except FileNotFoundError:
                    pass
    except Exception:
        pass
