from __future__ import annotations

import html
from pathlib import Path

from PySide6.QtWidgets import QComboBox, QHBoxLayout, QPushButton, QTextEdit, QVBoxLayout, QWidget

from app.stores.log_store import LogStore
from .widgets import add_page_header, make_page_root, make_primary_button


LEVEL_COLORS = {
    "INFO": "#93C5FD",
    "SUCCESS": "#86EFAC",
    "WARNING": "#FCD34D",
    "ERROR": "#FCA5A5",
}


class LogsPage(QWidget):
    def __init__(self, log_store: LogStore) -> None:
        super().__init__()
        self.log_store = log_store
        self.last_export_path: Path | None = None

        root = make_page_root()
        layout = QVBoxLayout(root)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(12)
        add_page_header(layout, "日誌", "檢視執行過程、錯誤與系統訊息")

        controls = QHBoxLayout()
        self.level_combo = QComboBox()
        self.level_combo.addItems(["全部", "INFO", "SUCCESS", "WARNING", "ERROR"])
        self.clear_button = QPushButton("清除")
        self.export_button = make_primary_button("匯出")
        controls.addWidget(self.level_combo)
        controls.addStretch(1)
        controls.addWidget(self.clear_button)
        controls.addWidget(self.export_button)
        layout.addLayout(controls)

        self.console = QTextEdit()
        self.console.setObjectName("logConsole")
        self.console.setReadOnly(True)
        self.console.setLineWrapMode(QTextEdit.LineWrapMode.NoWrap)
        layout.addWidget(self.console, 1)

        page_layout = QVBoxLayout(self)
        page_layout.setContentsMargins(0, 0, 0, 0)
        page_layout.addWidget(root)

        self.level_combo.currentTextChanged.connect(self.refresh)
        self.clear_button.clicked.connect(self.clear_logs)
        self.export_button.clicked.connect(self.export_logs)
        self.refresh()

    def refresh(self) -> None:
        selected = self.level_combo.currentText()
        lines = self.log_store.load_logs()
        if selected != "全部":
            lines = [line for line in lines if f"[{selected}]" in line]
        self.console.setHtml("<pre>" + "\n".join(self._format_line(line) for line in lines) + "</pre>")

    def _format_line(self, line: str) -> str:
        escaped = html.escape(line)
        level = next((level for level in LEVEL_COLORS if f"[{level}]" in line), "INFO")
        return f'<span style="color:{LEVEL_COLORS[level]}">{escaped}</span>'

    def clear_logs(self) -> None:
        self.log_store.clear_logs()
        self.refresh()

    def export_logs(self) -> None:
        export_dir = self.log_store.base_dir / "exports"
        export_dir.mkdir(parents=True, exist_ok=True)
        self.last_export_path = export_dir / "app_log_export.log"
        self.last_export_path.write_text("\n".join(self.log_store.load_logs()) + "\n", encoding="utf-8")
