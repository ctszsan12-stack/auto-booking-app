from __future__ import annotations

import ctypes
import locale
import time
from dataclasses import dataclass

try:
    import pyautogui
except ModuleNotFoundError:  # pragma: no cover - exercised only on machines without GUI deps
    pyautogui = None


@dataclass(slots=True)
class InputProfile:
    profile_id: str
    display_name: str
    locale_name: str


class InputProfileService:
    def __init__(self) -> None:
        self._user32 = ctypes.windll.user32
        self._kernel32 = ctypes.windll.kernel32

    def list_profiles(self) -> list[InputProfile]:
        count = self._user32.GetKeyboardLayoutList(0, None)
        if count <= 0:
            return []
        layouts = (ctypes.c_void_p * count)()
        self._user32.GetKeyboardLayoutList(count, layouts)
        profiles: list[InputProfile] = []
        seen: set[str] = set()
        for layout in layouts:
            profile_id = self._normalize_hkl(int(layout))
            if profile_id in seen:
                continue
            seen.add(profile_id)
            locale_name = self._locale_name_from_hkl(int(layout))
            profiles.append(
                InputProfile(
                    profile_id=profile_id,
                    display_name=f"{locale_name} ({profile_id})",
                    locale_name=locale_name,
                )
            )
        return profiles

    def current_profile_id(self) -> str | None:
        hwnd = self._user32.GetForegroundWindow()
        thread_id = self._user32.GetWindowThreadProcessId(hwnd, None)
        layout = self._user32.GetKeyboardLayout(thread_id)
        if not layout:
            return None
        return self._normalize_hkl(int(layout))

    def label_for_profile(self, profile_id: str | None) -> str | None:
        if not profile_id:
            return None
        for profile in self.list_profiles():
            if profile.profile_id == profile_id:
                return profile.display_name
        return None

    def profile_exists(self, profile_id: str | None) -> bool:
        if not profile_id:
            return False
        return any(item.profile_id == profile_id for item in self.list_profiles())

    def switch_to_english(self, target_profile_id: str | None) -> tuple[bool, str]:
        return self.switch_to_profile(target_profile_id)

    def switch_to_profile(self, target_profile_id: str | None) -> tuple[bool, str]:
        if pyautogui is None:
            return False, "pyautogui_not_installed"
        if not target_profile_id:
            return False, "No target profile selected"
        profiles = self.list_profiles()
        if not profiles:
            return False, "No input profiles available"
        available_ids = {item.profile_id for item in profiles}
        if target_profile_id not in available_ids:
            return False, f"Target profile {target_profile_id} is not available"
        current_id = self.current_profile_id()
        if current_id == target_profile_id:
            return True, f"Already using {target_profile_id}"

        for _ in range(len(profiles) + 1):
            pyautogui.hotkey("win", "space")
            time.sleep(0.18)
            current_id = self.current_profile_id()
            if current_id == target_profile_id:
                return True, f"Switched to {target_profile_id}"
        return False, f"Could not switch to {target_profile_id}"

    @staticmethod
    def _normalize_hkl(value: int) -> str:
        return f"{value & 0xFFFFFFFF:08X}"

    def _locale_name_from_hkl(self, value: int) -> str:
        language_id = value & 0xFFFF
        locale_name = locale.windows_locale.get(language_id)
        if locale_name:
            return locale_name.replace("_", "-")

        buffer = ctypes.create_unicode_buffer(85)
        if self._kernel32.LCIDToLocaleName(language_id, buffer, len(buffer), 0):
            return buffer.value
        return f"Language {language_id:04X}"
