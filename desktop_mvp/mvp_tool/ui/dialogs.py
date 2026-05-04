from __future__ import annotations

from PySide6.QtCore import QPoint, QTimer, Qt, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
)

from ..input_profiles import InputProfileService
from ..models import Credential, Slot
from .i18n import normalize_ui_language, tr


class SlotDialog(QDialog):
    def __init__(self, slot: Slot | None = None, language: str = "en", parent=None) -> None:
        super().__init__(parent)
        self.language = normalize_ui_language(language)
        self.resize(420, 240)
        self._slot = slot

        self.label_edit = QLineEdit(slot.slot_label if slot else "")
        self.note_edit = QPlainTextEdit(slot.note if slot else "")
        self.enabled_checkbox = QCheckBox()
        self.enabled_checkbox.setChecked(True if slot is None else slot.enabled)
        self.label_row_label = QLabel()
        self.note_row_label = QLabel()

        form = QFormLayout()
        form.addRow(self.label_row_label, self.label_edit)
        form.addRow(self.note_row_label, self.note_edit)
        form.addRow(self.enabled_checkbox)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        self.buttons = buttons

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(buttons)
        self._apply_language()

    def _apply_language(self) -> None:
        self.setWindowTitle(tr(self.language, "dialog.slot.title"))
        self.label_row_label.setText(tr(self.language, "dialog.slot.label"))
        self.note_row_label.setText(tr(self.language, "dialog.slot.note"))
        self.enabled_checkbox.setText(tr(self.language, "dialog.slot.enabled"))
        self.buttons.button(QDialogButtonBox.Ok).setText(tr(self.language, "common.ok"))
        self.buttons.button(QDialogButtonBox.Cancel).setText(tr(self.language, "common.cancel"))

    def to_slot(self) -> Slot:
        slot = self._slot or Slot()
        slot.slot_label = self.label_edit.text().strip() or tr(self.language, "dialog.slot.untitled")
        slot.note = self.note_edit.toPlainText().strip()
        slot.enabled = self.enabled_checkbox.isChecked()
        return slot


class CredentialDialog(QDialog):
    def __init__(self, credential: Credential | None = None, language: str = "en", parent=None) -> None:
        super().__init__(parent)
        self.language = normalize_ui_language(language)
        self.resize(460, 320)
        self._credential = credential

        self.name_edit = QLineEdit(credential.name if credential else "")
        self.ac_edit = QLineEdit(credential.ac if credential else "")
        self.pw_edit = QLineEdit(credential.pw if credential else "")
        self.pw_edit.setEchoMode(QLineEdit.Password)
        self.show_password_checkbox = QCheckBox()
        self.show_password_checkbox.toggled.connect(self._toggle_password_visibility)
        self.notes_edit = QPlainTextEdit(credential.notes if credential else "")
        self.name_row_label = QLabel()
        self.account_row_label = QLabel()
        self.password_row_label = QLabel()
        self.notes_row_label = QLabel()

        form = QFormLayout()
        form.addRow(self.name_row_label, self.name_edit)
        form.addRow(self.account_row_label, self.ac_edit)
        form.addRow(self.password_row_label, self.pw_edit)
        form.addRow("", self.show_password_checkbox)
        form.addRow(self.notes_row_label, self.notes_edit)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        self.buttons = buttons

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(buttons)
        self._apply_language()

    def _apply_language(self) -> None:
        self.setWindowTitle(tr(self.language, "dialog.credential.title"))
        self.name_row_label.setText(tr(self.language, "dialog.credential.name"))
        self.account_row_label.setText(tr(self.language, "dialog.credential.account"))
        self.password_row_label.setText(tr(self.language, "dialog.credential.password"))
        self.show_password_checkbox.setText(tr(self.language, "dialog.credential.show_password"))
        self.notes_row_label.setText(tr(self.language, "dialog.credential.notes"))
        self.buttons.button(QDialogButtonBox.Ok).setText(tr(self.language, "common.ok"))
        self.buttons.button(QDialogButtonBox.Cancel).setText(tr(self.language, "common.cancel"))

    def _toggle_password_visibility(self, visible: bool) -> None:
        self.pw_edit.setEchoMode(QLineEdit.Normal if visible else QLineEdit.Password)

    def to_credential(self) -> Credential:
        credential = self._credential or Credential()
        credential.name = self.name_edit.text().strip() or tr(self.language, "dialog.credential.untitled")
        credential.ac = self.ac_edit.text()
        credential.pw = self.pw_edit.text()
        credential.notes = self.notes_edit.toPlainText().strip()
        credential.order_index = credential.order_index if self._credential is not None else -1
        return credential


