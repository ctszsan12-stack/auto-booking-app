from __future__ import annotations

from typing import Any

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from app.stores.settings_store import SettingsStore
from .widgets import add_page_header, make_page_root, make_primary_button


class SettingsPage(QWidget):
    def __init__(self, settings_store: SettingsStore) -> None:
        super().__init__()
        self.settings_store = settings_store
        self.settings = self.settings_store.load_settings()

        content = make_page_root()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(12)
        add_page_header(layout, "設定", "調整本機環境、語言、裝置命名與路徑資訊")

        layout.addWidget(self._system_group())
        layout.addWidget(self._language_group())
        layout.addWidget(self._device_group())
        layout.addWidget(self._input_group())
        layout.addWidget(self._path_group())
        layout.addStretch(1)

        action_row = QHBoxLayout()
        action_row.addStretch(1)
        self.save_button = make_primary_button("儲存設定")
        self.save_button.clicked.connect(self.save_settings)
        action_row.addWidget(self.save_button)
        layout.addLayout(action_row)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(content)
        page_layout = QVBoxLayout(self)
        page_layout.setContentsMargins(0, 0, 0, 0)
        page_layout.addWidget(scroll)

    def _system_group(self) -> QGroupBox:
        group = QGroupBox("系統環境")
        form = QFormLayout(group)
        self.windows_language_combo = QComboBox()
        self.windows_language_combo.addItems(["中文（繁體）", "英文（美國）", "中文（簡體）"])
        self.timezone_combo = QComboBox()
        self.timezone_combo.addItems(["UTC+08:00 台北 / 香港", "UTC+00:00 倫敦", "UTC+09:00 東京"])
        self.auto_check = QCheckBox("啟動時自動檢查")
        self.auto_check.setChecked(bool(self.settings.get("auto_check_on_start", True)))
        self.windows_language_combo.setCurrentText(self.settings.get("windows_language", "中文（繁體）"))
        self.timezone_combo.setCurrentText(self.settings.get("timezone", "UTC+08:00 台北 / 香港"))
        form.addRow("Windows 語言", self.windows_language_combo)
        form.addRow("時區", self.timezone_combo)
        form.addRow("啟動檢查", self.auto_check)
        return group

    def _language_group(self) -> QGroupBox:
        group = QGroupBox("語言")
        form = QFormLayout(group)
        self.ui_language_combo = QComboBox()
        self.ui_language_combo.addItems(["繁體中文", "English"])
        self.date_format_combo = QComboBox()
        self.date_format_combo.addItems(["yyyy-MM-dd", "dd/MM/yyyy", "MM/dd/yyyy"])
        self.time_format_combo = QComboBox()
        self.time_format_combo.addItems(["HH:mm:ss", "HH:mm", "hh:mm AP"])
        self.ui_language_combo.setCurrentText(self.settings.get("ui_language", "繁體中文"))
        self.date_format_combo.setCurrentText(self.settings.get("date_format", "yyyy-MM-dd"))
        self.time_format_combo.setCurrentText(self.settings.get("time_format", "HH:mm:ss"))
        form.addRow("介面語言", self.ui_language_combo)
        form.addRow("日期格式", self.date_format_combo)
        form.addRow("時間格式", self.time_format_combo)
        return group

    def _device_group(self) -> QGroupBox:
        group = QGroupBox("裝置名稱")
        form = QFormLayout(group)
        self.device_prefix_edit = QLineEdit(self.settings.get("device_prefix", "裝置"))
        self.start_serial_spin = QSpinBox()
        self.start_serial_spin.setRange(1, 999)
        self.start_serial_spin.setValue(int(self.settings.get("start_serial", 1)))
        self.serial_digits_spin = QSpinBox()
        self.serial_digits_spin.setRange(1, 6)
        self.serial_digits_spin.setValue(int(self.settings.get("serial_digits", 2)))
        form.addRow("裝置前綴", self.device_prefix_edit)
        form.addRow("起始序號", self.start_serial_spin)
        form.addRow("總位數", self.serial_digits_spin)
        return group

    def _input_group(self) -> QGroupBox:
        group = QGroupBox("輸入法檢查")
        form = QFormLayout(group)
        self.expected_input_combo = QComboBox()
        self.expected_input_combo.addItems(["英文 (US)", "英文 (UK)", "中文（繁體）"])
        self.warn_mismatch = QCheckBox("不符時發出警告")
        self.warn_mismatch.setChecked(bool(self.settings.get("warn_on_input_mismatch", True)))
        self.expected_input_combo.setCurrentText(self.settings.get("expected_input_method", "英文 (US)"))
        form.addRow("預期輸入法", self.expected_input_combo)
        form.addRow("檢查輸入法設定", self.warn_mismatch)
        return group

    def _path_group(self) -> QGroupBox:
        group = QGroupBox("路徑資訊")
        form = QFormLayout(group)
        self.config_path_edit = QLineEdit(self.settings.get("config_path", ""))
        self.log_path_edit = QLineEdit(self.settings.get("log_path", ""))
        self.temp_path_edit = QLineEdit(self.settings.get("temp_path", ""))
        form.addRow("設定檔路徑", self.config_path_edit)
        form.addRow("日誌路徑", self.log_path_edit)
        form.addRow("暫存檔路徑", self.temp_path_edit)
        return group

    def collect_settings(self) -> dict[str, Any]:
        return {
            "windows_language": self.windows_language_combo.currentText(),
            "timezone": self.timezone_combo.currentText(),
            "auto_check_on_start": self.auto_check.isChecked(),
            "ui_language": self.ui_language_combo.currentText(),
            "date_format": self.date_format_combo.currentText(),
            "time_format": self.time_format_combo.currentText(),
            "device_prefix": self.device_prefix_edit.text().strip() or "裝置",
            "start_serial": self.start_serial_spin.value(),
            "serial_digits": self.serial_digits_spin.value(),
            "expected_input_method": self.expected_input_combo.currentText(),
            "warn_on_input_mismatch": self.warn_mismatch.isChecked(),
            "config_path": self.config_path_edit.text().strip(),
            "log_path": self.log_path_edit.text().strip(),
            "temp_path": self.temp_path_edit.text().strip(),
        }

    def save_settings(self) -> None:
        self.settings_store.save_settings(self.collect_settings())
