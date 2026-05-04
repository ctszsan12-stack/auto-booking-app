from __future__ import annotations

import ctypes
import os
import re
import shlex
import shutil
import subprocess
import time
from ctypes import wintypes
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Protocol

try:
    import pyautogui
except ModuleNotFoundError:  # pragma: no cover - exercised only on machines without GUI deps
    pyautogui = None

try:
    import pyperclip
except ModuleNotFoundError:  # pragma: no cover - optional at import time
    pyperclip = None

from .models import Credential, Slot, SlotPositions


@dataclass(slots=True)
class SlotValidation:
    mapping_ready: bool
    fill_ready: bool
    login_ready: bool
    nightly_ready: bool
    message: str


class AutomationBackend(Protocol):
    def click(self, x: int, y: int) -> None: ...

    def write(self, value: str, interval: float = 0.0) -> None: ...

    def hotkey(self, *keys: str) -> None: ...

    def press(self, key: str) -> None: ...


class ClipboardBackend(Protocol):
    def copy(self, value: str) -> None: ...

    def paste(self) -> str: ...


class AndroidInputBackend(Protocol):
    def type_text(self, value: str, focus_point: tuple[int, int] | None = None) -> tuple[bool, str]: ...


class PyAutoGuiBackend:
    def __init__(self, module) -> None:
        self._module = module

    def click(self, x: int, y: int) -> None:
        self._module.click(x, y)

    def write(self, value: str, interval: float = 0.0) -> None:
        self._module.write(value, interval=interval)

    def hotkey(self, *keys: str) -> None:
        self._module.hotkey(*keys)

    def press(self, key: str) -> None:
        self._module.press(key)


class PyperclipClipboard:
    def __init__(self, module) -> None:
        self._module = module

    def copy(self, value: str) -> None:
        self._module.copy(value)

    def paste(self) -> str:
        value = self._module.paste()
        return "" if value is None else str(value)


class WindowsClipboard:
    CF_UNICODETEXT = 13
    GMEM_MOVEABLE = 0x0002
    CLIPBOARD_RETRY_COUNT = 10
    CLIPBOARD_RETRY_DELAY_SECONDS = 0.03

    def __init__(self) -> None:
        self.user32 = ctypes.windll.user32
        self.kernel32 = ctypes.windll.kernel32
        self.user32.OpenClipboard.argtypes = [ctypes.c_void_p]
        self.user32.OpenClipboard.restype = ctypes.c_bool
        self.user32.CloseClipboard.argtypes = []
        self.user32.CloseClipboard.restype = ctypes.c_bool
        self.user32.EmptyClipboard.argtypes = []
        self.user32.EmptyClipboard.restype = ctypes.c_bool
        self.user32.GetClipboardData.argtypes = [ctypes.c_uint]
        self.user32.GetClipboardData.restype = ctypes.c_void_p
        self.user32.SetClipboardData.argtypes = [ctypes.c_uint, ctypes.c_void_p]
        self.user32.SetClipboardData.restype = ctypes.c_void_p
        self.kernel32.GlobalAlloc.argtypes = [ctypes.c_uint, ctypes.c_size_t]
        self.kernel32.GlobalAlloc.restype = ctypes.c_void_p
        self.kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
        self.kernel32.GlobalLock.restype = ctypes.c_void_p
        self.kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
        self.kernel32.GlobalUnlock.restype = ctypes.c_bool
        self.kernel32.GlobalFree.argtypes = [ctypes.c_void_p]
        self.kernel32.GlobalFree.restype = ctypes.c_void_p

    def copy(self, value: str) -> None:
        encoded = str(value).encode("utf-16-le") + b"\x00\x00"
        handle = self.kernel32.GlobalAlloc(self.GMEM_MOVEABLE, len(encoded))
        if not handle:
            raise RuntimeError("clipboard_global_alloc_failed")
        clipboard_open = False
        try:
            locked = self.kernel32.GlobalLock(handle)
            if not locked:
                raise RuntimeError("clipboard_global_lock_failed")
            try:
                ctypes.memmove(locked, encoded, len(encoded))
            finally:
                self.kernel32.GlobalUnlock(handle)
            self._open()
            clipboard_open = True
            try:
                if not self.user32.EmptyClipboard():
                    raise RuntimeError("clipboard_empty_failed")
                if not self.user32.SetClipboardData(self.CF_UNICODETEXT, handle):
                    raise RuntimeError("clipboard_set_failed")
                handle = None
            finally:
                if clipboard_open:
                    self.user32.CloseClipboard()
        finally:
            if handle:
                self.kernel32.GlobalFree(handle)

    def paste(self) -> str:
        self._open()
        try:
            handle = self.user32.GetClipboardData(self.CF_UNICODETEXT)
            if not handle:
                return ""
            locked = self.kernel32.GlobalLock(handle)
            if not locked:
                return ""
            try:
                return ctypes.wstring_at(locked)
            finally:
                self.kernel32.GlobalUnlock(handle)
        finally:
            self.user32.CloseClipboard()

    def _open(self) -> None:
        for _attempt in range(self.CLIPBOARD_RETRY_COUNT):
            if self.user32.OpenClipboard(None):
                return
            time.sleep(self.CLIPBOARD_RETRY_DELAY_SECONDS)
        raise RuntimeError("clipboard_open_failed")