class EnglishInputDialog(QDialog):
    def __init__(
        self,
        input_profiles: InputProfileService,
        current_profile_id: str | None,
        language: str = "en",
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.language = normalize_ui_language(language)
        self.resize(520, 180)
        self._input_profiles = input_profiles
        self._preferred_profile_id = current_profile_id

        self.info_label = QLabel()
        self.info_label.setWordWrap(True)
        self.profile_combo = QComboBox()
        self.refresh_button = QPushButton()
        self.refresh_button.clicked.connect(self._reload_profiles)
        self.target_row_label = QLabel()

        row = QHBoxLayout()
        row.addWidget(self.profile_combo, 1)
        row.addWidget(self.refresh_button)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        self.buttons = buttons

        layout = QVBoxLayout(self)
        layout.addWidget(self.info_label)
        form = QFormLayout()
        form.addRow(self.target_row_label, row)
        layout.addLayout(form)
        layout.addWidget(buttons)

        self._apply_language()
        self._reload_profiles()

    def _apply_language(self) -> None:
        self.setWindowTitle(tr(self.language, "dialog.english_input.title"))
        self.info_label.setText(tr(self.language, "dialog.english_input.info"))
        self.target_row_label.setText(tr(self.language, "dialog.english_input.target"))
        self.refresh_button.setText(tr(self.language, "buttons.refresh_profiles"))
        self.buttons.button(QDialogButtonBox.Ok).setText(tr(self.language, "common.ok"))
        self.buttons.button(QDialogButtonBox.Cancel).setText(tr(self.language, "common.cancel"))

    def _reload_profiles(self) -> None:
        self.profile_combo.clear()
        self.profile_combo.addItem(tr(self.language, "common.select"), None)
        for profile in self._input_profiles.list_profiles():
            self.profile_combo.addItem(profile.display_name, profile.profile_id)
        for index in range(self.profile_combo.count()):
            if self.profile_combo.itemData(index) == self._preferred_profile_id:
                self.profile_combo.setCurrentIndex(index)
                break

    def selected_profile_id(self) -> str | None:
        return self.profile_combo.currentData()

    def accept(self) -> None:
        if not self.selected_profile_id():
            QMessageBox.warning(
                self,
                tr(self.language, "app.window_title"),
                tr(self.language, "messages.select_english_input_profile"),
            )
            return
        super().accept()


class CaptureOverlay(QDialog):
    def __init__(self, language: str = "en", parent=None) -> None:
        super().__init__(parent)
        self.language = normalize_ui_language(language)
        self.setModal(False)
        self.setWindowFlags(
            Qt.Tool
            | Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
            | Qt.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setFixedSize(250, 92)

        self.title_label = QLabel()
        self.title_label.setStyleSheet("font-weight: 600;")
        self.instructions_label = QLabel()
        self.instructions_label.setWordWrap(True)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.addWidget(self.title_label)
        layout.addWidget(self.instructions_label)
        self._apply_language()

    def _apply_language(self) -> None:
        self.setWindowTitle(tr(self.language, "groups.position_capture"))
        self.title_label.setText(tr(self.language, "groups.position_capture"))
        self.instructions_label.setText(tr(self.language, "capture.overlay_instructions"))

    def set_language(self, language: str) -> None:
        self.language = normalize_ui_language(language)
        self._apply_language()

    def show_for_capture(self, capture_label: str) -> None:
        self.title_label.setText(tr(self.language, "capture.overlay_title", label=capture_label))
        self._position_overlay()
        self.show()
        self.raise_()

    def contains_screen_point(self, x: int, y: int) -> bool:
        return self.isVisible() and self.frameGeometry().contains(QPoint(x, y))

    def _position_overlay(self) -> None:
        screen = QGuiApplication.primaryScreen()
        if screen is None:
            return
        geometry = screen.availableGeometry()
        self.move(geometry.right() - self.width() - 24, geometry.top() + 24)


class ExecutionCountdownDialog(QDialog):
    countdown_finished = Signal()
    countdown_cancelled = Signal()

    def __init__(self, language: str = "en", seconds: int = 3, parent=None) -> None:
        super().__init__(parent)
        self.language = normalize_ui_language(language)
        self._initial_seconds = seconds
        self._remaining_seconds = seconds
        self._finished = False
        self._cancelled_emitted = False

        self.setModal(False)
        self.setWindowFlags(Qt.Tool | Qt.WindowStaysOnTopHint | Qt.WindowTitleHint | Qt.CustomizeWindowHint | Qt.WindowCloseButtonHint)
        self.setFixedSize(320, 120)

        self.title_label = QLabel()
        self.title_label.setStyleSheet("font-weight: 600; font-size: 16px;")
        self.body_label = QLabel()
        self.body_label.setWordWrap(True)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)
        layout.addWidget(self.title_label)
        layout.addWidget(self.body_label)

        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self._tick)
        self._apply_language()

    def set_language(self, language: str) -> None:
        self.language = normalize_ui_language(language)
        self._apply_language()

    def start_countdown(self) -> None:
        self._finished = False
        self._cancelled_emitted = False
        self._remaining_seconds = self._initial_seconds
        self._apply_language()
        self._position_dialog()
        self.show()
        self.raise_()
        self.activateWindow()
        self._timer.start()

    def _tick(self) -> None:
        self._remaining_seconds -= 1
        if self._remaining_seconds <= 0:
            self._timer.stop()
            self._finished = True
            self.countdown_finished.emit()
            self.close()
            return
        self._apply_language()

    def _apply_language(self) -> None:
        self.setWindowTitle(tr(self.language, "dialog.countdown.title"))
        self.title_label.setText(tr(self.language, "dialog.countdown.title"))
        self.body_label.setText(
            tr(
                self.language,
                "dialog.countdown.body",
                seconds=self._remaining_seconds,
            )
        )

    def _position_dialog(self) -> None:
        screen = QGuiApplication.primaryScreen()
        if screen is None:
            return
        geometry = screen.availableGeometry()
        x = geometry.center().x() - (self.width() // 2)
        y = geometry.center().y() - (self.height() // 2)
        self.move(x, y)

    def closeEvent(self, event) -> None:
        if self._timer.isActive():
            self._timer.stop()
        if not self._finished and not self._cancelled_emitted:
            self._cancelled_emitted = True
            self.countdown_cancelled.emit()
        super().closeEvent(event)


class ExecutionReminderDialog(QDialog):
    def __init__(self, language: str = "en", parent=None) -> None:
        super().__init__(parent)
        self.language = normalize_ui_language(language)

        self.setModal(False)
        self.setWindowFlags(
            Qt.Tool
            | Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
            | Qt.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setFixedSize(260, 88)

        self.title_label = QLabel()
        self.title_label.setStyleSheet("font-weight: 600;")
        self.body_label = QLabel()
        self.body_label.setWordWrap(True)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.addWidget(self.title_label)
        layout.addWidget(self.body_label)
        self._apply_language()

    def set_language(self, language: str) -> None:
        self.language = normalize_ui_language(language)
        self._apply_language()

    def show_reminder(self) -> None:
        self._position_dialog()
        self.show()
        self.raise_()

    def hide_reminder(self) -> None:
        self.hide()

    def _apply_language(self) -> None:
        self.setWindowTitle(tr(self.language, "dialog.reminder.title"))
        self.title_label.setText(tr(self.language, "dialog.reminder.title"))
        self.body_label.setText(tr(self.language, "dialog.reminder.body"))

    def _position_dialog(self) -> None:
        screen = QGuiApplication.primaryScreen()
        if screen is None:
            return
        geometry = screen.availableGeometry()
        self.move(geometry.right() - self.width() - 24, geometry.top() + 24)

    def closeEvent(self, event) -> None:
        event.ignore()


class ExecutionCompactDialog(QDialog):
    stop_requested = Signal()
    restore_requested = Signal()

    def __init__(self, language: str = "en", parent=None) -> None:
        super().__init__(parent)
        self.language = normalize_ui_language(language)
        self.setModal(False)
        self.setWindowFlags(
            Qt.Tool
            | Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
        )
        self.resize(340, 176)
        self.setStyleSheet(
            """
            QDialog { background: #1f1f1f; color: #f2f2f2; border: 1px solid #6d6d6d; border-radius: 6px; }
            QLabel { color: #f2f2f2; }
            QPushButton { background: #4b4b4b; color: white; border: 1px solid #666666; border-radius: 4px; padding: 4px 8px; min-height: 24px; }
            QPushButton:hover { background: #5f6f7e; border: 1px solid #8fb4d9; }
            QPushButton:disabled { background: #3a3a3a; color: #8d8d8d; border: 1px solid #555555; }
            """
        )

        self.title_label = QLabel()
        self.title_label.setStyleSheet("font-size: 18px; font-weight: 700;")
        self.stage_title_label = QLabel()
        self.stage_value_label = QLabel("-")
        self.detail_title_label = QLabel()
        self.detail_value_label = QLabel("-")
        self.detail_value_label.setWordWrap(True)
        self.slot_title_label = QLabel()
        self.slot_value_label = QLabel("-")
        self.stop_button = QPushButton()
        self.restore_button = QPushButton()
        self.stop_button.clicked.connect(self.stop_requested.emit)
        self.restore_button.clicked.connect(self.restore_requested.emit)

        value_column = QVBoxLayout()
        value_column.setSpacing(4)
        value_column.addWidget(self.stage_title_label)
        value_column.addWidget(self.stage_value_label)
        value_column.addWidget(self.detail_title_label)
        value_column.addWidget(self.detail_value_label)
        value_column.addWidget(self.slot_title_label)
        value_column.addWidget(self.slot_value_label)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        buttons.addWidget(self.stop_button)
        buttons.addWidget(self.restore_button)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)
        layout.addWidget(self.title_label)
        layout.addLayout(value_column)
        layout.addLayout(buttons)

        self._apply_language()

    def set_language(self, language: str) -> None:
        self.language = normalize_ui_language(language)
        self._apply_language()

    def update_content(
        self,
        *,
        stage_text: str,
        detail_text: str,
        slot_text: str,
        stop_enabled: bool,
    ) -> None:
        self.stage_value_label.setText(stage_text or "-")
        self.detail_value_label.setText(detail_text or "-")
        self.slot_value_label.setText(slot_text or tr(self.language, "common.na"))
        self.stop_button.setEnabled(stop_enabled)

    def show_compact(self) -> None:
        self._position_dialog()
        self.show()
        self.raise_()
        self.activateWindow()

    def hide_compact(self) -> None:
        self.hide()

    def _apply_language(self) -> None:
        self.setWindowTitle(tr(self.language, "dialog.compact_execution.title"))
        self.title_label.setText(tr(self.language, "dialog.compact_execution.title"))
        self.stage_title_label.setText(tr(self.language, "labels.execution_stage"))
        self.detail_title_label.setText(tr(self.language, "labels.execution_detail"))
        self.slot_title_label.setText(tr(self.language, "labels.execution_current_slot"))
        self.stop_button.setText(tr(self.language, "buttons.stop"))
        self.restore_button.setText(tr(self.language, "buttons.restore_main_window"))

    def _position_dialog(self) -> None:
        screen = QGuiApplication.primaryScreen()
        if screen is None:
            return
        geometry = screen.availableGeometry()
        self.move(
            geometry.right() - self.width() - 18,
            geometry.bottom() - self.height() - 18,
        )
