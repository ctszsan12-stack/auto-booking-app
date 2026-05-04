from __future__ import annotations

import ctypes
from ctypes import wintypes
from typing import Callable

from PySide6.QtCore import QAbstractNativeEventFilter, QObject, QTimer, Signal
from PySide6.QtWidgets import QApplication


WM_HOTKEY = 0x0312
WM_LBUTTONUP = 0x0202
WH_MOUSE_LL = 14
HOTKEY_ID_CANCEL = 1002
VK_ESCAPE = 0x1B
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


class _NativeHotkeyFilter(QAbstractNativeEventFilter):
    def __init__(self, callback) -> None:
        super().__init__()
        self._callback = callback

    def nativeEventFilter(self, event_type, message):
        event_name = bytes(event_type).decode(errors="ignore")
        if event_name != "windows_generic_MSG":
            return False, 0
        msg = wintypes.MSG.from_address(int(message))
        if msg.message == WM_HOTKEY:
            self._callback(int(msg.wParam))
            return True, 0
        return False, 0


class HotkeyCaptureService(QObject):
    state_changed = Signal(str)
    capture_confirmed = Signal(str, int, int)
    capture_cancelled = Signal(str)
    capture_error = Signal(str)

    def __init__(self, cancel_key: str = "Esc") -> None:
        super().__init__()
        self.cancel_key = cancel_key
        self._user32 = ctypes.windll.user32
        self._pending_capture_key: str | None = None
        self._capture_guard: Callable[[int, int], bool] | None = None
        self._filter = _NativeHotkeyFilter(self._on_hotkey_pressed)
        self._mouse_proc = HOOKPROC(self._mouse_hook_proc)
        self._mouse_hook = None
        self._configure_winapi()
        QApplication.instance().installNativeEventFilter(self._filter)
        self.state_changed.emit("Idle")

    @property
    def is_armed(self) -> bool:
        return self._pending_capture_key is not None

    def set_capture_guard(self, guard: Callable[[int, int], bool] | None) -> None:
        self._capture_guard = guard

    def arm(self, capture_key: str) -> bool:
        if self.is_armed:
            self.capture_error.emit("Another capture is already armed")
            return False
        try:
            self._register_cancel_hotkey()
            self._install_mouse_hook()
        except RuntimeError as exc:
            self._pending_capture_key = None
            self._uninstall_mouse_hook()
            self._unregister_cancel_hotkey()
            self.capture_error.emit(str(exc))
            return False
        self._pending_capture_key = capture_key
        self.state_changed.emit("Waiting for Left Click")
        return True

    def cancel(self) -> None:
        if not self.is_armed:
            return
        capture_key = self._pending_capture_key or ""
        self._pending_capture_key = None
        self._uninstall_mouse_hook()
        self._unregister_cancel_hotkey()
        self.state_changed.emit("Cancelled")
        self.capture_cancelled.emit(capture_key)

    def cleanup(self) -> None:
        self._pending_capture_key = None
        self._uninstall_mouse_hook()
        self._unregister_cancel_hotkey()
        QApplication.instance().removeNativeEventFilter(self._filter)

    def _on_hotkey_pressed(self, hotkey_id: int) -> None:
        if hotkey_id == HOTKEY_ID_CANCEL:
            self.cancel()

    def _mouse_hook_proc(self, n_code: int, w_param: int, l_param: int) -> int:
        if n_code >= 0 and w_param == WM_LBUTTONUP and self._pending_capture_key:
            info = ctypes.cast(l_param, ctypes.POINTER(MSLLHOOKSTRUCT)).contents
            x = int(info.pt.x)
            y = int(info.pt.y)
            QTimer.singleShot(0, lambda x=x, y=y: self._handle_mouse_up(x, y))
        return self._user32.CallNextHookEx(self._mouse_hook, n_code, w_param, l_param)

    def _handle_mouse_up(self, x: int, y: int) -> None:
        if not self._pending_capture_key:
            return
        if self._capture_guard and not self._capture_guard(x, y):
            return
        capture_key = self._pending_capture_key
        self._pending_capture_key = None
        self._uninstall_mouse_hook()
        self._unregister_cancel_hotkey()
        self.state_changed.emit(f"Captured ({x}, {y})")
        self.capture_confirmed.emit(capture_key, x, y)

    def _install_mouse_hook(self) -> None:
        if self._mouse_hook:
            return
        self._mouse_hook = self._user32.SetWindowsHookExW(
            WH_MOUSE_LL,
            self._mouse_proc,
            None,
            0,
        )
        if not self._mouse_hook:
            raise RuntimeError(
                f"Could not install left-click capture hook ({ctypes.WinError()})"
            )

    def _uninstall_mouse_hook(self) -> None:
        if self._mouse_hook:
            self._user32.UnhookWindowsHookEx(self._mouse_hook)
            self._mouse_hook = None

    def _register_cancel_hotkey(self) -> None:
        if self.cancel_key != "Esc":
            raise RuntimeError(f"Unsupported cancel key: {self.cancel_key}")
        if not self._user32.RegisterHotKey(None, HOTKEY_ID_CANCEL, 0, VK_ESCAPE):
            raise RuntimeError("Could not register capture cancel key")

    def _unregister_cancel_hotkey(self) -> None:
        self._user32.UnregisterHotKey(None, HOTKEY_ID_CANCEL)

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