class ForegroundWindowTitle:
    def __init__(self) -> None:
        self.user32 = ctypes.windll.user32
        self.user32.GetForegroundWindow.argtypes = []
        self.user32.GetForegroundWindow.restype = ctypes.c_void_p
        self.user32.WindowFromPoint.argtypes = [wintypes.POINT]
        self.user32.WindowFromPoint.restype = ctypes.c_void_p
        self.user32.GetAncestor.argtypes = [ctypes.c_void_p, ctypes.c_uint]
        self.user32.GetAncestor.restype = ctypes.c_void_p
        self.user32.GetWindowTextLengthW.argtypes = [ctypes.c_void_p]
        self.user32.GetWindowTextLengthW.restype = ctypes.c_int
        self.user32.GetWindowTextW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_int]
        self.user32.GetWindowTextW.restype = ctypes.c_int
        self.GA_ROOT = 2

    def __call__(self) -> str:
        hwnd = self.user32.GetForegroundWindow()
        return self._title_for_hwnd(hwnd)

    def title_at_point(self, x: int, y: int) -> str:
        hwnd = self.user32.WindowFromPoint(wintypes.POINT(int(x), int(y)))
        if not hwnd:
            return ""
        root = self.user32.GetAncestor(hwnd, self.GA_ROOT)
        return self._title_for_hwnd(root or hwnd)

    def _title_for_hwnd(self, hwnd) -> str:
        if not hwnd:
            return ""
        length = self.user32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return ""
        buffer = ctypes.create_unicode_buffer(length + 1)
        self.user32.GetWindowTextW(hwnd, buffer, length + 1)
        return buffer.value


class AdbTextInput:
    DEVICE_CACHE_SECONDS = 5.0

    def __init__(
        self,
        adb_path: str | None = None,
        title_provider: Callable[[], str] | None = None,
        runner: Callable[..., subprocess.CompletedProcess] | None = None,
        sleeper: Callable[[float], None] | None = None,
    ) -> None:
        self.adb_path = adb_path or self._find_adb_path()
        self.title_provider = title_provider or ForegroundWindowTitle()
        self.runner = runner or subprocess.run
        self._sleep = sleeper or time.sleep
        self._cached_devices: list[str] = []
        self._devices_cached_at = 0.0

    def available(self) -> bool:
        return bool(self.adb_path)

    def type_text(self, value: str, focus_point: tuple[int, int] | None = None) -> tuple[bool, str]:
        if not value:
            return True, "adb_input_empty"
        if not self.adb_path:
            return False, "adb_not_found"
        serial, title = self._resolve_serial(focus_point)
        if not serial:
            return False, f"adb_device_not_resolved title={title!r}"
        escaped = self.escape_input_text(value)
        try:
            result = self.runner(
                [self.adb_path, "-s", serial, "shell", "input", "text", escaped],
                capture_output=True,
                text=True,
                timeout=8,
            )
        except Exception as exc:
            return False, f"adb_input_exception:{exc}"
        if result.returncode != 0:
            detail = (result.stderr or result.stdout or "").strip()
            return False, f"adb_input_failed:{detail}"
        return True, f"adb_input_ok serial={serial}"

    @staticmethod
    def escape_input_text(value: str) -> str:
        android_text = value.replace("%", "%25").replace(" ", "%s")
        return shlex.quote(android_text)

    def _resolve_serial(self, focus_point: tuple[int, int] | None = None) -> tuple[str | None, str]:
        title = ""
        title_at_point = getattr(self.title_provider, "title_at_point", None)
        if focus_point is not None and callable(title_at_point):
            title = title_at_point(focus_point[0], focus_point[1])
        if not title:
            title = self.title_provider()
        devices = self._list_devices()
        if not devices:
            return None, title
        normalized_title = title.lower()
        for serial in devices:
            normalized_serial = serial.lower()
            if normalized_serial in normalized_title:
                return serial, title
        prefix_matches = [
            serial
            for serial in devices
            if serial[: min(len(serial), 8)].lower() in normalized_title
        ]
        if len(prefix_matches) == 1:
            return prefix_matches[0], title
        if len(devices) == 1:
            return devices[0], title
        return None, title

    def _list_devices(self) -> list[str]:
        now = time.monotonic()
        if self._cached_devices and now - self._devices_cached_at < self.DEVICE_CACHE_SECONDS:
            return list(self._cached_devices)
        if not self.adb_path:
            return []
        try:
            result = self.runner(
                [self.adb_path, "devices"],
                capture_output=True,
                text=True,
                timeout=5,
            )
        except Exception:
            return []
        devices: list[str] = []
        for line in result.stdout.splitlines():
            match = re.match(r"^(\S+)\s+device(?:\s|$)", line.strip())
            if match:
                devices.append(match.group(1))
        self._cached_devices = devices
        self._devices_cached_at = now
        return list(devices)

    @staticmethod
    def _find_adb_path() -> str | None:
        env_path = os.environ.get("ADB_PATH")
        candidates: list[Path] = []
        if env_path:
            candidates.append(Path(env_path))
        which_path = shutil.which("adb")
        if which_path:
            candidates.append(Path(which_path))
        home = Path.home()
        candidates.extend(
            [
                home / "adb.exe",
                home / "OneDrive" / "桌面" / "QtScrcpy-win-x64-v3.3.1" / "QtScrcpy-win-x64-v3.3.1" / "adb.exe",
            ]
        )
        for candidate in candidates:
            if candidate.exists():
                return str(candidate)
        return None


