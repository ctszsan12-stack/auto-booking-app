from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QButtonGroup, QFrame, QLabel, QPushButton, QVBoxLayout

from app import APP_NAME
from .theme import current_profile


class Sidebar(QFrame):
    page_requested = Signal(str)

    PAGES = (
        ("execute", "執行"),
        ("accounts", "帳號管理"),
        ("results", "結果記錄"),
        ("logs", "日誌"),
        ("settings", "設定"),
    )

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("sidebar")
        self.setFixedWidth(int(current_profile()["nav_width"]))
        self._buttons: dict[str, QPushButton] = {}

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 14, 12, 14)
        layout.setSpacing(8)

        title = QLabel(APP_NAME)
        title.setObjectName("appTitle")
        version = QLabel("Windows 桌面工具")
        version.setObjectName("appVersion")
        layout.addWidget(title)
        layout.addWidget(version)
        layout.addSpacing(14)

        self.button_group = QButtonGroup(self)
        self.button_group.setExclusive(True)
        for key, label in self.PAGES:
            button = QPushButton(label)
            button.setObjectName("navButton")
            button.setCheckable(True)
            button.clicked.connect(lambda _checked=False, page_key=key: self.page_requested.emit(page_key))
            self.button_group.addButton(button)
            self._buttons[key] = button
            layout.addWidget(button)

        layout.addStretch(1)
        footer = QLabel("本機時間\n2025-05-21 06:55:30\n版本：1.0.0")
        footer.setProperty("muted", True)
        footer.setWordWrap(True)
        layout.addWidget(footer)
        self.set_current("execute")

    def set_current(self, key: str) -> None:
        if key in self._buttons:
            self._buttons[key].setChecked(True)
