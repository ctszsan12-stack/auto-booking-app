from __future__ import annotations

from typing import Any

from PySide6.QtCore import Signal, Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QVBoxLayout,
    QWidget,
)

from app.stores.account_store import AccountStore
from .theme import current_profile
from .widgets import add_page_header, configure_table, make_danger_button, make_page_root, make_primary_button, readonly_item


class AccountDialog(QDialog):
    def __init__(self, parent: QWidget | None, title: str, account: dict[str, Any] | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setModal(True)
        self.setMinimumWidth(420)
        account = account or {}

        layout = QVBoxLayout(self)
        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        self.name_edit = QLineEdit(account.get("name", ""))
        self.account_edit = QLineEdit(account.get("account", ""))
        self.password_edit = QLineEdit(account.get("password", ""))
        self.password_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.note_edit = QLineEdit(account.get("note", ""))
        self.enabled_check = QCheckBox("啟用")
        self.enabled_check.setChecked(bool(account.get("enabled", True)))
        form.addRow("帳號名稱", self.name_edit)
        form.addRow("帳號 / AC", self.account_edit)
        form.addRow("密碼", self.password_edit)
        form.addRow("備註", self.note_edit)
        form.addRow("狀態", self.enabled_check)
        layout.addLayout(form)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("儲存")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("取消")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def get_data(self) -> dict[str, Any]:
        return {
            "name": self.name_edit.text().strip() or "未命名",
            "account": self.account_edit.text().strip(),
            "password": self.password_edit.text(),
            "note": self.note_edit.text().strip(),
            "enabled": self.enabled_check.isChecked(),
        }


class AccountManagerPage(QWidget):
    accounts_changed = Signal()

    HEADERS = ("帳號名稱", "帳號 / AC", "密碼", "備註", "啟用狀態")

    def __init__(self, account_store: AccountStore) -> None:
        super().__init__()
        self.account_store = account_store
        self.accounts: list[dict[str, Any]] = []
        self.password_visible = False

        root = make_page_root()
        root_layout = QVBoxLayout(root)
        root_layout.setContentsMargins(18, 16, 18, 16)
        root_layout.setSpacing(12)
        add_page_header(root_layout, "帳號管理", "管理自動輸入與自動登入使用的帳號資料")

        action_row = QHBoxLayout()
        self.add_button = make_primary_button("新增帳號")
        self.edit_button = QPushButton("編輯帳號")
        self.delete_button = make_danger_button("刪除帳號")
        action_row.addWidget(self.add_button)
        action_row.addWidget(self.edit_button)
        action_row.addWidget(self.delete_button)
        action_row.addStretch(1)
        root_layout.addLayout(action_row)

        self.table = QTableWidget(0, len(self.HEADERS))
        self.table.setHorizontalHeaderLabels(self.HEADERS)
        configure_table(self.table, int(current_profile()["row_height"]))
        self.table.setColumnWidth(0, 150)
        self.table.setColumnWidth(1, 160)
        self.table.setColumnWidth(2, 180)
        self.table.setColumnWidth(3, 220)
        root_layout.addWidget(self.table, 1)

        page_layout = QVBoxLayout(self)
        page_layout.setContentsMargins(0, 0, 0, 0)
        page_layout.addWidget(root)

        self.add_button.clicked.connect(self.add_account)
        self.edit_button.clicked.connect(self.edit_selected_account)
        self.delete_button.clicked.connect(self.delete_selected_account)
        self.table.itemDoubleClicked.connect(lambda _item: self.edit_selected_account())
        self.refresh()

    def refresh(self) -> None:
        self.accounts = self.account_store.load_accounts()
        self.table.setRowCount(0)
        for row, account in enumerate(self.accounts):
            self.table.insertRow(row)
            self.table.setItem(row, 0, readonly_item(account.get("name", "")))
            self.table.setItem(row, 1, readonly_item(account.get("account", "")))
            self.table.setCellWidget(row, 2, self._password_widget(account))
            self.table.setItem(row, 3, readonly_item(account.get("note", "")))
            self.table.setCellWidget(row, 4, self._enabled_widget(account))

    def _password_widget(self, account: dict[str, Any]) -> QWidget:
        widget = QWidget()
        layout = QHBoxLayout(widget)
        layout.setContentsMargins(6, 0, 6, 0)
        text = account.get("password", "")
        label = QLabel(text if self.password_visible else "•" * max(8, min(len(text), 12)))
        label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        toggle = QPushButton("眼" if not self.password_visible else "藏")
        toggle.setFixedWidth(42)
        toggle.setToolTip("顯示 / 隱藏密碼")
        toggle.clicked.connect(self.toggle_password_visibility)
        layout.addWidget(label, 1)
        layout.addWidget(toggle)
        return widget

    def _enabled_widget(self, account: dict[str, Any]) -> QWidget:
        widget = QWidget()
        layout = QHBoxLayout(widget)
        layout.setContentsMargins(6, 0, 6, 0)
        check = QCheckBox("啟用")
        check.setChecked(bool(account.get("enabled", True)))
        check.toggled.connect(lambda checked, account_id=account["id"]: self._set_enabled(account_id, checked))
        layout.addWidget(check)
        layout.addStretch(1)
        return widget

    def selected_account(self) -> dict[str, Any] | None:
        row = self.table.currentRow()
        if row < 0 or row >= len(self.accounts):
            return None
        return self.accounts[row]

    def add_account(self) -> None:
        dialog = AccountDialog(self, "新增帳號")
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.account_store.add_account(dialog.get_data())
            self.refresh()
            self.accounts_changed.emit()

    def edit_selected_account(self) -> None:
        account = self.selected_account()
        if account is None:
            QMessageBox.information(self, "未選取帳號", "請先選取要編輯的帳號。")
            return
        dialog = AccountDialog(self, "編輯帳號", account)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.account_store.update_account(account["id"], dialog.get_data())
            self.refresh()
            self.accounts_changed.emit()

    def delete_selected_account(self) -> None:
        account = self.selected_account()
        if account is None:
            QMessageBox.information(self, "未選取帳號", "請先選取要刪除的帳號。")
            return
        if QMessageBox.question(self, "刪除帳號", f"確定刪除「{account.get('name', '')}」？") == QMessageBox.StandardButton.Yes:
            self.account_store.delete_account(account["id"])
            self.refresh()
            self.accounts_changed.emit()

    def toggle_password_visibility(self) -> None:
        self.password_visible = not self.password_visible
        self.refresh()

    def _set_enabled(self, account_id: str, enabled: bool) -> None:
        self.account_store.update_account(account_id, {"enabled": enabled})
        self.accounts_changed.emit()
