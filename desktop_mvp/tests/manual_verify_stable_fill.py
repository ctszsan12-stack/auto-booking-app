from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QApplication,
    QFormLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from mvp_tool.automation import FillAutomationService


class StableFillDemo(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Stable Fill Verification")
        self.resize(420, 220)
        self.automation = FillAutomationService()
        self.countdown_seconds = 0

        layout = QVBoxLayout(self)
        self.instructions = QLabel(
            "1. Place this window where the fields are easy to see.\n"
            "2. Click Start Demo and stop touching the mouse/keyboard.\n"
            "3. The script will fill 'fredi' and 'pw-12345' after a short countdown."
        )
        self.instructions.setWordWrap(True)
        layout.addWidget(self.instructions)

        form = QFormLayout()
        self.account_edit = QLineEdit()
        self.password_edit = QLineEdit()
        form.addRow("Account", self.account_edit)
        form.addRow("Password", self.password_edit)
        layout.addLayout(form)

        self.status_label = QLabel("Ready")
        layout.addWidget(self.status_label)

        self.start_button = QPushButton("Start Demo")
        self.start_button.clicked.connect(self._start_demo)
        layout.addWidget(self.start_button)

        self.clear_button = QPushButton("Clear Fields")
        self.clear_button.clicked.connect(self._clear_fields)
        layout.addWidget(self.clear_button)

        self.timer = QTimer(self)
        self.timer.setInterval(1000)
        self.timer.timeout.connect(self._tick_countdown)

    def _start_demo(self) -> None:
        self.start_button.setEnabled(False)
        self.countdown_seconds = 3
        self.status_label.setText("Starting in 3...")
        self.timer.start()

    def _tick_countdown(self) -> None:
        self.countdown_seconds -= 1
        if self.countdown_seconds > 0:
            self.status_label.setText(f"Starting in {self.countdown_seconds}...")
            return
        self.timer.stop()
        self._run_fill()

    def _run_fill(self) -> None:
        self.account_edit.clear()
        self.password_edit.clear()
        account_point = self.account_edit.mapToGlobal(self.account_edit.rect().center())
        password_point = self.password_edit.mapToGlobal(self.password_edit.rect().center())
        self.status_label.setText("Running stable fill...")
        QApplication.processEvents()
        self.automation.fill_field(account_point.x(), account_point.y(), "fredi", "account")
        self.automation.fill_field(password_point.x(), password_point.y(), "pw-12345", "password")
        self.status_label.setText(
            f"Completed | Account='{self.account_edit.text()}' Password='{self.password_edit.text()}'"
        )
        self.start_button.setEnabled(True)

    def _clear_fields(self) -> None:
        self.account_edit.clear()
        self.password_edit.clear()
        self.status_label.setText("Cleared")


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = StableFillDemo()
    window.show()
    sys.exit(app.exec())
