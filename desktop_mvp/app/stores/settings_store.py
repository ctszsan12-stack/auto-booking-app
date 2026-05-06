from __future__ import annotations

from pathlib import Path
from typing import Any

from .base import JsonStore


def _sample_settings() -> dict[str, Any]:
    return {
        "windows_language": "中文（繁體）",
        "timezone": "UTC+08:00 台北 / 香港",
        "auto_check_on_start": True,
        "ui_language": "繁體中文",
        "date_format": "yyyy-MM-dd",
        "time_format": "HH:mm:ss",
        "device_prefix": "裝置",
        "start_serial": 1,
        "serial_digits": 2,
        "expected_input_method": "英文 (US)",
        "warn_on_input_mismatch": True,
        "config_path": r"C:\ProgramData\CuJianBang\config.json",
        "log_path": r"C:\ProgramData\CuJianBang\logs",
        "temp_path": r"C:\ProgramData\CuJianBang\temp",
    }


class SettingsStore:
    def __init__(self, base_dir: Path | None = None) -> None:
        self._store = JsonStore(base_dir, "data/settings.json", _sample_settings)

    def load_settings(self) -> dict[str, Any]:
        settings = _sample_settings()
        settings.update(self._store.read())
        return settings

    def save_settings(self, settings: dict[str, Any]) -> None:
        next_settings = _sample_settings()
        next_settings.update(settings)
        self._store.write(next_settings)
