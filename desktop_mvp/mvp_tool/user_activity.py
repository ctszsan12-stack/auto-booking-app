from __future__ import annotations

import ctypes
from ctypes import wintypes

from PySide6.QtCore import QObject, QTimer, Signal


WH_MOUSE_LL = 14
WH_KEYBOARD_LL = 13

WM_MOUSEMOVE = 0x0200
WM_LBUTTONDOWN = 0x0201
WM_RBUTTONDOWN = 0x0204
WM_MBUTTONDOWN = 0x0207
WM_MOUSEWHEEL = 0x020A
WM_MOUSEHWHEEL = 0x020E
WM_KEYDOWN = 0x0100
WM_SYSKEYDOWN = 0x0104

LLMHF_INJECTED = 0x00000001
LLKHF_INJECTED = 0x00000010

HOOKPROC = ctypes.WINFUNCTYPE(
    ctypes.c_ssize_t,
    ctypes.c_int,
    wintypes.WPARAM,
    wintypes.LPARAM,
)


class POINT(ctypes.Structure):
    _fields_ = [
        ("x", wintypes.LONG),
        ("y", wintypes.LONG),
    ]


class MSLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("pt", POINT),
        ("mouseData", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_void_p),
    ]


class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("vkCode", wintypes.DWORD),
        ("scanCode", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_void_p),
    ]


class UserActivityMonitor(QObject):
    activity_detected = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self._user32 = ctypes.windll.user32
        self._mouse_proc = HOOKPROC(self._mouse_hook_proc)
        self._keyboard_proc = HOOKPROC(self._keyboard_hook_proc)
        self._mouse_hook = None
        self._keyboard_hook = None
        self._active = False
        self._configure_winapi()

    @property
    def is_active(self) -> bool:
        return self._active

    def start(self) -> None:
        if self._active:
            return
        self._install_hooks()
        self._active = True

    def stop(self) -> None:
        if not self._active and not self._mouse_hook and not self._keyboard_hook:
            return
        self._active = False
        self._uninstall_hooks()

    def cleanup(self) -> None:
        self.stop()

    def _mouse_hook_proc(self, n_code: int, w_param: int, l_param: int) -> int:
        if n_code >= 0 and self._active:
            info = ctypes.cast(l_param, ctypes.POINTER(MSLLHOOKSTRUCT)).contents
            if not self._is_injected_mouse(info.flags):
                activity = self._mouse_activity_name(int(w_param))
                if activity:
                    QTimer.singleShot(0, lambda activity=activity: self._emit_activity(activity))
        return self._user32.CallNextHookEx(self._mouse_hook, n_code, w_param, l_param)

    def _keyboard_hook_proc(self, n_code: int, w_param: int, l_param: int) -> int:
        if n_code >= 0 and self._active and w_param in {WM_KEYDOWN, WM_SYSKEYDOWN}:
            info = ctypes.cast(l_param, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
            if not self._is_injected_keyboard(info.flags):
                QTimer.singleShot(0, lambda: self._emit_activity("keyboard"))
        return self._user32.CallNextHookEx(self._keyboard_hook, n_code, w_param, l_param)

    def _emit_activity(self, activity: str) -> None:
        if not self._active:
            return
        self._active = False
        self._uninstall_hooks()
        self.activity_detected.emit(activity)

    @staticmethod
    def _mouse_activity_name(message: int) -> str | None:
        if message == WM_MOUSEMOVE:
            return "mouse_move"
        if message in {WM_LBUTTONDOWN, WM_RBUTTONDOWN, WM_MBUTTONDOWN}:
            return "mouse_click"
        if message in {WM_MOUSEWHEEL, WM_MOUSEHWHEEL}:
            return "mouse_wheel"
        return None

    @staticmethod
    def _is_injected_mouse(flags: int) -> bool:
        return bool(flags & LLMHF_INJECTED)

    @staticmethod
    def _is_injected_keyboard(flags: int) -> bool:
        return bool(flags & LLKHF_INJECTED)

    def _install_hooks(self) -> None:
        if self._mouse_hook is None:
            self._mouse_hook = self._user32.SetWindowsHookExW(
                WH_MOUSE_LL,
                self._mouse_proc,
                None,
                0,
            )
            if not self._mouse_hook:
                self._mouse_hook = None
                raise RuntimeError(f"Could not install activity mouse hook ({ctypes.WinError()})")
        if self._keyboard_hook is None:
            self._keyboard_hook = self._user32.SetWindowsHookExW(
                WH_KEYBOARD_LL,
                self._keyboard_proc,
                None,
                0,
            )
            if not self._keyboard_hook:
                self._uninstall_hooks()
                raise RuntimeError(f"Could not install activity keyboard hook ({ctypes.WinError()})")

    def _uninstall_hooks(self) -> None:
        if self._mouse_hook is not None:
            self._user32.UnhookWindowsHookEx(self._mouse_hook)
            self._mouse_hook = None
        if self._keyboard_hook is not None:
            self._user32.UnhookWindowsHookEx(self._keyboard_hook)
            self._keyboard_hook = None

    def _configure_winapi(self) -> None:
        self._user32.SetWindowsHookExW.argtypes = [
            ctypes.c_int,
            HOOKPROC,
            wintypes.HINSTANCE,
            wintypes.DWORD,
        ]
        self._user32.SetWindowsHookExW.restype = wintypes.HHOOK
        self._user32.UnhookWindowsHookEx.argtypes = [wintypes.HHOOK]
        self._user32.UnhookWindowsHookEx.restype = wintypes.BOOL
        self._user32.CallNextHookEx.argtypes = [
            wintypes.HHOOK,
            ctypes.c_int,
            wintypes.WPARAM,
            wintypes.LPARAM,
        ]
        self._user32.CallNextHookEx.restype = wintypes.LPARAM