class WindowsClicker:
    MOUSEEVENTF_LEFTDOWN = 0x0002
    MOUSEEVENTF_LEFTUP = 0x0004

    def __init__(self) -> None:
        self.user32 = ctypes.windll.user32

    def click(self, x: int, y: int, pre_click_delay_ms: int = 0) -> None:
        self.user32.SetCursorPos(int(x), int(y))
        if pre_click_delay_ms > 0:
            time.sleep(pre_click_delay_ms / 1000)
        self.user32.mouse_event(self.MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
        time.sleep(0.03)
        self.user32.mouse_event(self.MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)


class FillAutomationService:
    CLICK_SETTLE_DELAY_SECONDS = 0.10
    FIELD_FOCUS_DELAY_SECONDS = 0.30
    ACCOUNT_FIELD_FOCUS_DELAY_SECONDS = 0.65
    PASSWORD_FIELD_FOCUS_DELAY_SECONDS = 0.50
    FIELD_CLEAR_DELAY_SECONDS = 0.12
    ACCOUNT_PRE_TYPE_DELAY_SECONDS = 0.30
    FIELD_PRE_TYPE_DELAY_SECONDS = 0.22
    CLIPBOARD_SETTLE_DELAY_SECONDS = 0.12
    PASTE_COMMIT_DELAY_SECONDS = 0.60
    CLIPBOARD_SESSION_RESTORE_DELAY_SECONDS = 1.00
    FIELD_POST_TYPE_DELAY_SECONDS = 0.20
    FIRST_CHARACTER_DELAY_SECONDS = 0.12
    TYPING_INTERVAL_SECONDS = 0.02
    RETRY_DELAY_SECONDS = 0.30
    MAX_FILL_ATTEMPTS = 2

    def __init__(
        self,
        backend: AutomationBackend | None = None,
        sleeper: Callable[[float], None] | None = None,
        clipboard: ClipboardBackend | None = None,
        prefer_clipboard: bool = True,
        android_input: AndroidInputBackend | None = None,
        input_strategy_order: tuple[str, ...] | None = None,
    ) -> None:
        using_default_backend = backend is None
        if backend is None:
            if pyautogui is None:
                raise RuntimeError("pyautogui_not_installed")
            pyautogui.FAILSAFE = True
            pyautogui.PAUSE = 0.05
            backend = PyAutoGuiBackend(pyautogui)
        self.backend = backend
        self._sleep = sleeper or time.sleep
        if clipboard is None:
            if hasattr(ctypes, "windll"):
                clipboard = WindowsClipboard()
            elif pyperclip is not None:
                clipboard = PyperclipClipboard(pyperclip)
        self.clipboard = clipboard
        self.prefer_clipboard = prefer_clipboard
        if android_input is None and using_default_backend and hasattr(ctypes, "windll"):
            android_input = AdbTextInput()
        self.android_input = android_input
        # Default back to the original stable desktop flow used before the UI refactor:
        # focus/clear the QtScrcpy field, then type through pyautogui.write().
        self.input_strategy_order = input_strategy_order or ("keyboard",)
        self._last_focus_point: tuple[int, int] | None = None
        self._clipboard_session_active = False
        self._clipboard_original_value = ""
        self._clipboard_original_available = False

    def begin_clipboard_session(self) -> None:
        if self._clipboard_session_active or self.clipboard is None:
            return
        try:
            self._clipboard_original_value = self.clipboard.paste()
            self._clipboard_original_available = True
        except Exception:
            self._clipboard_original_value = ""
            self._clipboard_original_available = False
        self._clipboard_session_active = True

    def end_clipboard_session(self) -> None:
        if not self._clipboard_session_active:
            return
        try:
            self._sleep(self.CLIPBOARD_SESSION_RESTORE_DELAY_SECONDS)
            if self._clipboard_original_available and self.clipboard is not None:
                self.clipboard.copy(self._clipboard_original_value)
        finally:
            self._clipboard_session_active = False
            self._clipboard_original_value = ""
            self._clipboard_original_available = False

    def validate_slot(
        self,
        slot: Slot,
        credential: Credential | None,
        positions: SlotPositions | None,
    ) -> SlotValidation:
        if not slot.enabled:
            return SlotValidation(False, False, False, False, f"Slot {slot.slot_label} is disabled")

        if credential is None:
            return SlotValidation(False, False, False, False, f"Slot {slot.slot_label} has no mapped credential")

        mapping_ready = True

        if not credential.ac.strip():
            return SlotValidation(mapping_ready, False, False, False, f"Credential {credential.name} has empty account")

        if not credential.pw.strip():
            return SlotValidation(mapping_ready, False, False, False, f"Credential {credential.name} has empty password")

        if positions is None or not positions.has_anchor():
            return SlotValidation(mapping_ready, False, False, False, f"Slot {slot.slot_label} is missing anchor")

        if not positions.has_account_field():
            return SlotValidation(mapping_ready, False, False, False, f"Slot {slot.slot_label} is missing account field")

        if not positions.has_password_field():
            return SlotValidation(mapping_ready, False, False, False, f"Slot {slot.slot_label} is missing password field")

        fill_ready = True
        if not positions.has_login_button():
            return SlotValidation(mapping_ready, fill_ready, False, False, f"Slot {slot.slot_label} is missing login button")

        return SlotValidation(mapping_ready, fill_ready, True, True, "ready")

    def validate_fill(
        self,
        slot: Slot,
        credential: Credential | None,
        positions: SlotPositions | None,
    ) -> tuple[bool, str]:
        validation = self.validate_slot(slot, credential, positions)
        return validation.fill_ready, validation.message if not validation.fill_ready else "ready"

    def validate_login(
        self,
        slot: Slot,
        positions: SlotPositions | None,
    ) -> tuple[bool, str]:
        if not slot.enabled:
            return False, f"Slot {slot.slot_label} is disabled"
        if positions is None or not positions.has_login_button():
            return False, f"Slot {slot.slot_label} is missing login button"
        return True, "ready"

    def perform_click(self, x: int, y: int) -> None:
        self.backend.click(x, y)
        self._sleep(self.CLICK_SETTLE_DELAY_SECONDS)

    def type_text(self, value: str) -> None:
        self.type_text_safely(value)

    def fill_field(
        self,
        x: int,
        y: int,
        value: str,
        field_name: str,
        log_callback: Callable[[str], None] | None = None,
        stop_checker: Callable[[], None] | None = None,
    ) -> None:
        value_length = len(value)
        for attempt in range(1, self.MAX_FILL_ATTEMPTS + 1):
            try:
                self._check_stop(stop_checker)
                self._log(log_callback, f"Focusing {field_name} field ({value_length} chars, attempt {attempt})")
                self.focus_field(x, y, field_name=field_name, stop_checker=stop_checker)
                self._check_stop(stop_checker)
                self._log(log_callback, f"Clearing {field_name} field ({value_length} chars, attempt {attempt})")
                self.clear_field(stop_checker=stop_checker)
                self._check_stop(stop_checker)
                self._sleep(self._pre_type_delay(field_name))
                self._check_stop(stop_checker)
                self._log(log_callback, f"Inputting {field_name} field ({value_length} chars, attempt {attempt})")
                self.type_text_safely(value, stop_checker=stop_checker)
                self._check_stop(stop_checker)
                self._log(log_callback, f"Completed {field_name} field ({value_length} chars, attempt {attempt})")
                return
            except Exception:
                if attempt >= self.MAX_FILL_ATTEMPTS:
                    raise
                self._log(log_callback, f"Retrying {field_name} field ({value_length} chars, attempt {attempt + 1})")
                self._sleep(self.RETRY_DELAY_SECONDS)

    def focus_field(
        self,
        x: int,
        y: int,
        field_name: str = "",
        stop_checker: Callable[[], None] | None = None,
    ) -> None:
        self.perform_click(x, y)
        self._last_focus_point = (int(x), int(y))
        self._check_stop(stop_checker)
        self._sleep(self._focus_delay(field_name))

    def clear_field(self, stop_checker: Callable[[], None] | None = None) -> None:
        self.backend.hotkey("ctrl", "a")
        self._sleep(self.FIELD_CLEAR_DELAY_SECONDS)
        self._check_stop(stop_checker)
        self.backend.press("backspace")
        self._sleep(self.FIELD_CLEAR_DELAY_SECONDS)
        self._check_stop(stop_checker)
        self.backend.hotkey("ctrl", "a")
        self._sleep(self.FIELD_CLEAR_DELAY_SECONDS)
        self._check_stop(stop_checker)
        self.backend.press("backspace")
        self._sleep(self.FIELD_CLEAR_DELAY_SECONDS)

    def type_text_safely(
        self,
        value: str,
        stop_checker: Callable[[], None] | None = None,
    ) -> None:
        if not value:
            return
        errors: list[str] = []
        for strategy in self.input_strategy_order:
            self._check_stop(stop_checker)
            if strategy == "adb":
                success, message = self._type_text_with_adb(value)
                if success:
                    self._sleep(self.FIELD_POST_TYPE_DELAY_SECONDS)
                    return
                errors.append(message)
            elif strategy == "clipboard" and self.prefer_clipboard:
                if self._paste_text_safely(value, stop_checker=stop_checker):
                    return
                errors.append("clipboard_paste_failed")
            elif strategy == "keyboard":
                try:
                    self._write_text_safely(value, stop_checker=stop_checker)
                    return
                except Exception as exc:
                    errors.append(f"keyboard_write_failed:{exc}")
        raise RuntimeError("; ".join(errors) or "text_input_failed")

    def _type_text_with_adb(self, value: str) -> tuple[bool, str]:
        if self.android_input is None:
            return False, "adb_not_configured"
        return self.android_input.type_text(value, focus_point=self._last_focus_point)

    def _paste_text_safely(
        self,
        value: str,
        stop_checker: Callable[[], None] | None = None,
    ) -> bool:
        if self.clipboard is None:
            return False
        original_value = ""
        has_original = False
        try:
            original_value = self.clipboard.paste()
            has_original = True
            self.clipboard.copy(value)
        except Exception:
            return False
        try:
            self._sleep(self.CLIPBOARD_SETTLE_DELAY_SECONDS)
            self._check_stop(stop_checker)
            try:
                if self.clipboard.paste() != value:
                    return False
            except Exception:
                return False
            try:
                self.backend.hotkey("ctrl", "v")
            except Exception:
                return False
            self._sleep(self.PASTE_COMMIT_DELAY_SECONDS)
            self._check_stop(stop_checker)
            return True
        finally:
            if has_original and not self._clipboard_session_active:
                try:
                    self.clipboard.copy(original_value)
                except Exception:
                    pass
            self._sleep(self.FIELD_POST_TYPE_DELAY_SECONDS)

    def _write_text_safely(
        self,
        value: str,
        stop_checker: Callable[[], None] | None = None,
    ) -> None:
        self.backend.write(value, interval=self.TYPING_INTERVAL_SECONDS)
        self._check_stop(stop_checker)
        self._sleep(self.FIELD_POST_TYPE_DELAY_SECONDS)

    @staticmethod
    def _log(log_callback: Callable[[str], None] | None, message: str) -> None:
        if log_callback is not None:
            log_callback(message)

    def _focus_delay(self, field_name: str) -> float:
        if field_name == "account":
            return self.ACCOUNT_FIELD_FOCUS_DELAY_SECONDS
        if field_name == "password":
            return self.PASSWORD_FIELD_FOCUS_DELAY_SECONDS
        return self.FIELD_FOCUS_DELAY_SECONDS

    def _pre_type_delay(self, field_name: str) -> float:
        if field_name == "account":
            return self.ACCOUNT_PRE_TYPE_DELAY_SECONDS
        return self.FIELD_PRE_TYPE_DELAY_SECONDS

    @staticmethod
    def _check_stop(stop_checker: Callable[[], None] | None) -> None:
        if stop_checker is not None:
            stop_checker()
