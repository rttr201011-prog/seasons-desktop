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


def get_desktop_icon_positions() -> list[tuple[int, int]]:
    """Return exact (x, y) pixel positions of Windows desktop icons via SysListView32."""
    if sys.platform != "win32":
        return []
    try:
        kernel32 = ctypes.windll.kernel32
        shell_view = 0
        progman = user32.FindWindowW("Progman", None)
        if progman:
            shell_view = user32.FindWindowExW(progman, 0, "SHELLDLL_DefView", None)

        if not shell_view:
            WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
            holder = [0]

            def enum_cb(top_hwnd, _lparam):
                sv = user32.FindWindowExW(top_hwnd, 0, "SHELLDLL_DefView", None)
                if sv:
                    holder[0] = sv
                    return False
                return True

            user32.EnumWindows(WNDENUMPROC(enum_cb), 0)
            shell_view = holder[0]

        if not shell_view:
            return []

        listview = user32.FindWindowExW(shell_view, 0, "SysListView32", "FolderView")
        if not listview:
            listview = user32.FindWindowExW(shell_view, 0, "SysListView32", None)
        if not listview:
            return []

        LVM_GETITEMCOUNT = 0x1004
        LVM_GETITEMPOSITION = 0x1010
        count = user32.SendMessageW(listview, LVM_GETITEMCOUNT, 0, 0)
        if count <= 0:
            return []

        pid = ctypes.c_ulong(0)
        user32.GetWindowThreadProcessId(listview, ctypes.byref(pid))
        if not pid.value:
            return []

        PROCESS_VM = 0x0038  # VM_OPERATION | VM_READ | VM_WRITE
        kernel32.OpenProcess.restype = ctypes.c_void_p
        kernel32.VirtualAllocEx.restype = ctypes.c_void_p
        kernel32.VirtualAllocEx.argtypes = [
            ctypes.c_void_p,
            ctypes.c_void_p,
            ctypes.c_size_t,
            ctypes.c_ulong,
            ctypes.c_ulong,
        ]
        kernel32.ReadProcessMemory.argtypes = [
            ctypes.c_void_p,
            ctypes.c_void_p,
            ctypes.c_void_p,
            ctypes.c_size_t,
            ctypes.POINTER(ctypes.c_size_t),
        ]
        kernel32.VirtualFreeEx.argtypes = [
            ctypes.c_void_p,
            ctypes.c_void_p,
            ctypes.c_size_t,
            ctypes.c_ulong,
        ]
        kernel32.CloseHandle.argtypes = [ctypes.c_void_p]

        h_proc = kernel32.OpenProcess(PROCESS_VM, False, pid.value)
        if not h_proc:
            return []

        class POINT(ctypes.Structure):
            _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

        remote_pt = kernel32.VirtualAllocEx(h_proc, None, ctypes.sizeof(POINT), 0x3000, 0x04)
        if not remote_pt:
            kernel32.CloseHandle(h_proc)
            return []

        positions: list[tuple[int, int]] = []
        pt = POINT()
        bytes_read = ctypes.c_size_t(0)
        user32.SendMessageW.argtypes = [
            ctypes.c_void_p,
            ctypes.c_uint,
            ctypes.c_void_p,
            ctypes.c_void_p,
        ]
        try:
            for i in range(min(count, 250)):
                user32.SendMessageW(listview, LVM_GETITEMPOSITION, i, remote_pt)
                ok = kernel32.ReadProcessMemory(
                    h_proc, remote_pt, ctypes.byref(pt), ctypes.sizeof(POINT), ctypes.byref(bytes_read)
                )
                if ok:
                    positions.append((int(pt.x), int(pt.y)))
        finally:
            kernel32.VirtualFreeEx(h_proc, remote_pt, 0, 0x8000)
            kernel32.CloseHandle(h_proc)

        return positions
    except Exception:
        return []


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
