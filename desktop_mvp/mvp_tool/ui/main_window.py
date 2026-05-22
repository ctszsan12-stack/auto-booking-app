from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import os
import platform
from pathlib import Path
import shutil
import socket
import threading

from PySide6.QtCore import QByteArray, QObject, QEvent, QSize, QThread, QTime, QTimer, Qt, Signal, Slot as QtSlot
from PySide6.QtGui import QCloseEvent, QColor, QFont, QIcon
from PySide6.QtWidgets import (
    QApplication,
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QPlainTextEdit,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QTimeEdit,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ..automation import FillAutomationService
from ..hotkey_capture import HotkeyCaptureService
from ..input_profiles import InputProfileService
from ..models import (
    AppSettings,
    ExecutionLog,
    ExecutionRun,
    PendingNightlySchedule,
    RunRecord,
    SlotPositions,
    utc_now_iso,
)
from ..scheduler import (
    ExecutionRequest,
    ExecutionWorker,
    SlotExecutionBundle,
    compute_nightly_schedule,
)
from ..storage import JsonStorage, Repository
from ..time_sync import TimeReferenceSnapshot, sync_hko_reference
from ..user_activity import UserActivityMonitor
from .dialogs import (
    CaptureOverlay,
    CredentialDialog,
    EnglishInputDialog,
    ExecutionCompactDialog,
    SlotDialog,
)
from .i18n import (
    normalize_ui_language,
    tr,
    translate_bool,
    translate_result_status,
    translate_runtime_message,
)
from . import resources_rc  # noqa: F401  # Registers qrc resources.


APP_DISPLAY_NAME = "催鍵幫v1.0"
CAPTURE_LABELS = {
    "anchor": '主頁"登入"',
    "account_field": "AC 欄位",
    "password_field": "PW 欄位",
    "login_button": "登入鍵",
}

SLOT_TABLE_ORDER_COLUMN = 0
SLOT_TABLE_SELECT_COLUMN = 1
SLOT_TABLE_USE_COLUMN = 2
SLOT_TABLE_LABEL_COLUMN = 3
SLOT_TABLE_CREDENTIAL_COLUMN = 4
SLOT_TABLE_HEADER_KEYS = (
    "table.slot.order",
    "table.slot.select",
    "table.slot.use",
    "table.slot.slot",
    "table.slot.mapped_credential",
)


def build_startup_checklist_body(
    ui_language: str,
    settings: AppSettings,
    english_label: str | None,
) -> str:
    normalized_language = normalize_ui_language(ui_language)
    not_configured = tr(normalized_language, "status.not_configured")
    return tr(
        normalized_language,
        "dialog.startup_checklist.body",
        device=settings.device_label or not_configured,
        ui_language=tr(normalized_language, f"language.{normalized_language}"),
        english=english_label or not_configured,
    )
SLOT_ROW_ENABLED_COLOR = "#223128"
SLOT_ROW_DISABLED_COLOR = "#252525"
PENDING_SCHEDULE_TERMINAL_STATUSES = {"completed", "partial", "failed", "expired"}
RECENT_RESULTS_HEADERS = (
    "table.recent.time",
    "table.recent.type",
    "table.recent.result",
    "table.recent.duration",
    "table.recent.note",
)


def pending_schedule_has_expired(reference_now: datetime, login_at: datetime) -> bool:
    return reference_now >= login_at


def pending_schedule_should_clear_after_finish(
    active_mode: str | None,
    run: ExecutionRun | None,
) -> bool:
    return (
        active_mode == "schedule_nightly"
        and run is not None
        and run.status in PENDING_SCHEDULE_TERMINAL_STATUSES
    )


@dataclass(frozen=True)
class PreflightState:
    windows_language_ready: bool
    english_input_ready: bool
    scaling_ready: bool
    account_config_ready: bool
    coordinate_capture_ready: bool
    can_schedule: bool
    reason: str = ""


def build_preflight_state(
    *,
    has_schedule_target: bool,
    has_checked_slots: bool,
    english_input_ready: bool,
    account_errors: list[str],
    coordinate_errors: list[str],
    hko_ready: bool,
) -> PreflightState:
    account_ready = has_checked_slots and not account_errors
    coordinate_ready = has_checked_slots and not coordinate_errors
    reason = ""
    if not has_schedule_target:
        reason = "messages.schedule_target_required"
    elif not has_checked_slots:
        reason = "messages.check_slot_before_run"
    elif not english_input_ready:
        reason = "messages.configure_valid_english"
    elif not hko_ready:
        reason = "messages.sync_hko_first"
    elif account_errors:
        reason = account_errors[0]
    elif coordinate_errors:
        reason = coordinate_errors[0]
    return PreflightState(
        windows_language_ready=True,
        english_input_ready=english_input_ready,
        scaling_ready=True,
        account_config_ready=account_ready,
        coordinate_capture_ready=coordinate_ready,
        can_schedule=not reason,
        reason=reason,
    )


def build_app_stylesheet() -> str:
    return """
    QMainWindow, QWidget#appRoot {
        background: #202020;
        color: #E6E6E6;
        font-family: "Microsoft JhengHei UI", "Microsoft YaHei UI", "Segoe UI Variable", "Segoe UI";
        font-size: 12pt;
    }
    QTabWidget::pane {
        background: #202020;
        border-top: 1px solid #3a3a3a;
    }
    QTabBar::tab {
        background: #252525;
        color: #DCDCDC;
        border: 1px solid #3c3c3c;
        border-bottom: none;
        border-top-left-radius: 5px;
        border-top-right-radius: 5px;
        padding: 8px 22px;
        margin-right: 2px;
        font-weight: 600;
    }
    QTabBar::tab:selected {
        background: #303030;
        color: #FFFFFF;
    }
    QTabBar::tab:hover {
        background: #353535;
    }
    QScrollArea {
        background: #202020;
        border: none;
    }
    QGroupBox {
        background: #242424;
        border: 1px solid #3E3E3E;
        border-radius: 5px;
        margin-top: 12px;
        padding: 12px 12px 10px 12px;
        font-weight: 650;
    }
    QGroupBox::title {
        subcontrol-origin: margin;
        left: 12px;
        top: 0px;
        padding: 0 6px;
        color: #DDEEFF;
        background: #202020;
    }
    QFrame[frameRole="surface"] {
        background: #2A2A2A;
        border: 1px solid #3F3F3F;
        border-radius: 5px;
    }
    QFrame#runStatusBanner {
        background: #242424;
        border: 1px solid #3E3E3E;
        border-radius: 5px;
    }
    QLabel#timeValue, QLabel#hkoInlineValue {
        color: #FFFFFF;
        font-family: "Consolas";
        font-size: 22pt;
        font-weight: 700;
    }
    QLabel#runReadyValue {
        color: #EAEAEA;
        font-size: 12pt;
        font-weight: 650;
    }
    QLabel[role="muted"] {
        color: #C8C8C8;
    }
    QLabel[role="metric"] {
        color: #EDEDED;
        font-weight: 650;
    }
    QLabel[role="coordinate"] {
        background: #2E2E2E;
        border: 1px solid #555555;
        border-radius: 4px;
        color: #FFFFFF;
        font-family: "Consolas";
        padding: 5px 8px;
    }
    QPushButton, QToolButton {
        background: #4A4A4A;
        color: #F1F1F1;
        border: 1px solid #666666;
        border-radius: 4px;
        padding: 6px 12px;
        min-height: 30px;
        font-weight: 600;
    }
    QPushButton:hover, QToolButton:hover {
        background: #565656;
        border-color: #7A7A7A;
    }
    QPushButton:pressed, QToolButton:pressed {
        background: #3E3E3E;
    }
    QPushButton:disabled, QToolButton:disabled {
        background: #353535;
        border-color: #444444;
        color: #777777;
    }
    QPushButton[variant="primary"] {
        background: #0E72C8;
        border-color: #0E72C8;
        color: #FFFFFF;
    }
    QPushButton[variant="primary"]:hover {
        background: #1683E0;
        border-color: #1683E0;
    }
    QPushButton[variant="success"] {
        background: #256D3F;
        border-color: #2F8551;
        color: #FFFFFF;
    }
    QPushButton[variant="success"]:hover {
        background: #2F8551;
        border-color: #3BA766;
    }
    QPushButton[variant="danger"] {
        background: #D13438;
        border-color: #D13438;
        color: #FFFFFF;
    }
    QPushButton[variant="danger"]:hover {
        background: #C42B1C;
        border-color: #C42B1C;
    }
    QPushButton[variant="danger-outline"] {
        background: #343434;
        color: #FFB4AB;
        border-color: #8B3A32;
    }
    QPushButton[variant="danger-outline"]:hover {
        background: #47302E;
        border-color: #B14A40;
    }
    QPushButton[variant="subtle"] {
        background: #343434;
        border-color: #4A4A4A;
        color: #E5E5E5;
    }
    QPushButton[variant="subtle"]:hover {
        background: #404040;
        border-color: #5A5A5A;
    }
    QLineEdit, QSpinBox, QTimeEdit, QComboBox {
        background: #2E2E2E;
        color: #F2F2F2;
        border: 1px solid #666666;
        border-radius: 4px;
        padding: 5px 8px;
        min-height: 30px;
    }
    QLineEdit:focus, QSpinBox:focus, QTimeEdit:focus, QComboBox:focus {
        border: 1px solid #2D8CFF;
    }
    QTableWidget {
        background: #252525;
        alternate-background-color: #2C2C2C;
        color: #E6E6E6;
        border: 1px solid #3F3F3F;
        border-radius: 4px;
        gridline-color: #3F3F3F;
        selection-background-color: #3F6D8F;
        selection-color: #FFFFFF;
    }
    QHeaderView::section {
        background: #2B2B2B;
        color: #F1F1F1;
        border: none;
        border-right: 1px solid #3F3F3F;
        border-bottom: 1px solid #3F3F3F;
        padding: 7px;
        font-weight: 650;
    }
    QCheckBox {
        color: #E6E6E6;
        spacing: 8px;
        padding: 2px;
    }
    QCheckBox::indicator {
        width: 16px;
        height: 16px;
        border-radius: 4px;
        border: 1px solid #8A8A8A;
        background: #2E2E2E;
    }
    QCheckBox::indicator:checked {
        background: #107C10;
        border: 1px solid #107C10;
    }
    QPlainTextEdit#logPanel {
        background: #111111;
        color: #EDEDED;
        border: 1px solid #2D2D2D;
        border-radius: 8px;
        font-family: "Consolas";
        font-size: 12px;
        padding: 8px;
    }
    """


def set_button_variant(button: QPushButton | QToolButton, variant: str) -> None:
    button.setProperty("variant", variant)
    button.style().unpolish(button)
    button.style().polish(button)


def icon(path: str) -> QIcon:
    return QIcon(f":/icons/{path}.svg")


class OptionalTimeEdit(QWidget):
    value_changed = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        self.enabled_checkbox = QCheckBox()
        self.enabled_checkbox.setToolTip("Enable time")
        self.time_edit = QTimeEdit()
        self.time_edit.setDisplayFormat("HH:mm:ss")
        self.time_edit.setTime(QTime(7, 0, 0))
        self.time_edit.setKeyboardTracking(False)
        self.clear_button = QToolButton()
        self.clear_button.setText("×")
        self.clear_button.setToolTip("Clear time")
        self.clear_button.setFixedWidth(30)
        layout.addWidget(self.enabled_checkbox)
        layout.addWidget(self.time_edit, 1)
        layout.addWidget(self.clear_button)
        self.enabled_checkbox.toggled.connect(self._set_configured)
        self.time_edit.timeChanged.connect(lambda _time: self.value_changed.emit())
        self.clear_button.clicked.connect(lambda: self.setText(""))
        self._set_configured(True)

    def setText(self, value: str) -> None:
        value = (value or "").strip()
        self.enabled_checkbox.blockSignals(True)
        self.time_edit.blockSignals(True)
        if value:
            parsed = QTime.fromString(value, "HH:mm:ss")
            if not parsed.isValid():
                parsed = QTime.fromString(value, "H:mm:ss")
            if not parsed.isValid():
                parsed = QTime(7, 0, 0)
            self.enabled_checkbox.setChecked(True)
            self.time_edit.setTime(parsed)
        else:
            self.enabled_checkbox.setChecked(False)
        self.time_edit.blockSignals(False)
        self.enabled_checkbox.blockSignals(False)
        self._set_configured(self.enabled_checkbox.isChecked())
        self.value_changed.emit()

    def text(self) -> str:
        if not self.enabled_checkbox.isChecked():
            return ""
        return self.time_edit.time().toString("HH:mm:ss")

    def is_configured(self) -> bool:
        return bool(self.text())

    def _set_configured(self, configured: bool) -> None:
        self.time_edit.setEnabled(configured)
        self.value_changed.emit()


class UseToggleButton(QPushButton):
    toggled_for_slot = Signal(str, bool)

    def __init__(self, slot_id: str, language: str, checked: bool, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.slot_id = slot_id
        self.language = language
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setChecked(checked)
        self.setMinimumWidth(58)
        self.toggled.connect(self._emit_toggle)
        self._apply_visual_state()

    def set_language(self, language: str) -> None:
        self.language = language
        self._apply_visual_state()

    def set_checked_state(self, checked: bool) -> None:
        previous = self.blockSignals(True)
        self.setChecked(checked)
        self.blockSignals(previous)
        self._apply_visual_state()

    def _emit_toggle(self, checked: bool) -> None:
        self._apply_visual_state()
        self.toggled_for_slot.emit(self.slot_id, checked)

    def _apply_visual_state(self) -> None:
        enabled = self.isChecked()
        text_key = "common.on" if enabled else "common.off"
        background = "#2E7048" if enabled else "#464646"
        border = "#5E9F76" if enabled else "#767676"
        self.setText(tr(self.language, text_key))
        self.setStyleSheet(
            f"""
            QPushButton {{
                background: {background};
                border: 1px solid {border};
                border-radius: 12px;
                color: white;
                font-weight: 700;
                padding: 2px 10px;
                min-height: 22px;
            }}
            QPushButton:hover {{
                background: {background};
                border: 1px solid {border};
            }}
            """
        )


def mask_account_value(account: str) -> str:
    value = (account or "").strip()
    if len(value) <= 3:
        return value
    return f"{value[:3]}***"


class TimeSyncSignals(QObject):
    check_completed = Signal(object)
    failed = Signal(str)


class ReorderableTableWidget(QTableWidget):
    rows_reordered = Signal(list)

    def __init__(self, rows: int, columns: int, parent: QWidget | None = None) -> None:
        super().__init__(rows, columns, parent)
        self._drag_row: int | None = None
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.viewport().setAcceptDrops(True)
        self.setDropIndicatorShown(True)
        self.setDragDropMode(QAbstractItemView.InternalMove)
        self.setDragDropOverwriteMode(False)
        self.setDefaultDropAction(Qt.MoveAction)

    def mousePressEvent(self, event) -> None:
        self._drag_row = self.indexAt(event.position().toPoint()).row()
        super().mousePressEvent(event)

    def dropEvent(self, event) -> None:
        source_row = self._drag_row if self._drag_row is not None else self.currentRow()
        self._drag_row = None
        if source_row < 0:
            event.ignore()
            return

        target_row = self._drop_row(event.position().toPoint())
        if target_row < 0:
            target_row = self.rowCount()
        if target_row > source_row:
            target_row -= 1
        if target_row == source_row:
            event.acceptProposedAction()
            return

        self._move_row(source_row, target_row)
        event.acceptProposedAction()
        self.viewport().update()
        self.repaint()
        ordered_ids = self.row_ids()
        QTimer.singleShot(0, lambda ordered_ids=ordered_ids: self.rows_reordered.emit(ordered_ids))

    def row_ids(self) -> list[str]:
        ordered_ids: list[str] = []
        for row in range(self.rowCount()):
            item_id = self._row_id(row)
            if item_id:
                ordered_ids.append(str(item_id))
        return ordered_ids

    def _row_id(self, row: int) -> str | None:
        for column in range(self.columnCount()):
            item = self.item(row, column)
            if item is None:
                continue
            data = item.data(Qt.UserRole)
            if data:
                return str(data)
        return None

    def _drop_row(self, point) -> int:
        index = self.indexAt(point)
        if not index.isValid():
            return self.rowCount()
        rect = self.visualRect(index)
        if point.y() - rect.top() > rect.height() / 2:
            return index.row() + 1
        return index.row()

    def _move_row(self, source_row: int, target_row: int) -> None:
        if source_row == target_row:
            return
        current_column = max(0, self.currentColumn())
        source_height = self.rowHeight(source_row)
        row_items = [
            self.item(source_row, column).clone() if self.item(source_row, column) is not None else None
            for column in range(self.columnCount())
        ]
        row_widgets = [self.cellWidget(source_row, column) for column in range(self.columnCount())]
        self.blockSignals(True)
        self.setUpdatesEnabled(False)
        for column, widget in enumerate(row_widgets):
            if widget is not None:
                self.removeCellWidget(source_row, column)
        self.removeRow(source_row)
        target_row = min(max(target_row, 0), self.rowCount())
        self.insertRow(target_row)
        self.setRowHeight(target_row, source_height)
        for column, item in enumerate(row_items):
            if item is not None:
                self.setItem(target_row, column, item)
        for column, widget in enumerate(row_widgets):
            if widget is not None:
                self.setCellWidget(target_row, column, widget)
        self.selectRow(target_row)
        self.setCurrentCell(target_row, min(current_column, self.columnCount() - 1))
        self.setUpdatesEnabled(True)
        self.viewport().update()
        self.blockSignals(False)


class RunRecordDialog(QDialog):
    def __init__(
        self,
        run: ExecutionRun | None,
        settings: AppSettings,
        existing_record: RunRecord | None = None,
        language: str = "en",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.run = run
        self.settings = settings
        self.existing_record = existing_record
        self.language = normalize_ui_language(language)
        self.resize(560, 420)
        self.setModal(False)

        layout = QVBoxLayout(self)
        grid = QGridLayout()
        self.device_edit = QLineEdit(existing_record.device_label if existing_record else settings.device_label)
        self.lead_value = QLabel(str(existing_record.lead_time_ms if existing_record else settings.lead_time_ms))
        self.interval_value = QLabel(str(existing_record.click_interval_ms if existing_record else settings.click_interval_ms))
        self.result_status_combo = QComboBox()
        self.ranking_value_spin = QSpinBox()
        self.ranking_value_spin.setRange(-1, 999999)
        self.ranking_value_spin.setValue(existing_record.ranking_value if existing_record and existing_record.ranking_value is not None else -1)
        self.trouble_edit = QTextEdit(existing_record.trouble_issues if existing_record else "")
        self.fastest_edit = QLineEdit(existing_record.fastest_position_label if existing_record else "")
        self.ranking_edit = QLineEdit(existing_record.ranking_note if existing_record else "")
        self.device_row_label = QLabel()
        self.lead_row_label = QLabel()
        self.interval_row_label = QLabel()
        self.result_row_label = QLabel()
        self.rank_row_label = QLabel()
        self.trouble_row_label = QLabel()
        self.fastest_row_label = QLabel()
        self.note_row_label = QLabel()

        grid.addWidget(self.device_row_label, 0, 0)
        grid.addWidget(self.device_edit, 0, 1)
        grid.addWidget(self.lead_row_label, 1, 0)
        grid.addWidget(self.lead_value, 1, 1)
        grid.addWidget(self.interval_row_label, 2, 0)
        grid.addWidget(self.interval_value, 2, 1)
        grid.addWidget(self.result_row_label, 3, 0)
        grid.addWidget(self.result_status_combo, 3, 1)
        grid.addWidget(self.rank_row_label, 4, 0)
        grid.addWidget(self.ranking_value_spin, 4, 1)
        grid.addWidget(self.trouble_row_label, 5, 0)
        grid.addWidget(self.trouble_edit, 5, 1)
        grid.addWidget(self.fastest_row_label, 6, 0)
        grid.addWidget(self.fastest_edit, 6, 1)
        grid.addWidget(self.note_row_label, 7, 0)
        grid.addWidget(self.ranking_edit, 7, 1)
        layout.addLayout(grid)

        self.buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        layout.addWidget(self.buttons)
        self._apply_language()

    def _apply_language(self) -> None:
        current_value = self.result_status_combo.currentData()
        self.setWindowTitle(tr(self.language, "dialog.run_record.title"))
        self.device_row_label.setText(tr(self.language, "dialog.run_record.device"))
        self.lead_row_label.setText(tr(self.language, "dialog.run_record.lead_time_ms"))
        self.interval_row_label.setText(tr(self.language, "dialog.run_record.click_interval_ms"))
        self.result_row_label.setText(tr(self.language, "dialog.run_record.result"))
        self.rank_row_label.setText(tr(self.language, "dialog.run_record.rank"))
        self.trouble_row_label.setText(tr(self.language, "dialog.run_record.trouble_issues"))
        self.fastest_row_label.setText(tr(self.language, "dialog.run_record.fastest_position"))
        self.note_row_label.setText(tr(self.language, "dialog.run_record.ranking_note"))
        self.result_status_combo.blockSignals(True)
        self.result_status_combo.clear()
        self.result_status_combo.addItem(tr(self.language, "dialog.run_record.result_success"), "success")
        self.result_status_combo.addItem(tr(self.language, "dialog.run_record.result_partial"), "partial")
        self.result_status_combo.addItem(tr(self.language, "dialog.run_record.result_miss"), "miss")
        preferred_value = current_value or (
            self.existing_record.result_status if self.existing_record else "success"
        )
        index = self.result_status_combo.findData(preferred_value)
        self.result_status_combo.setCurrentIndex(index if index >= 0 else 0)
        self.result_status_combo.blockSignals(False)
        self.ranking_value_spin.setSpecialValueText(tr(self.language, "common.na"))
        self.buttons.button(QDialogButtonBox.Save).setText(tr(self.language, "buttons.save_record"))
        self.buttons.button(QDialogButtonBox.Cancel).setText(tr(self.language, "buttons.skip"))

    def set_language(self, language: str) -> None:
        self.language = normalize_ui_language(language)
        self._apply_language()

    def build_record(self) -> RunRecord:
        ranking_value = self.ranking_value_spin.value() if self.ranking_value_spin.value() >= 0 else None
        if self.existing_record is not None:
            return RunRecord(
                id=self.existing_record.id,
                run_id=self.existing_record.run_id,
                recorded_at=self.existing_record.recorded_at,
                device_label=self.device_edit.text().strip(),
                lead_time_ms=self.existing_record.lead_time_ms,
                click_interval_ms=self.existing_record.click_interval_ms,
                result_status=str(self.result_status_combo.currentData()),
                ranking_value=ranking_value,
                trouble_issues=self.trouble_edit.toPlainText().strip(),
                fastest_position_label=self.fastest_edit.text().strip(),
                ranking_note=self.ranking_edit.text().strip(),
            )
        return RunRecord.create(
            run_id=self.run.id if self.run is not None else None,
            device_label=self.device_edit.text().strip(),
            lead_time_ms=self.settings.lead_time_ms,
            click_interval_ms=self.settings.click_interval_ms,
            result_status=str(self.result_status_combo.currentData()),
            ranking_value=ranking_value,
            trouble_issues=self.trouble_edit.toPlainText().strip(),
            fastest_position_label=self.fastest_edit.text().strip(),
            ranking_note=self.ranking_edit.text().strip(),
        )


class MainWindow(QMainWindow):
    def __init__(self, repo: Repository | None = None) -> None:
        super().__init__()
        app_root = Path(__file__).resolve().parents[2]
        self.repo = repo or Repository(JsonStorage(app_root=app_root))
        self.ui_language = normalize_ui_language(self.repo.state.app_settings.ui_language)
        self.validation_service = FillAutomationService()
        self.input_profiles = InputProfileService()
        self.capture_service = HotkeyCaptureService(cancel_key="Esc")
        self.capture_overlay = CaptureOverlay(language=self.ui_language)
        self.execution_compact_window = ExecutionCompactDialog(language=self.ui_language)
        self.user_activity_monitor = UserActivityMonitor()
        self.time_sync_signals = TimeSyncSignals()
        self.worker_thread: QThread | None = None
        self.execution_worker: ExecutionWorker | None = None
        self.execution_start_countdown_timer = QTimer(self)
        self.execution_start_countdown_timer.setInterval(1000)
        self.window_preferences_save_timer = QTimer(self)
        self.window_preferences_save_timer.setSingleShot(True)
        self.window_preferences_save_timer.setInterval(250)
        self.execution_running = False
        self.execution_starting = False
        self.hko_reference_snapshot: TimeReferenceSnapshot | None = None
        self.time_sync_running = False
        self.latest_countdown = "--:--:--.---"
        self.selected_slot_id: str | None = None
        self.record_dialog: RunRecordDialog | None = None
        self._loading_slot_table = False
        self._capture_restore_maximized = False
        self._armed_capture_key: str | None = None
        self._armed_capture_slot_id: str | None = None
        self._active_mode: str | None = None
        self._pending_execution_request: ExecutionRequest | None = None
        self._suppress_execution_activity = False
        self._capture_state_text = "Idle"
        self._countdown_remaining_seconds = 0
        self._compact_visible = False
        self._compact_restored_by_user = False
        self._main_hidden_for_compact = False
        self._current_execution_slot_label = ""
        self._last_execution_run: ExecutionRun | None = None
        self._restoring_window_geometry = False
        self._shutting_down = False

        self._build_ui()
        self._bind_signals()
        self.capture_service.set_capture_guard(self._can_accept_capture_point)
        self._load_settings_to_form()
        self._restore_window_preferences()
        self._apply_language()
        self.refresh_all()
        self._start_clock()
        QTimer.singleShot(200, self._check_time_sync)

    def _build_ui(self) -> None:
        root = QWidget()
        root.setObjectName("appRoot")
        root_layout = QVBoxLayout(root)
        root_layout.setContentsMargins(8, 8, 8, 8)
        root_layout.setSpacing(6)

        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(False)
        self.run_tab = self._build_run_tab()
        self.accounts_tab = self._build_accounts_tab()
        self.results_tab = self._build_results_tab()
        self.logs_tab = self._build_logs_tab()
        self.settings_tab = self._build_settings_tab()
        self._pages: list[tuple[QWidget, str, str]] = [
            (self.run_tab, "tabs.run", "run"),
            (self.accounts_tab, "tabs.accounts", "accounts"),
            (self.results_tab, "tabs.results", "results"),
            (self.logs_tab, "tabs.logs", "logs"),
            (self.settings_tab, "tabs.settings", "settings"),
        ]
        for page, key, _icon_name in self._pages:
            self.tabs.addTab(page, tr(self.ui_language, key))
        root_layout.addWidget(self.tabs, 1)
        self.setCentralWidget(root)
        self.setMinimumSize(960, 600)
        self.setStyleSheet(build_app_stylesheet())

    def _switch_page(self, index: int) -> None:
        if not hasattr(self, "tabs") or index < 0 or index >= self.tabs.count():
            return
        self.tabs.setCurrentIndex(index)

    def _build_run_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(10)

        time_panel = self._build_time_panel()
        layout.addWidget(time_panel, 0)

        run_content = QWidget()
        run_content.setMinimumHeight(270)
        run_content.setMaximumHeight(300)
        run_content.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        run_content_layout = QHBoxLayout(run_content)
        run_content_layout.setContentsMargins(0, 0, 0, 0)
        run_content_layout.setSpacing(10)
        run_content_layout.addWidget(self._build_slots_panel(), 0, Qt.AlignLeft)

        self.execution_scroll_area = QScrollArea()
        self.execution_scroll_area.setWidgetResizable(True)
        self.execution_scroll_area.setFrameShape(QFrame.NoFrame)
        self.execution_scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.execution_scroll_area.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        execution_panel = self._build_execution_panel()
        execution_panel.setMinimumWidth(290)
        self.execution_scroll_area.setWidget(execution_panel)
        self.execution_scroll_area.setMinimumWidth(320)
        self.execution_scroll_area.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        run_content_layout.addWidget(self.execution_scroll_area, 1)
        layout.addWidget(run_content, 0)

        recent_panel = self._build_recent_results_panel()
        recent_panel.setMinimumHeight(160)
        recent_panel.setMaximumHeight(220)
        layout.addWidget(recent_panel, 0)
        layout.addStretch(1)
        return page

    def _build_time_panel(self) -> QWidget:
        self.time_group = QGroupBox()
        self.time_group.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.time_group.setMinimumHeight(128)
        self.time_group.setMaximumHeight(170)
        grid = QGridLayout(self.time_group)
        grid.setContentsMargins(16, 18, 16, 14)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(8)
        self.current_time_label = QLabel("--:--:--.---")
        self.current_time_label.setObjectName("timeValue")
        self.countdown_label = QLabel(self.latest_countdown)
        self.countdown_label.setObjectName("timeValue")
        self.countdown_label.setStyleSheet("color: #8FD8FF;")
        self.status_value_label = QLabel()
        self.status_value_label.setProperty("role", "metric")
        self.time_note_label = QLabel()
        self.time_note_label.setWordWrap(True)
        self.time_note_label.setProperty("role", "muted")
        self.current_time_title_label = QLabel()
        self.countdown_title_label = QLabel()
        self.status_title_label = QLabel()
        self.hko_header_label = QLabel()
        self.hko_header_value_label = QLabel("--:--:--.---")
        self.hko_header_value_label.hide()

        self.fill_target_time_edit = OptionalTimeEdit()
        self.login_target_time_edit = OptionalTimeEdit()
        for time_edit in (self.fill_target_time_edit, self.login_target_time_edit):
            time_edit.setFixedWidth(190)
            time_edit.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.fill_target_time_edit.value_changed.connect(self._refresh_preflight)
        self.login_target_time_edit.value_changed.connect(self._refresh_preflight)
        self.fill_target_title_label = QLabel()
        self.login_target_title_label = QLabel()

        grid.addWidget(self.current_time_title_label, 0, 0)
        grid.addWidget(self.countdown_title_label, 0, 1)
        grid.addWidget(self.fill_target_title_label, 0, 2)
        grid.addWidget(self.login_target_title_label, 0, 3)
        grid.addWidget(self.current_time_label, 1, 0)
        grid.addWidget(self.countdown_label, 1, 1)
        grid.addWidget(self.fill_target_time_edit, 1, 2)
        grid.addWidget(self.login_target_time_edit, 1, 3)
        grid.addWidget(self.status_title_label, 2, 0)
        grid.addWidget(self.status_value_label, 2, 1, 1, 4)
        grid.addWidget(self.time_note_label, 3, 0, 1, 5)
        grid.setColumnStretch(0, 0)
        grid.setColumnStretch(1, 0)
        grid.setColumnStretch(2, 0)
        grid.setColumnStretch(3, 0)
        grid.setColumnStretch(4, 1)
        return self.time_group

    def _build_settings_panel(self) -> QWidget:
        self.settings_group = QGroupBox()
        grid = QGridLayout(self.settings_group)
        grid.setContentsMargins(16, 18, 16, 14)
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(8)
        self.device_label_edit = QLineEdit()
        self.lead_time_spin = QSpinBox()
        self.lead_time_spin.setRange(0, 300000)
        self.lead_time_spin.setSingleStep(50)
        self.click_interval_spin = QSpinBox()
        self.click_interval_spin.setRange(0, 10000)
        self.click_interval_spin.setSingleStep(10)
        self.settings_lead_time_spin = self.lead_time_spin
        self.settings_click_interval_spin = self.click_interval_spin
        self.dry_run_checkbox = QPushButton()
        self.record_next_run_checkbox = QPushButton(self.settings_group)
        self.dry_run_checkbox.setCheckable(True)
        self.record_next_run_checkbox.setCheckable(True)
        self.english_target_status_label = QLabel()
        self.configure_input_button = QPushButton()
        self.language_status_label = QLabel()
        self.toggle_language_button = QPushButton()
        self.check_time_button = QPushButton()
        self.save_settings_button = QPushButton()
        self.hko_sync_status_label = QLabel()
        self.system_environment_label = QLabel()
        self.system_environment_label.setWordWrap(True)
        self.system_environment_label.setProperty("role", "muted")
        self.device_label_title_label = QLabel()
        self.settings_lead_time_title_label = QLabel()
        self.settings_click_interval_title_label = QLabel()
        self.english_input_title_label = QLabel()
        self.language_title_label = QLabel()
        self.hko_sync_title_label = QLabel()
        self.system_environment_title_label = QLabel()

        grid.addWidget(self.device_label_title_label, 0, 0)
        grid.addWidget(self.device_label_edit, 0, 1, 1, 4)
        grid.addWidget(self.settings_lead_time_title_label, 0, 5)
        grid.addWidget(self.lead_time_spin, 0, 6)
        grid.addWidget(self.settings_click_interval_title_label, 1, 0)
        grid.addWidget(self.click_interval_spin, 1, 1, 1, 4)
        grid.addWidget(self.dry_run_checkbox, 1, 5)
        self.record_next_run_checkbox.hide()
        grid.addWidget(self.english_input_title_label, 2, 0)
        grid.addWidget(self.english_target_status_label, 2, 1, 1, 3)
        grid.addWidget(self.configure_input_button, 2, 6)
        grid.addWidget(self.language_title_label, 3, 0)
        grid.addWidget(self.language_status_label, 3, 1, 1, 3)
        grid.addWidget(self.toggle_language_button, 3, 6)
        grid.addWidget(self.hko_sync_title_label, 4, 0)
        grid.addWidget(self.hko_sync_status_label, 4, 1, 1, 4)
        grid.addWidget(self.check_time_button, 4, 6)
        grid.addWidget(self.system_environment_title_label, 5, 0)
        grid.addWidget(self.system_environment_label, 5, 1, 1, 6)
        grid.addWidget(self.save_settings_button, 6, 6)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(2, 1)
        grid.setColumnStretch(3, 1)
        grid.setColumnStretch(4, 1)
        return self.settings_group

    def _build_slots_panel(self) -> QWidget:
        self.slot_group = QGroupBox()
        self.slot_group.setFixedWidth(600)
        self.slot_group.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Expanding)
        slot_layout = QVBoxLayout(self.slot_group)
        self.slot_table = ReorderableTableWidget(0, 5)
        self.slot_table.setMinimumWidth(0)
        self.slot_table.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Expanding)
        self.slot_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.slot_table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.slot_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.slot_table.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.slot_table.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.slot_table.verticalHeader().setVisible(False)
        header = self.slot_table.horizontalHeader()
        header.setMinimumSectionSize(42)
        header.setSectionResizeMode(0, QHeaderView.Fixed)
        header.setSectionResizeMode(1, QHeaderView.Fixed)
        header.setSectionResizeMode(2, QHeaderView.Fixed)
        header.setSectionResizeMode(3, QHeaderView.Fixed)
        header.setSectionResizeMode(4, QHeaderView.Fixed)
        self.slot_table.setColumnWidth(0, 50)
        self.slot_table.setColumnWidth(1, 58)
        self.slot_table.setColumnWidth(2, 64)
        self.slot_table.itemSelectionChanged.connect(self._on_slot_selected)
        self.slot_table.itemChanged.connect(self._on_slot_item_changed)
        self.slot_table.rows_reordered.connect(self._on_slot_rows_reordered)
        slot_layout.addWidget(self.slot_table, 1)

        slot_buttons = QHBoxLayout()
        self.add_slot_button = QPushButton()
        self.edit_slot_button = QPushButton()
        self.delete_slot_button = QPushButton()
        self.add_slot_button.clicked.connect(self._add_slot)
        self.edit_slot_button.clicked.connect(self._edit_slot)
        self.delete_slot_button.clicked.connect(self._delete_slot)
        slot_buttons.addWidget(self.add_slot_button)
        slot_buttons.addWidget(self.edit_slot_button)
        slot_buttons.addWidget(self.delete_slot_button)
        slot_layout.addLayout(slot_buttons)
        return self.slot_group

    def _build_credentials_panel(self) -> QWidget:
        self.credential_group = QGroupBox()
        credential_layout = QVBoxLayout(self.credential_group)
        self.credential_table = ReorderableTableWidget(0, 5)
        self.credential_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.credential_table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.credential_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.credential_table.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.credential_table.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        credential_header = self.credential_table.horizontalHeader()
        credential_header.setMinimumSectionSize(64)
        credential_header.setSectionResizeMode(QHeaderView.Interactive)
        credential_header.setStretchLastSection(True)
        self.credential_table.verticalHeader().setVisible(False)
        self.credential_table.setColumnWidth(0, 58)
        self.credential_table.setColumnWidth(3, 160)
        self.credential_table.rows_reordered.connect(self._on_credential_rows_reordered)
        credential_buttons = QHBoxLayout()
        credential_buttons.setSpacing(8)
        self.add_credential_button = QPushButton()
        self.edit_credential_button = QPushButton()
        self.delete_credential_button = QPushButton()
        self.add_credential_button.setIcon(icon("accounts"))
        self.edit_credential_button.setIcon(icon("settings"))
        self.delete_credential_button.setIcon(icon("error"))
        self.add_credential_button.clicked.connect(self._add_credential)
        self.edit_credential_button.clicked.connect(self._edit_credential)
        self.delete_credential_button.clicked.connect(self._delete_credential)
        credential_buttons.addWidget(self.add_credential_button)
        credential_buttons.addWidget(self.edit_credential_button)
        credential_buttons.addWidget(self.delete_credential_button)
        credential_buttons.addStretch(1)
        credential_layout.addLayout(credential_buttons)
        credential_layout.addWidget(self.credential_table)
        return self.credential_group

    def _build_capture_panel(self) -> QWidget:
        self.capture_group = QGroupBox()
        layout = QVBoxLayout(self.capture_group)
        layout.setSpacing(8)
        self.capture_slot_label = QLabel()
        self.capture_slot_label.setProperty("role", "metric")
        self.capture_status_label = QLabel()
        self.capture_status_label.setProperty("role", "muted")
        self.capture_helper_label = QLabel()
        self.capture_helper_label.setWordWrap(True)
        self.capture_helper_label.setProperty("role", "muted")
        slot_row = QHBoxLayout()
        slot_title = QLabel(tr(self.ui_language, "groups.position_capture"))
        slot_row.addWidget(slot_title)
        slot_row.addWidget(self.capture_slot_label, 1)
        layout.addLayout(slot_row)
        layout.addWidget(self.capture_status_label)

        capture_grid = QGridLayout()
        capture_grid.setColumnStretch(0, 1)
        capture_grid.setHorizontalSpacing(8)
        capture_grid.setVerticalSpacing(7)
        self.position_labels: dict[str, QLabel] = {}
        self.position_x_labels: dict[str, QLabel] = {}
        self.position_y_labels: dict[str, QLabel] = {}
        self.capture_name_labels: dict[str, QLabel] = {}
        self.capture_buttons: dict[str, QPushButton] = {}
        row_index = 0
        for capture_key in CAPTURE_LABELS:
            button = QPushButton()
            button.setIcon(icon("crosshair"))
            button.clicked.connect(lambda _=False, key=capture_key: self._arm_capture(key))
            name_label = QLabel()
            x_label = QLabel("-")
            y_label = QLabel("-")
            for value_label in (x_label, y_label):
                value_label.setProperty("role", "coordinate")
                value_label.setMinimumWidth(78)
                value_label.setAlignment(Qt.AlignCenter)
            capture_grid.addWidget(button, row_index, 0)
            capture_grid.addWidget(x_label, row_index, 1)
            capture_grid.addWidget(y_label, row_index, 2)
            self.capture_buttons[capture_key] = button
            self.capture_name_labels[capture_key] = name_label
            self.position_labels[capture_key] = x_label
            self.position_x_labels[capture_key] = x_label
            self.position_y_labels[capture_key] = y_label
            row_index += 1
        layout.addLayout(capture_grid)

        self.clear_positions_button = QPushButton()
        self.clear_positions_button.clicked.connect(self._clear_positions)
        footer = QHBoxLayout()
        self.capture_count_label = QLabel()
        self.capture_count_label.setProperty("role", "muted")
        footer.addWidget(self.clear_positions_button)
        footer.addStretch(1)
        footer.addWidget(self.capture_count_label)
        layout.addLayout(footer)
        layout.addWidget(self.capture_helper_label)
        layout.addStretch(1)
        return self.capture_group

    def _build_execution_panel(self) -> QWidget:
        self.execution_group = QGroupBox()
        execution_layout = QVBoxLayout(self.execution_group)
        execution_layout.setSpacing(10)
        self.execution_note_label = QLabel()
        self.execution_note_label.setWordWrap(True)
        self.execution_note_label.setProperty("role", "muted")
        self.execution_status_label = QLabel()
        self.execution_status_label.setProperty("role", "metric")
        self.pending_schedule_label = QLabel()
        self.pending_schedule_label.setWordWrap(True)
        self.pending_schedule_label.setProperty("role", "muted")
        self.run_lead_time_title_label = QLabel()
        self.run_click_interval_title_label = QLabel()
        self.fill_now_button = QPushButton()
        self.login_now_button = QPushButton()
        self.schedule_nightly_button = QPushButton()
        self.cancel_pending_button = QPushButton()
        self.stop_button = QPushButton()
        self.stop_button.setEnabled(False)
        set_button_variant(self.schedule_nightly_button, "primary")
        set_button_variant(self.stop_button, "danger-outline")
        set_button_variant(self.fill_now_button, "subtle")
        set_button_variant(self.login_now_button, "subtle")
        set_button_variant(self.cancel_pending_button, "subtle")

        self.fill_now_button.clicked.connect(self._start_fill_now)
        self.login_now_button.clicked.connect(self._start_login_now)
        self.schedule_nightly_button.clicked.connect(self._schedule_nightly)
        self.cancel_pending_button.clicked.connect(self._cancel_pending_schedule)
        self.stop_button.clicked.connect(self._stop_execution)
        self.run_buttons = [
            self.fill_now_button,
            self.login_now_button,
            self.schedule_nightly_button,
            self.cancel_pending_button,
        ]

        execution_layout.addWidget(self.execution_status_label)
        execution_layout.addWidget(self.execution_note_label)
        for button in (
            self.fill_now_button,
            self.login_now_button,
            self.schedule_nightly_button,
            self.cancel_pending_button,
            self.stop_button,
        ):
            button.setMinimumHeight(42)
            button.setMaximumWidth(520)
            button.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            execution_layout.addWidget(button)
        execution_layout.addWidget(self.pending_schedule_label)
        execution_layout.addWidget(self._build_capture_panel())
        execution_layout.addStretch(1)
        return self.execution_group

    def _build_recent_results_panel(self) -> QWidget:
        self.recent_results_group = QGroupBox()
        self.recent_results_group.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        layout = QVBoxLayout(self.recent_results_group)
        self.recent_results_table = QTableWidget(0, len(RECENT_RESULTS_HEADERS))
        self.recent_results_table.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.recent_results_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.recent_results_table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.recent_results_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.recent_results_table.setAlternatingRowColors(True)
        self.recent_results_table.setWordWrap(False)
        self.recent_results_table.verticalHeader().setVisible(False)
        self.recent_results_table.verticalHeader().setDefaultSectionSize(34)
        self.recent_results_table.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.recent_results_table.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        header = self.recent_results_table.horizontalHeader()
        header.setMinimumSectionSize(70)
        header.setSectionResizeMode(0, QHeaderView.Fixed)
        header.setSectionResizeMode(1, QHeaderView.Fixed)
        header.setSectionResizeMode(2, QHeaderView.Fixed)
        header.setSectionResizeMode(3, QHeaderView.Fixed)
        header.setSectionResizeMode(4, QHeaderView.Stretch)
        self.recent_results_table.setColumnWidth(0, 190)
        self.recent_results_table.setColumnWidth(1, 130)
        self.recent_results_table.setColumnWidth(2, 120)
        self.recent_results_table.setColumnWidth(3, 120)
        self.recent_results_table.setMinimumHeight(150)
        layout.addWidget(self.recent_results_table)
        return self.recent_results_group

    def _build_accounts_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        self.credentials_summary_label = QLabel()
        layout.addWidget(self.credentials_summary_label)
        layout.addWidget(self._build_credentials_panel(), 1)
        return page

    def _build_settings_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setFrameShape(QFrame.NoFrame)
        scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        scroll_area.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        content = QWidget()
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(6, 6, 6, 6)
        content_layout.addWidget(self._build_settings_panel())
        content_layout.addStretch(1)
        scroll_area.setWidget(content)
        layout.addWidget(scroll_area, 1)
        return page

    def _build_results_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        self.records_summary_label = QLabel()
        self.records_device_filter = QComboBox()
        self.records_device_filter.currentIndexChanged.connect(self._refresh_records_table)
        self.records_table = QTableWidget(0, 10)
        self.records_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.records_table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.records_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.records_table.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.records_table.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        records_header = self.records_table.horizontalHeader()
        records_header.setMinimumSectionSize(72)
        records_header.setSectionResizeMode(QHeaderView.Interactive)
        records_header.setStretchLastSection(True)
        self.records_table.verticalHeader().setVisible(False)
        for column, width in enumerate((58, 140, 90, 90, 110, 80, 130, 180, 180, 190)):
            self.records_table.setColumnWidth(column, width)
        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        self.open_record_button = QPushButton()
        self.edit_record_button = QPushButton()
        self.delete_record_button = QPushButton()
        self.open_record_button.setIcon(icon("results"))
        self.edit_record_button.setIcon(icon("settings"))
        self.delete_record_button.setIcon(icon("error"))
        self.open_record_button.clicked.connect(self._open_selected_record)
        self.edit_record_button.clicked.connect(self._edit_selected_record)
        self.delete_record_button.clicked.connect(self._delete_selected_record)
        buttons.addWidget(self.records_summary_label, 1)
        buttons.addWidget(self.records_device_filter)
        buttons.addWidget(self.open_record_button)
        buttons.addWidget(self.edit_record_button)
        buttons.addWidget(self.delete_record_button)
        layout.addLayout(buttons)
        layout.addWidget(self.records_table, 1)
        return page

    def _build_logs_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        self.log_panel = QPlainTextEdit()
        self.log_panel.setObjectName("logPanel")
        self.log_panel.setReadOnly(True)
        self.log_panel.setFont(QFont("Consolas", 10))
        self.clear_logs_button = QPushButton()
        self.clear_logs_button.setIcon(icon("error"))
        self.clear_logs_button.clicked.connect(self._clear_logs)
        toolbar = QHBoxLayout()
        toolbar.addStretch(1)
        toolbar.addWidget(self.clear_logs_button)
        layout.addLayout(toolbar)
        layout.addWidget(self.log_panel, 1)
        return page

    def _bind_signals(self) -> None:
        self.check_time_button.clicked.connect(self._check_time_sync)
        self.save_settings_button.clicked.connect(self._save_settings_clicked)
        self.configure_input_button.clicked.connect(self._configure_english_input)
        self.toggle_language_button.clicked.connect(self._toggle_language)
        self.time_sync_signals.check_completed.connect(self._on_time_sync_completed)
        self.time_sync_signals.failed.connect(self._on_time_sync_failed)
        self.capture_service.state_changed.connect(self._on_capture_state_changed)
        self.capture_service.capture_confirmed.connect(self._on_capture_confirmed)
        self.capture_service.capture_cancelled.connect(self._on_capture_cancelled)
        self.capture_service.capture_error.connect(self._on_capture_error)
        self.execution_start_countdown_timer.timeout.connect(self._tick_execution_start_countdown)
        self.window_preferences_save_timer.timeout.connect(self._persist_window_preferences)
        self.execution_compact_window.stop_requested.connect(self._stop_or_cancel_execution)
        self.execution_compact_window.restore_requested.connect(self._restore_main_window_from_compact)
        self.user_activity_monitor.activity_detected.connect(self._on_user_activity_detected)
        self.dry_run_checkbox.toggled.connect(lambda _checked: self._update_toggle_button_texts())
        self.record_next_run_checkbox.toggled.connect(lambda _checked: self._update_toggle_button_texts())
        self.lead_time_spin.valueChanged.connect(lambda value: self._sync_spin_value(self.settings_lead_time_spin, value))
        self.click_interval_spin.valueChanged.connect(lambda value: self._sync_spin_value(self.settings_click_interval_spin, value))
        self.settings_lead_time_spin.valueChanged.connect(lambda value: self._sync_spin_value(self.lead_time_spin, value))
        self.settings_click_interval_spin.valueChanged.connect(lambda value: self._sync_spin_value(self.click_interval_spin, value))
        self.configure_input_button.clicked.connect(lambda: self._refresh_preflight())

    @staticmethod
    def _sync_spin_value(target: QSpinBox, value: int) -> None:
        if target.value() == value:
            return
        previous = target.blockSignals(True)
        target.setValue(value)
        target.blockSignals(previous)

    def _capture_label(self, capture_key: str) -> str:
        return tr(self.ui_language, f"capture.{capture_key}")

    def _set_ui_language(self, language: str) -> None:
        language = normalize_ui_language(language)
        if self.ui_language == language:
            return
        self.ui_language = language
        settings = self.repo.state.app_settings
        settings.ui_language = self.ui_language
        self.repo.set_app_settings(settings)
        self._apply_language()
        self.refresh_all()

    def _on_language_combo_changed(self, _index: int) -> None:
        if not hasattr(self, "language_combo"):
            return
        language = self.language_combo.currentData()
        if language:
            self._set_ui_language(str(language))

    def _toggle_language(self) -> None:
        self._set_ui_language("zh" if self.ui_language == "en" else "en")

    @QtSlot(str)
    def _on_capture_state_changed(self, state: str) -> None:
        self._capture_state_text = state
        self.capture_status_label.setText(translate_runtime_message(self.ui_language, state))

    def refresh_all(self) -> None:
        self._refresh_slot_table()
        self._refresh_credential_table()
        self._refresh_position_labels()
        self._refresh_logs()
        self._refresh_records_view()
        self._refresh_recent_results_table()
        self._refresh_pending_schedule_label()
        self._refresh_english_target_status()
        self._refresh_hko_sync_status()
        self._refresh_system_environment()
        self._refresh_preflight()

    def _load_settings_to_form(self) -> None:
        settings = self.repo.state.app_settings
        self.ui_language = normalize_ui_language(settings.ui_language)
        self.fill_target_time_edit.setText(settings.fill_target_time)
        self.login_target_time_edit.setText(settings.login_target_time)
        self.device_label_edit.setText(settings.device_label)
        self.lead_time_spin.setValue(settings.lead_time_ms)
        self.click_interval_spin.setValue(settings.click_interval_ms)
        self.settings_lead_time_spin.setValue(settings.lead_time_ms)
        self.settings_click_interval_spin.setValue(settings.click_interval_ms)
        self.dry_run_checkbox.setChecked(settings.dry_run)
        self.record_next_run_checkbox.setChecked(True)
        self._apply_language()

    def _restore_window_preferences(self) -> None:
        settings = self.repo.state.app_settings
        self._restoring_window_geometry = True
        geometry_restored = False
        try:
            if settings.window_geometry_b64:
                geometry_bytes = QByteArray.fromBase64(settings.window_geometry_b64.encode("ascii"))
                geometry_restored = not geometry_bytes.isEmpty() and self.restoreGeometry(geometry_bytes)
            if not geometry_restored:
                screen = self.screen() or QApplication.primaryScreen()
                if screen is not None:
                    geometry = screen.availableGeometry()
                    width = min(max(980, int(geometry.width() * 0.68)), 1180)
                    height = min(max(640, int(geometry.height() * 0.70)), 760)
                    self.resize(width, height)
                    self.move(
                        geometry.center().x() - (width // 2),
                        geometry.center().y() - (height // 2),
                    )
            if settings.window_is_maximized:
                self.setWindowState(self.windowState() | Qt.WindowMaximized)
        finally:
            self._restoring_window_geometry = False
        QTimer.singleShot(0, self._apply_slot_table_layout)

    def _persist_window_preferences(self, force: bool = False) -> None:
        if self._restoring_window_geometry or (self._shutting_down and not force):
            return
        settings = self.repo.state.app_settings
        geometry_bytes = bytes(self.saveGeometry().toBase64()).decode("ascii")
        settings.window_geometry_b64 = geometry_bytes
        settings.window_is_maximized = self.isMaximized()
        settings.run_splitter_sizes = []
        settings.middle_splitter_sizes = []
        self.repo.set_app_settings(settings)

    def _schedule_window_preferences_save(self) -> None:
        if self._restoring_window_geometry or self._shutting_down:
            return
        self.window_preferences_save_timer.start()

    def _apply_slot_table_layout(self) -> None:
        available_width = max(0, self.slot_table.viewport().width())
        if available_width <= 0:
            return
        layout_width = min(available_width, 560)
        fixed_total = (
            self.slot_table.columnWidth(SLOT_TABLE_ORDER_COLUMN)
            + self.slot_table.columnWidth(SLOT_TABLE_SELECT_COLUMN)
            + self.slot_table.columnWidth(SLOT_TABLE_USE_COLUMN)
        )
        remaining = max(340, layout_width - fixed_total - 12)
        slot_width = max(160, int(remaining * 0.44))
        credential_width = max(190, remaining - slot_width)
        self.slot_table.setColumnWidth(SLOT_TABLE_LABEL_COLUMN, slot_width)
        self.slot_table.setColumnWidth(SLOT_TABLE_CREDENTIAL_COLUMN, credential_width)

    def _show_compact_execution(self) -> None:
        self._compact_visible = True
        self.execution_compact_window.show_compact()
        if self.isVisible() and not self.isMinimized():
            self._main_hidden_for_compact = True
            self.hide()

    def _hide_compact_execution(self) -> None:
        self._compact_visible = False
        self.execution_compact_window.hide_compact()

    def _restore_main_window(self) -> None:
        if self._shutting_down:
            return
        self._main_hidden_for_compact = False
        if self.isMinimized():
            self.showNormal()
        else:
            self.show()
        if self.repo.state.app_settings.window_is_maximized:
            self.showMaximized()
        self.raise_()
        self.activateWindow()

    @QtSlot()
    def _restore_main_window_from_compact(self) -> None:
        if self.execution_running or self.execution_starting:
            self._compact_restored_by_user = True
        self._hide_compact_execution()
        self._restore_main_window()

    def _exit_execution_compact_mode(self) -> None:
        self._hide_compact_execution()
        self._compact_restored_by_user = False
        if not self.isVisible():
            self._restore_main_window()

    def _detail_for_stage(self, stage: str | None) -> str:
        if self.execution_starting:
            return tr(
                self.ui_language,
                "dialog.countdown.body",
                seconds=max(1, self._countdown_remaining_seconds),
            )
        if stage in {"waiting_fill", "waiting_login"}:
            countdown = self.latest_countdown
            if countdown == "--:--:--.---" and self._last_execution_run is not None:
                countdown = (
                    self._last_execution_run.fill_target_at
                    if stage == "waiting_fill"
                    else self._last_execution_run.login_target_at
                ) or tr(self.ui_language, "common.na")
            return tr(self.ui_language, "messages.compact_waiting_detail", countdown=countdown)
        if stage == "filling":
            return tr(self.ui_language, "messages.compact_filling_detail")
        if stage == "logging_in":
            return tr(self.ui_language, "messages.compact_logging_in_detail")
        if stage == "stopped":
            return tr(self.ui_language, "messages.execution_stopped")
        if self._last_execution_run is not None and self._last_execution_run.message:
            return translate_runtime_message(self.ui_language, self._last_execution_run.message)
        return translate_runtime_message(self.ui_language, "Idle")

    def _stage_text_for_compact(self, stage: str | None) -> str:
        if self.execution_starting:
            return tr(self.ui_language, "status.pending")
        stage_key = {
            "waiting_fill": "status.waiting_fill",
            "waiting_login": "status.waiting_login",
            "filling": "status.filling",
            "logging_in": "status.logging_in",
        }.get(stage or "", stage or "Idle")
        return tr(self.ui_language, stage_key) if stage_key.startswith("status.") else translate_runtime_message(self.ui_language, stage_key)

    def _update_execution_compact_display(self) -> None:
        if not (self.execution_running or self.execution_starting or self._compact_visible):
            return
        stage = "pending"
        if self._last_execution_run is not None:
            stage = self._last_execution_run.stage
        elif self.execution_starting:
            stage = "pending"
        self.execution_compact_window.update_content(
            stage_text=self._stage_text_for_compact(stage),
            detail_text=self._detail_for_stage(stage),
            slot_text=self._current_execution_slot_label or tr(self.ui_language, "common.na"),
            stop_enabled=self.execution_running or self.execution_starting,
        )

    def _save_settings_from_form(self, require_schedule_target: bool = False) -> bool:
        fill_time = self.fill_target_time_edit.text().strip()
        login_time = self.login_target_time_edit.text().strip()
        reference_now = self.hko_reference_snapshot.estimated_datetime_now() if self.hko_reference_snapshot else datetime.now().astimezone()
        try:
            compute_nightly_schedule(fill_time, login_time, reference_now)
        except ValueError as exc:
            if str(exc) == "schedule_target_required" and not require_schedule_target:
                pass
            else:
                self._warn(str(exc))
                return False

        current_settings = self.repo.state.app_settings
        settings = AppSettings(
            fill_target_time=fill_time,
            login_target_time=login_time,
            lead_time_ms=self.lead_time_spin.value(),
            click_interval_ms=self.click_interval_spin.value(),
            dry_run=self.dry_run_checkbox.isChecked(),
            record_next_run=True,
            device_label=self.device_label_edit.text().strip(),
            english_target_profile=current_settings.english_target_profile,
            ui_language=self.ui_language,
            window_geometry_b64=current_settings.window_geometry_b64,
            window_is_maximized=current_settings.window_is_maximized,
            run_splitter_sizes=[],
            middle_splitter_sizes=[],
        )
        self.repo.set_app_settings(settings)
        return True

    def _save_settings_clicked(self) -> None:
        if self._save_settings_from_form():
            self._append_log("info", "settings_saved")

    @staticmethod
    def _make_check_item(item_id: str, checked: bool = False) -> QTableWidgetItem:
        item = QTableWidgetItem()
        item.setFlags(
            Qt.ItemIsEnabled
            | Qt.ItemIsSelectable
            | Qt.ItemIsUserCheckable
            | Qt.ItemIsDragEnabled
        )
        item.setCheckState(Qt.Checked if checked else Qt.Unchecked)
        item.setData(Qt.UserRole, item_id)
        return item

    @staticmethod
    def _row_user_data(table: QTableWidget, row: int) -> str | None:
        if row < 0:
            return None
        for column in range(table.columnCount()):
            item = table.item(row, column)
            if item is None:
                continue
            value = item.data(Qt.UserRole)
            if value:
                return str(value)
        return None

    @staticmethod
    def _checked_ids(table: QTableWidget, column: int) -> list[str]:
        ids: list[str] = []
        for row in range(table.rowCount()):
            item = table.item(row, column)
            if item and item.checkState() == Qt.Checked:
                row_id = item.data(Qt.UserRole)
                if row_id:
                    ids.append(str(row_id))
        return ids

    def _make_use_toggle_button(self, slot_id: str, enabled: bool) -> UseToggleButton:
        button = UseToggleButton(slot_id, self.ui_language, enabled, parent=self.slot_table)
        button.toggled_for_slot.connect(self._on_slot_use_toggled)
        return button

    def _apply_slot_row_state(self, row: int, enabled: bool) -> None:
        background = QColor(SLOT_ROW_ENABLED_COLOR) if enabled else QColor(SLOT_ROW_DISABLED_COLOR)
        for column in range(self.slot_table.columnCount()):
            item = self.slot_table.item(row, column)
            if item is not None:
                item.setBackground(background)
        use_widget = self.slot_table.cellWidget(row, SLOT_TABLE_USE_COLUMN)
        if isinstance(use_widget, UseToggleButton):
            use_widget.set_checked_state(enabled)
        combo = self.slot_table.cellWidget(row, SLOT_TABLE_CREDENTIAL_COLUMN)
        if isinstance(combo, QComboBox):
            combo.setStyleSheet(
                "QComboBox { background: #2B2B2B; }"
                if enabled
                else "QComboBox { background: #262626; color: #AFAFAF; }"
            )

    def _refresh_slot_table(self) -> None:
        slots = self.repo.list_slots()
        self._loading_slot_table = True
        self.slot_table.setRowCount(len(slots))
        for row, slot in enumerate(slots):
            mapping = self.repo.get_mapping_for_slot(slot.slot_id)
            credential_id = mapping.credential_id if mapping else None

            order_item = QTableWidgetItem(str(row + 1))
            order_item.setData(Qt.UserRole, slot.slot_id)
            order_item.setTextAlignment(Qt.AlignCenter)
            self.slot_table.setItem(row, SLOT_TABLE_ORDER_COLUMN, order_item)

            select_item = self._make_check_item(slot.slot_id)
            self.slot_table.setItem(row, SLOT_TABLE_SELECT_COLUMN, select_item)

            use_item = QTableWidgetItem()
            use_item.setData(Qt.UserRole, slot.slot_id)
            use_item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsDragEnabled)
            self.slot_table.setItem(row, SLOT_TABLE_USE_COLUMN, use_item)
            self.slot_table.setCellWidget(
                row,
                SLOT_TABLE_USE_COLUMN,
                self._make_use_toggle_button(slot.slot_id, slot.selected_for_nightly),
            )

            label_item = QTableWidgetItem(slot.slot_label)
            label_item.setData(Qt.UserRole, slot.slot_id)
            self.slot_table.setItem(row, SLOT_TABLE_LABEL_COLUMN, label_item)

            credential_item = QTableWidgetItem()
            credential_item.setData(Qt.UserRole, slot.slot_id)
            credential_item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsDragEnabled)
            self.slot_table.setItem(row, SLOT_TABLE_CREDENTIAL_COLUMN, credential_item)
            self.slot_table.setCellWidget(
                row,
                SLOT_TABLE_CREDENTIAL_COLUMN,
                self._make_slot_mapping_combo(slot.slot_id, credential_id),
            )
            self._apply_slot_row_state(row, slot.selected_for_nightly)
        self._loading_slot_table = False
        self._restore_slot_selection()
        self._apply_slot_table_layout()
        self.slot_table.viewport().update()

    def _make_slot_mapping_combo(self, slot_id: str, current_credential_id: str | None) -> QComboBox:
        combo = QComboBox(parent=self.slot_table)
        combo.setMinimumWidth(160)
        combo.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        combo.addItem(tr(self.ui_language, "common.none"), None)
        for credential in self.repo.list_credentials():
            combo.addItem(credential.name, credential.credential_id)
        for index in range(combo.count()):
            if combo.itemData(index) == current_credential_id:
                combo.setCurrentIndex(index)
                break
        combo.currentIndexChanged.connect(
            lambda _index, slot_id=slot_id, combo=combo: self._slot_mapping_changed(slot_id, combo)
        )
        return combo

    def _refresh_credential_table(self) -> None:
        credentials = self.repo.list_credentials()
        self.credential_table.setRowCount(len(credentials))
        for row, credential in enumerate(credentials):
            delete_item = self._make_check_item(credential.credential_id)
            self.credential_table.setItem(row, 0, delete_item)
            values = [
                credential.name,
                mask_account_value(credential.ac),
            ]
            for column, value in enumerate(values, start=1):
                item = QTableWidgetItem(value)
                item.setData(Qt.UserRole, credential.credential_id)
                self.credential_table.setItem(row, column, item)
            password_item = QTableWidgetItem()
            password_item.setData(Qt.UserRole, credential.credential_id)
            password_item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsDragEnabled)
            self.credential_table.setItem(row, 3, password_item)
            self.credential_table.setCellWidget(row, 3, self._make_password_reveal_cell(credential.pw))
            protected_item = QTableWidgetItem(translate_bool(self.ui_language, bool(credential.pw)))
            protected_item.setData(Qt.UserRole, credential.credential_id)
            self.credential_table.setItem(row, 4, protected_item)
        if hasattr(self, "credentials_summary_label"):
            self.credentials_summary_label.setText(
                tr(self.ui_language, "messages.credentials_summary", count=len(credentials))
            )

    def _make_credential_operation_cell(self, credential_id: str) -> QWidget:
        cell = QWidget()
        layout = QHBoxLayout(cell)
        layout.setContentsMargins(4, 0, 4, 0)
        layout.setSpacing(4)
        edit_button = QToolButton()
        edit_button.setIcon(icon("settings"))
        edit_button.setToolTip("編輯")
        edit_button.clicked.connect(lambda _=False, credential_id=credential_id: self._edit_credential_by_id(credential_id))
        delete_button = QToolButton()
        delete_button.setIcon(icon("error"))
        delete_button.setToolTip("刪除")
        delete_button.clicked.connect(lambda _=False, credential_id=credential_id: self._delete_credential_by_ids([credential_id]))
        layout.addWidget(edit_button)
        layout.addWidget(delete_button)
        layout.addStretch(1)
        return cell

    def _make_password_reveal_cell(self, password: str) -> QWidget:
        cell = QWidget()
        layout = QHBoxLayout(cell)
        layout.setContentsMargins(4, 0, 4, 0)
        layout.setSpacing(4)
        label = QLabel("●●●●●●" if password else tr(self.ui_language, "common.na"))
        label.setMinimumWidth(72)
        button = QToolButton()
        button.setIcon(icon("eye"))
        button.setToolTip(tr(self.ui_language, "dialog.credential.show_password"))
        button.setCheckable(True)
        button.setEnabled(bool(password))
        button.toggled.connect(lambda checked, label=label, password=password: label.setText(password if checked else "●●●●●●"))
        layout.addWidget(label, 1)
        layout.addWidget(button)
        return cell

    def _refresh_position_labels(self) -> None:
        if not self.selected_slot_id:
            self.capture_slot_label.setText(tr(self.ui_language, "capture.no_slot_selected"))
            for label in list(self.position_x_labels.values()) + list(self.position_y_labels.values()):
                label.setText("-")
            self.capture_count_label.setText(tr(self.ui_language, "messages.capture_count", captured=0, total=4))
            self._refresh_selected_slot_status()
            return
        slot = self.repo.get_slot(self.selected_slot_id)
        positions = self.repo.get_positions(self.selected_slot_id)
        self.capture_slot_label.setText(
            slot.slot_label if slot else tr(self.ui_language, "capture.no_slot_selected")
        )
        mapping = {
            "anchor": (positions.anchor_x, positions.anchor_y),
            "account_field": (positions.account_field_x, positions.account_field_y),
            "password_field": (positions.password_field_x, positions.password_field_y),
            "login_button": (positions.login_button_x, positions.login_button_y),
        }
        for key, value in mapping.items():
            self.position_x_labels[key].setText("-" if value[0] is None else str(value[0]))
            self.position_y_labels[key].setText("-" if value[1] is None else str(value[1]))
        captured = sum(1 for value in mapping.values() if value[0] is not None and value[1] is not None)
        self.capture_count_label.setText(tr(self.ui_language, "messages.capture_count", captured=captured, total=4))
        self._refresh_selected_slot_status()

    def _refresh_selected_slot_status(self) -> None:
        if not hasattr(self, "mapping_combo"):
            return
        slot = self.repo.get_slot(self.selected_slot_id) if self.selected_slot_id else None
        positions = self.repo.get_positions(self.selected_slot_id) if self.selected_slot_id else None
        mapping = self.repo.get_mapping_for_slot(self.selected_slot_id) if self.selected_slot_id else None
        credential = self.repo.get_credential(mapping.credential_id) if mapping else None

        self.selected_slot_status_label.setText(slot.slot_label if slot else "-")
        self.mapping_combo.blockSignals(True)
        self.mapping_combo.clear()
        self.mapping_combo.addItem(tr(self.ui_language, "common.none"), None)
        for item in self.repo.list_credentials():
            self.mapping_combo.addItem(item.name, item.credential_id)
        if mapping:
            index = self.mapping_combo.findData(mapping.credential_id)
            self.mapping_combo.setCurrentIndex(index if index >= 0 else 0)
        self.mapping_combo.setEnabled(bool(slot))
        self.mapping_combo.blockSignals(False)

        mapping_ready = bool(credential)
        fill_ready = False
        login_ready = False
        if slot and positions:
            fill_ready, _message = self.validation_service.validate_fill(slot, credential, positions)
            login_ready, _message = self.validation_service.validate_login(slot, positions)
        yes = translate_bool(self.ui_language, True)
        no = translate_bool(self.ui_language, False)
        self.mapping_ready_label.setText(yes if mapping_ready else no)
        self.fill_ready_label.setText(yes if fill_ready else no)
        self.login_ready_label.setText(yes if login_ready else no)

    def _refresh_logs(self) -> None:
        lines = [f"[{item.timestamp}] {item.level.upper()} {item.message}" for item in self.repo.state.recent_logs]
        self.log_panel.setPlainText("\n".join(lines))

    def _refresh_records_view(self) -> None:
        current_value = self.records_device_filter.currentData()
        self.records_device_filter.blockSignals(True)
        self.records_device_filter.clear()
        self.records_device_filter.addItem(
            "All Devices" if self.ui_language == "en" else "全部裝置",
            "",
        )
        for device_label in sorted({item.device_label for item in self.repo.state.run_records if item.device_label}):
            self.records_device_filter.addItem(device_label, device_label)
        index = self.records_device_filter.findData(current_value)
        self.records_device_filter.setCurrentIndex(index if index >= 0 else 0)
        self.records_device_filter.blockSignals(False)
        self._refresh_records_table()

    def _refresh_records_table(self) -> None:
        selected_device = self.records_device_filter.currentData()
        records = list(self.repo.state.run_records)
        if selected_device:
            records = [item for item in records if item.device_label == selected_device]
        self.records_table.setRowCount(len(records))
        for row, record in enumerate(records):
            delete_item = self._make_check_item(record.id)
            self.records_table.setItem(row, 0, delete_item)
            values = [
                record.device_label,
                str(record.lead_time_ms),
                str(record.click_interval_ms),
                translate_result_status(self.ui_language, record.result_status),
                "--" if record.ranking_value is None else str(record.ranking_value),
                record.fastest_position_label,
                record.ranking_note,
                record.trouble_issues,
                record.recorded_at,
            ]
            for column, value in enumerate(values, start=1):
                item = QTableWidgetItem(value)
                item.setData(Qt.UserRole, record.id)
                self.records_table.setItem(row, column, item)
        if not records:
            self.records_summary_label.setText(tr(self.ui_language, "messages.records_none"))
        else:
            latest = records[0]
            self.records_summary_label.setText(
                tr(
                    self.ui_language,
                    "messages.records_summary",
                    count=len(records),
                    recorded_at=latest.recorded_at,
                    lead_time_ms=latest.lead_time_ms,
                    click_interval_ms=latest.click_interval_ms,
                )
            )

    def _refresh_recent_results_table(self) -> None:
        if not hasattr(self, "recent_results_table"):
            return
        runs = list(self.repo.state.execution_runs[:8])
        self.recent_results_table.setRowCount(len(runs))
        for row, run in enumerate(runs):
            started_at = run.started_at or run.ended_at or tr(self.ui_language, "common.na")
            duration = self._duration_text(run.started_at, run.ended_at)
            result_text = translate_runtime_message(self.ui_language, run.status)
            values = [
                started_at,
                run.mode,
                result_text,
                duration,
                run.message or run.stage or tr(self.ui_language, "common.na"),
            ]
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setToolTip(value)
                if column == 2:
                    item.setIcon(self._status_icon(run.status))
                self.recent_results_table.setItem(row, column, item)
            self.recent_results_table.setRowHeight(row, 34)

    def _duration_text(self, started_at: str | None, ended_at: str | None) -> str:
        if not started_at or not ended_at:
            return tr(self.ui_language, "common.na")
        try:
            started = datetime.fromisoformat(started_at)
            ended = datetime.fromisoformat(ended_at)
        except ValueError:
            return tr(self.ui_language, "common.na")
        milliseconds = max(0, int((ended - started).total_seconds() * 1000))
        if milliseconds >= 1000:
            return f"{milliseconds / 1000:.1f}s"
        return f"{milliseconds}ms"

    def _status_icon(self, status: str) -> QIcon:
        normalized = status.lower()
        if normalized == "completed" or normalized == "success":
            return icon("check")
        if normalized in {"failed", "expired", "stopped", "miss"}:
            return icon("error")
        if normalized == "partial":
            return icon("warning")
        return icon("clock")

    def _refresh_system_environment(self) -> None:
        if not hasattr(self, "system_environment_label"):
            return
        screen = self.screen() or QApplication.primaryScreen()
        scaling = "--"
        if screen is not None:
            scaling = f"{round(screen.devicePixelRatio() * 100)}%"
        adb_path = os.environ.get("ADB_PATH") or shutil.which("adb") or tr(self.ui_language, "status.not_configured")
        self.system_environment_label.setText(
            "\n".join(
                [
                    f"{tr(self.ui_language, 'labels.machine_name')}: {socket.gethostname()}",
                    f"{tr(self.ui_language, 'labels.os_version')}: {platform.platform()}",
                    f"{tr(self.ui_language, 'labels.scaling')}: {scaling}",
                    f"{tr(self.ui_language, 'labels.state_path')}: {self.repo.storage.state_path}",
                    f"{tr(self.ui_language, 'labels.adb_path')}: {adb_path}",
                ]
            )
        )

    def _refresh_preflight(self) -> None:
        if not hasattr(self, "preflight_checkboxes"):
            return
        fill_configured = self.fill_target_time_edit.is_configured()
        login_configured = self.login_target_time_edit.is_configured()
        selected_slots = self.repo.list_selected_slots()
        account_errors: list[str] = []
        coordinate_errors: list[str] = []
        if selected_slots:
            for slot in selected_slots:
                mapping = self.repo.get_mapping_for_slot(slot.slot_id)
                credential = self.repo.get_credential(mapping.credential_id) if mapping else None
                positions = self.repo.get_positions(slot.slot_id)
                if fill_configured:
                    ready, message = self.validation_service.validate_fill(slot, credential, positions)
                    if not ready:
                        translated = translate_runtime_message(self.ui_language, message)
                        if "credential" in message.lower() or "account" in message.lower() or "password" in message.lower():
                            account_errors.append(translated)
                        else:
                            coordinate_errors.append(translated)
                if login_configured:
                    ready, message = self.validation_service.validate_login(slot, positions)
                    if not ready:
                        coordinate_errors.append(translate_runtime_message(self.ui_language, message))
        english_ready = self.input_profiles.profile_exists(self.repo.state.app_settings.english_target_profile)
        state = build_preflight_state(
            has_schedule_target=fill_configured or login_configured,
            has_checked_slots=bool(selected_slots),
            english_input_ready=english_ready,
            account_errors=account_errors,
            coordinate_errors=coordinate_errors,
            hko_ready=self.hko_reference_snapshot is not None,
        )
        checkbox_values = {
            "windows_language": state.windows_language_ready,
            "english_input": state.english_input_ready,
            "screen_scaling": state.scaling_ready,
            "account_config": state.account_config_ready,
            "coordinate_capture": state.coordinate_capture_ready,
        }
        checkbox_labels = {
            "windows_language": "Windows 語言",
            "english_input": "英文輸入設定",
            "screen_scaling": "螢幕縮放建議",
            "account_config": "帳號配置",
            "coordinate_capture": "座標擷取完成",
        }
        for key, checkbox in self.preflight_checkboxes.items():
            checkbox.setText(checkbox_labels[key])
            checkbox.setChecked(checkbox_values[key])
        can_enable_schedule = (
            state.account_config_ready
            and state.coordinate_capture_ready
            and state.can_schedule
            and not self.execution_running
            and not self.execution_starting
        )
        self.schedule_nightly_button.setEnabled(can_enable_schedule)
        if state.can_schedule:
            self.preflight_status_label.setText(tr(self.ui_language, "messages.preflight_ready"))
            self.schedule_nightly_button.setToolTip("")
        else:
            reason = tr(self.ui_language, state.reason) if state.reason.startswith("messages.") else state.reason
            self.preflight_status_label.setText(tr(self.ui_language, "messages.preflight_blocked", reason=reason))
            self.schedule_nightly_button.setToolTip(reason)

    def _refresh_pending_schedule_label(self) -> None:
        pending = self.repo.state.pending_schedule
        if pending is None:
            self.pending_schedule_label.setText(tr(self.ui_language, "messages.pending_schedule_none"))
            return
        self.pending_schedule_label.setText(
            tr(
                self.ui_language,
                "messages.pending_schedule_summary",
                fill_at=pending.fill_at or tr(self.ui_language, "common.na"),
                login_at=pending.login_at or tr(self.ui_language, "common.na"),
                slot_count=len(pending.target_slot_ids),
            )
        )

    def _refresh_english_target_status(self) -> None:
        target = self.repo.state.app_settings.english_target_profile
        label = self.input_profiles.label_for_profile(target)
        if target and label:
            self.english_target_status_label.setText(label)
        elif target:
            self.english_target_status_label.setText(
                tr(self.ui_language, "messages.english_target_unavailable", target=target)
            )
        else:
            self.english_target_status_label.setText(tr(self.ui_language, "status.not_configured"))

    def _refresh_hko_sync_status(self) -> None:
        if not hasattr(self, "hko_sync_status_label"):
            return
        if self.time_sync_running:
            self.hko_sync_status_label.setText(tr(self.ui_language, "status.syncing"))
        elif self.hko_reference_snapshot is None:
            self.hko_sync_status_label.setText(tr(self.ui_language, "status.not_configured"))
        else:
            self.hko_sync_status_label.setText(
                tr(
                    self.ui_language,
                    "messages.hko_synced_at",
                    synced_at=self.hko_reference_snapshot.synced_at_iso,
                )
            )

    def _restore_slot_selection(self) -> None:
        if self.slot_table.rowCount() == 0:
            self.selected_slot_id = None
            return
        if self.selected_slot_id:
            for row in range(self.slot_table.rowCount()):
                if self._slot_id_for_row(row) == self.selected_slot_id:
                    self.slot_table.selectRow(row)
                    return
        self.slot_table.selectRow(0)
        self.selected_slot_id = self._slot_id_for_row(0)

    def _slot_id_for_row(self, row: int) -> str | None:
        return self._row_user_data(self.slot_table, row)

    def _checked_slot_delete_ids(self) -> list[str]:
        return self._checked_ids(self.slot_table, 1)

    def _checked_credential_delete_ids(self) -> list[str]:
        return self._checked_ids(self.credential_table, 0)

    def _checked_record_delete_ids(self) -> list[str]:
        return self._checked_ids(self.records_table, 0)

    def _require_checked_ids(self, table: QTableWidget, column: int, empty_message: str) -> list[str] | None:
        checked_ids = self._checked_ids(table, column)
        if checked_ids:
            return checked_ids
        self._warn(empty_message)
        return None

    def _require_single_checked_id(
        self,
        table: QTableWidget,
        column: int,
        empty_message: str,
        multiple_message: str,
    ) -> str | None:
        checked_ids = self._checked_ids(table, column)
        if not checked_ids:
            self._warn(empty_message)
            return None
        if len(checked_ids) != 1:
            self._warn(multiple_message)
            return None
        return checked_ids[0]

    def _on_slot_selected(self) -> None:
        slot_id = self._slot_id_for_row(self.slot_table.currentRow())
        if slot_id:
            self.selected_slot_id = slot_id
        self._refresh_position_labels()

    def _on_slot_item_changed(self, item: QTableWidgetItem) -> None:
        if self._loading_slot_table or item.column() != SLOT_TABLE_SELECT_COLUMN:
            return

    @QtSlot(str, bool)
    def _on_slot_use_toggled(self, slot_id: str, enabled: bool) -> None:
        if self._loading_slot_table:
            return
        slot = self.repo.get_slot(slot_id)
        if slot is None:
            return
        slot.selected_for_nightly = enabled
        self.repo.update_slot(slot)
        for row in range(self.slot_table.rowCount()):
            if self._slot_id_for_row(row) == slot_id:
                self._apply_slot_row_state(row, enabled)
                break
        self._refresh_preflight()

    @QtSlot(list)
    def _on_slot_rows_reordered(self, ordered_ids: list[str]) -> None:
        self.repo.reorder_slots(list(ordered_ids))
        QTimer.singleShot(0, self.refresh_all)

    @QtSlot(list)
    def _on_credential_rows_reordered(self, ordered_ids: list[str]) -> None:
        self.repo.reorder_credentials(list(ordered_ids))
        QTimer.singleShot(0, self.refresh_all)

    def _add_slot(self) -> None:
        dialog = SlotDialog(language=self.ui_language, parent=self)
        if dialog.exec():
            self.repo.add_slot(dialog.to_slot())
            self.refresh_all()

    def _edit_slot(self) -> None:
        slot_id = self._require_single_checked_id(
            self.slot_table,
            1,
            "messages.check_slot_first",
            "messages.check_exactly_one_slot",
        )
        slot = self.repo.get_slot(slot_id)
        if slot is None:
            return
        dialog = SlotDialog(slot=slot, language=self.ui_language, parent=self)
        if dialog.exec():
            self.repo.update_slot(dialog.to_slot())
            self.refresh_all()

    def _delete_slot(self) -> None:
        checked_slot_ids = self._require_checked_ids(
            self.slot_table,
            1,
            "messages.check_slot_first",
        )
        if checked_slot_ids is None:
            return
        if (
            QMessageBox.question(
                self,
                tr(self.ui_language, "confirm.delete_selected_title"),
                tr(
                    self.ui_language,
                    "confirm.delete_selected_body",
                    count=len(checked_slot_ids),
                ),
            )
            != QMessageBox.Yes
        ):
            return
        for slot_id in checked_slot_ids:
            if self.selected_slot_id == slot_id:
                self.selected_slot_id = None
            self.repo.delete_slot(slot_id)
        self.refresh_all()

    def _add_credential(self) -> None:
        dialog = CredentialDialog(language=self.ui_language, parent=self)
        if dialog.exec():
            self.repo.add_credential(dialog.to_credential())
            self.refresh_all()

    def _edit_credential(self) -> None:
        credential_id = self._require_single_checked_id(
            self.credential_table,
            0,
            "messages.check_credential_first",
            "messages.check_exactly_one_credential",
        )
        credential = self.repo.get_credential(credential_id)
        if credential is None:
            return
        dialog = CredentialDialog(credential=credential, language=self.ui_language, parent=self)
        if dialog.exec():
            self.repo.update_credential(dialog.to_credential())
            self.refresh_all()

    def _delete_credential(self) -> None:
        checked_credential_ids = self._require_checked_ids(
            self.credential_table,
            0,
            "messages.check_credential_first",
        )
        if checked_credential_ids is None:
            return
        if (
            QMessageBox.question(
                self,
                tr(self.ui_language, "confirm.delete_selected_title"),
                tr(
                    self.ui_language,
                    "confirm.delete_selected_body",
                    count=len(checked_credential_ids),
                ),
            )
            != QMessageBox.Yes
        ):
            return
        for credential_id in checked_credential_ids:
            self.repo.delete_credential(credential_id)
        self.refresh_all()

    def _slot_mapping_changed(self, slot_id: str, combo: QComboBox) -> None:
        if self._loading_slot_table:
            return
        self.repo.set_mapping(slot_id, combo.currentData())
        self.refresh_all()

    def _selected_slot_mapping_changed(self, _index: int) -> None:
        if not self.selected_slot_id or not hasattr(self, "mapping_combo"):
            return
        self.repo.set_mapping(self.selected_slot_id, self.mapping_combo.currentData())
        self.refresh_all()

    def _configure_english_input(self) -> bool:
        dialog = EnglishInputDialog(
            input_profiles=self.input_profiles,
            current_profile_id=self.repo.state.app_settings.english_target_profile,
            language=self.ui_language,
            parent=self,
        )
        if not dialog.exec():
            return False
        settings = self.repo.state.app_settings
        settings.english_target_profile = dialog.selected_profile_id()
        self.repo.set_app_settings(settings)
        self._append_log("info", f"english_input_profile_set {dialog.selected_profile_id()}")
        self._refresh_english_target_status()
        return True

    def _ensure_english_target_configured(self) -> bool:
        target = self.repo.state.app_settings.english_target_profile
        if self.input_profiles.profile_exists(target):
            return True
        if self.input_profiles.list_profiles():
            self._warn("messages.configure_valid_english")
            return self._configure_english_input()
        self._warn("messages.no_input_profiles")
        return False

    def _arm_capture(self, capture_key: str) -> None:
        if not self.selected_slot_id:
            self._warn("messages.select_slot_first")
            return
        if self.execution_running:
            self._warn("messages.stop_before_capture")
            return
        if self.capture_service.arm(capture_key):
            self._armed_capture_key = capture_key
            self._armed_capture_slot_id = self.selected_slot_id
            capture_label = self._capture_label(capture_key)
            self.capture_helper_label.setText(
                tr(self.ui_language, "notes.capture_active", label=capture_label)
            )
            self._set_capture_buttons_enabled(False)
            self.capture_overlay.show_for_capture(capture_label)
            self._capture_restore_maximized = self.isMaximized()
            self.hide()

    def _can_accept_capture_point(self, x: int, y: int) -> bool:
        return not self.capture_overlay.contains_screen_point(x, y)

    def _on_capture_confirmed(self, capture_key: str, x: int, y: int) -> None:
        if not self._armed_capture_slot_id:
            return
        positions = self.repo.get_positions(self._armed_capture_slot_id)
        if capture_key == "anchor":
            positions.anchor_x, positions.anchor_y = x, y
        elif capture_key == "account_field":
            positions.account_field_x, positions.account_field_y = x, y
        elif capture_key == "password_field":
            positions.password_field_x, positions.password_field_y = x, y
        elif capture_key == "login_button":
            positions.login_button_x, positions.login_button_y = x, y
        self.repo.update_positions(positions)
        self._clear_capture_state()
        self._append_log("info", f"captured_{capture_key} ({x}, {y})")
        self.refresh_all()

    def _on_capture_cancelled(self, capture_key: str) -> None:
        self._clear_capture_state()
        self._append_log("warn", f"capture_cancelled {capture_key}")

    def _on_capture_error(self, message: str) -> None:
        self._clear_capture_state()
        self._append_log("error", message)
        self._warn(message)

    def _clear_capture_state(self) -> None:
        self._armed_capture_key = None
        self._armed_capture_slot_id = None
        self.capture_helper_label.setText(tr(self.ui_language, "notes.capture_helper"))
        self.capture_overlay.hide()
        self._set_capture_buttons_enabled(True)
        if self._capture_restore_maximized:
            self.showMaximized()
        else:
            self.showNormal()
        self.raise_()
        self.activateWindow()

    def _set_capture_buttons_enabled(self, enabled: bool) -> None:
        for button in self.capture_buttons.values():
            button.setEnabled(enabled)

    def _clear_positions(self) -> None:
        if not self.selected_slot_id:
            self._warn("messages.select_slot_first")
            return
        self.repo.update_positions(SlotPositions(slot_id=self.selected_slot_id))
        self._append_log("info", f"positions_cleared {self.selected_slot_id}")
        self.refresh_all()

    def _clear_position(self, capture_key: str) -> None:
        if not self.selected_slot_id:
            self._warn("messages.select_slot_first")
            return
        positions = self.repo.get_positions(self.selected_slot_id)
        if capture_key == "anchor":
            positions.anchor_x = None
            positions.anchor_y = None
        elif capture_key == "account_field":
            positions.account_field_x = None
            positions.account_field_y = None
        elif capture_key == "password_field":
            positions.password_field_x = None
            positions.password_field_y = None
        elif capture_key == "login_button":
            positions.login_button_x = None
            positions.login_button_y = None
        self.repo.update_positions(positions)
        self._append_log("info", f"position_cleared {self.selected_slot_id} {capture_key}")
        self.refresh_all()

    def _checked_slot_ids(self) -> list[str]:
        return [slot.slot_id for slot in self.repo.list_selected_slots()]

    def _build_execution_request(
        self,
        mode: str,
        fill_target_at: datetime | None = None,
        login_target_at: datetime | None = None,
        slot_ids: list[str] | None = None,
    ) -> ExecutionRequest | None:
        bundles: list[SlotExecutionBundle] = []
        target_slot_ids = slot_ids if slot_ids is not None else self._checked_slot_ids()
        for slot_id in target_slot_ids:
            slot = self.repo.get_slot(slot_id)
            if slot is None:
                continue
            mapping = self.repo.get_mapping_for_slot(slot.slot_id)
            credential = self.repo.get_credential(mapping.credential_id) if mapping else None
            bundles.append(SlotExecutionBundle(slot=slot, credential=credential, positions=self.repo.get_positions(slot.slot_id)))
        if not bundles:
            return None
        return ExecutionRequest(
            mode=mode,
            settings=self.repo.state.app_settings,
            bundles=bundles,
            time_reference_snapshot=self.hko_reference_snapshot,
            fill_target_at=fill_target_at,
            login_target_at=login_target_at,
        )

    def _validation_messages_for_request(
        self,
        request: ExecutionRequest,
        require_fill: bool,
        require_login: bool,
    ) -> list[str]:
        messages: list[str] = []
        for bundle in request.bundles:
            if require_fill:
                ready, message = self.validation_service.validate_fill(
                    bundle.slot,
                    bundle.credential,
                    bundle.positions,
                )
                if not ready:
                    messages.append(translate_runtime_message(self.ui_language, message))
                    continue
            if require_login:
                ready, message = self.validation_service.validate_login(bundle.slot, bundle.positions)
                if not ready:
                    messages.append(translate_runtime_message(self.ui_language, message))
        return messages

    def _warn_missing_requirements(self, messages: list[str]) -> None:
        unique_messages = list(dict.fromkeys(messages))
        QMessageBox.warning(
            self,
            tr(self.ui_language, "messages.missing_requirements_title"),
            tr(
                self.ui_language,
                "messages.missing_requirements_body",
                items="\n".join(f"- {message}" for message in unique_messages),
            ),
        )

    def _start_fill_now(self) -> None:
        if self.execution_running or self.execution_starting:
            self._warn("messages.execution_already_running")
            return
        if not self._save_settings_from_form():
            return
        if not self._ensure_english_target_configured():
            return
        request = self._build_execution_request("fill_now")
        if request is None:
            self._warn("messages.check_slot_before_run")
            return
        missing = self._validation_messages_for_request(request, require_fill=True, require_login=False)
        if missing:
            self._warn_missing_requirements(missing)
            return
        self._start_execution_with_countdown(request)

    def _start_login_now(self) -> None:
        if self.execution_running or self.execution_starting:
            self._warn("messages.execution_already_running")
            return
        if not self._save_settings_from_form():
            return
        request = self._build_execution_request("login_now")
        if request is None:
            self._warn("messages.check_slot_before_run")
            return
        missing = self._validation_messages_for_request(request, require_fill=False, require_login=True)
        if missing:
            self._warn_missing_requirements(missing)
            return
        self._start_execution_with_countdown(request)

    def _schedule_nightly(self) -> None:
        if self.execution_running or self.execution_starting:
            self._warn("messages.execution_already_running")
            return
        if not self._save_settings_from_form(require_schedule_target=True):
            return
        if not self._ensure_english_target_configured():
            return
        if self.hko_reference_snapshot is None:
            self._warn("messages.sync_hko_first")
            return
        try:
            fill_at, login_at = compute_nightly_schedule(
                self.repo.state.app_settings.fill_target_time,
                self.repo.state.app_settings.login_target_time,
                self.hko_reference_snapshot.estimated_datetime_now(),
            )
        except ValueError as exc:
            self._warn(str(exc))
            return
        request = self._build_execution_request("schedule_nightly", fill_at, login_at)
        if request is None:
            self._warn("messages.check_slot_before_run")
            return
        missing = self._validation_messages_for_request(
            request,
            require_fill=fill_at is not None,
            require_login=login_at is not None,
        )
        if missing:
            self._warn_missing_requirements(missing)
            return
        pending = PendingNightlySchedule.create(
            fill_at=fill_at.isoformat(timespec="milliseconds") if fill_at else None,
            login_at=login_at.isoformat(timespec="milliseconds") if login_at else None,
            target_slot_ids=[bundle.slot.slot_id for bundle in request.bundles],
        )
        self.repo.set_pending_schedule(pending)
        self._refresh_pending_schedule_label()
        self._start_execution(request)

    def _start_execution_with_countdown(self, request: ExecutionRequest) -> None:
        self.execution_starting = True
        self._pending_execution_request = request
        self._countdown_remaining_seconds = 3
        self._compact_restored_by_user = False
        self._current_execution_slot_label = ""
        self._set_run_buttons_enabled(False)
        pending_text = translate_runtime_message(self.ui_language, "pending")
        self.execution_status_label.setText(pending_text)
        self.status_value_label.setText(pending_text)
        if hasattr(self, "sidebar_status_value_label"):
            self.sidebar_status_value_label.setText(f"● {pending_text}")
        self._update_execution_compact_display()
        self._show_compact_execution()
        self.execution_start_countdown_timer.start()

    @QtSlot()
    def _start_pending_countdown_execution(self) -> None:
        request = self._pending_execution_request
        self._pending_execution_request = None
        self.execution_starting = False
        self.execution_start_countdown_timer.stop()
        self._countdown_remaining_seconds = 0
        if request is None:
            self._set_run_buttons_enabled(True)
            self._hide_compact_execution()
            return
        self._start_execution(request)

    @QtSlot()
    def _cancel_pending_countdown_execution(self) -> None:
        if not self.execution_starting and self._pending_execution_request is None:
            return
        self.execution_start_countdown_timer.stop()
        self.execution_starting = False
        self._pending_execution_request = None
        self._countdown_remaining_seconds = 0
        self._compact_restored_by_user = False
        self._set_run_buttons_enabled(True)
        idle_text = translate_runtime_message(self.ui_language, "Idle")
        self.execution_status_label.setText(idle_text)
        self.status_value_label.setText(idle_text)
        if hasattr(self, "sidebar_status_value_label"):
            self.sidebar_status_value_label.setText(f"● {idle_text}")
        self._exit_execution_compact_mode()

    @QtSlot()
    def _tick_execution_start_countdown(self) -> None:
        self._countdown_remaining_seconds -= 1
        if self._countdown_remaining_seconds <= 0:
            self._start_pending_countdown_execution()
            return
        self._update_execution_compact_display()

    def _start_execution(self, request: ExecutionRequest) -> None:
        self.execution_starting = False
        self._pending_execution_request = None
        self._countdown_remaining_seconds = 0
        self.execution_running = True
        self._suppress_execution_activity = False
        self._active_mode = request.mode
        self._last_execution_run = ExecutionRun.create(
            request.mode,
            len(request.bundles),
            request.fill_target_at.isoformat(timespec="milliseconds") if request.fill_target_at else None,
            request.login_target_at.isoformat(timespec="milliseconds") if request.login_target_at else None,
        )
        if request.mode == "schedule_nightly":
            self._last_execution_run.status = "waiting"
            self._last_execution_run.stage = "waiting_fill"
        elif request.mode == "login_now":
            self._last_execution_run.status = "running"
            self._last_execution_run.stage = "logging_in"
        else:
            self._last_execution_run.status = "running"
            self._last_execution_run.stage = "filling"
        self._current_execution_slot_label = ""
        if not self._compact_restored_by_user:
            self._show_compact_execution()
        self._update_execution_compact_display()
        self.stop_button.setEnabled(True)
        self._set_run_buttons_enabled(False)
        running_text = translate_runtime_message(self.ui_language, "running")
        self.execution_status_label.setText(running_text)
        self.status_value_label.setText(running_text)
        if hasattr(self, "sidebar_status_value_label"):
            self.sidebar_status_value_label.setText(f"● {running_text}")

        self.worker_thread = QThread(self)
        self.execution_worker = ExecutionWorker()
        self.execution_worker.configure(request)
        self.execution_worker.moveToThread(self.worker_thread)
        self.worker_thread.started.connect(self.execution_worker.run)
        self.execution_worker.log_emitted.connect(self._consume_log)
        self.execution_worker.run_updated.connect(self._consume_run_update)
        self.execution_worker.countdown_updated.connect(self._update_countdown)
        self.execution_worker.activity_changed.connect(
            self._set_execution_activity,
            Qt.BlockingQueuedConnection,
        )
        self.execution_worker.finished.connect(self._on_execution_finished)
        self.execution_worker.finished.connect(self.worker_thread.quit)
        self.worker_thread.finished.connect(self.worker_thread.deleteLater)
        self.worker_thread.start()

    def _stop_or_cancel_execution(self) -> None:
        if self.execution_starting:
            self._cancel_pending_countdown_execution()
            return
        self._stop_execution()

    def _stop_execution(self) -> None:
        if self.execution_worker is not None:
            self._suppress_execution_activity = True
            self._set_execution_activity(False)
            self.execution_worker.request_stop()
            self._append_log("warn", "stop_requested")
            self._update_execution_compact_display()

    @QtSlot(str)
    def _update_countdown(self, countdown: str) -> None:
        self.latest_countdown = countdown
        self._update_execution_compact_display()

    @QtSlot(object)
    def _consume_log(self, entry: ExecutionLog) -> None:
        self.repo.append_log(entry)
        if entry.slot_id:
            slot = self.repo.get_slot(entry.slot_id)
            self._current_execution_slot_label = slot.slot_label if slot is not None else entry.slot_id
        elif entry.message in {"waiting_for_fill_stage", "waiting_for_login_stage"}:
            self._current_execution_slot_label = ""
        self._refresh_logs()
        self._update_execution_compact_display()

    @QtSlot(object)
    def _consume_run_update(self, run: ExecutionRun) -> None:
        self.repo.replace_execution_run(run)
        self._last_execution_run = run
        localized_status = translate_runtime_message(self.ui_language, run.status)
        self.execution_status_label.setText(localized_status)
        self.status_value_label.setText(localized_status)
        if hasattr(self, "sidebar_status_value_label"):
            self.sidebar_status_value_label.setText(f"● {localized_status}")
        self._refresh_recent_results_table()
        self._update_execution_compact_display()

    @QtSlot()
    def _on_execution_finished(self) -> None:
        finished_mode = self._active_mode
        last_run = self.repo.state.execution_runs[0] if self.repo.state.execution_runs else self._last_execution_run
        self.execution_running = False
        self.execution_starting = False
        self._pending_execution_request = None
        self._suppress_execution_activity = False
        self._set_execution_activity(False)
        self._countdown_remaining_seconds = 0
        self._set_run_buttons_enabled(True)
        self.stop_button.setEnabled(False)
        self.execution_worker = None
        self.worker_thread = None
        if (
            self.repo.state.pending_schedule is not None
            and pending_schedule_should_clear_after_finish(finished_mode, last_run)
        ):
            self.repo.set_pending_schedule(None)
        self._active_mode = None
        self._current_execution_slot_label = ""
        self._refresh_pending_schedule_label()
        if last_run is not None:
            self._last_execution_run = last_run
            localized_status = translate_runtime_message(self.ui_language, last_run.status)
            self.execution_status_label.setText(localized_status)
            self.status_value_label.setText(localized_status)
            if hasattr(self, "sidebar_status_value_label"):
                self.sidebar_status_value_label.setText(f"● {localized_status}")
            self._refresh_recent_results_table()
            if finished_mode == "schedule_nightly" and last_run.status in {"completed", "partial", "failed"}:
                self._prompt_for_run_record(last_run)
        self._exit_execution_compact_mode()

    def _set_run_buttons_enabled(self, enabled: bool) -> None:
        for button in self.run_buttons:
            button.setEnabled(enabled)
        if enabled:
            self._refresh_preflight()

    @QtSlot(bool)
    def _set_execution_activity(self, active: bool) -> None:
        active = active and not self._suppress_execution_activity
        if active:
            if not self.user_activity_monitor.is_active:
                try:
                    self.user_activity_monitor.start()
                except RuntimeError as exc:
                    self._append_log("error", str(exc))
        else:
            if self.user_activity_monitor.is_active:
                self.user_activity_monitor.stop()
        self._update_execution_compact_display()

    @QtSlot(str)
    def _on_user_activity_detected(self, _activity: str) -> None:
        self._suppress_execution_activity = True
        self._set_execution_activity(False)
        if self.execution_worker is not None:
            self.execution_worker.request_stop()
        stopped_text = translate_runtime_message(self.ui_language, "Stopped")
        self.execution_status_label.setText(stopped_text)
        self.status_value_label.setText(stopped_text)
        if hasattr(self, "sidebar_status_value_label"):
            self.sidebar_status_value_label.setText(f"● {stopped_text}")
        self._append_log("warn", "user_activity_detected")
        self._restore_main_window()
        self._hide_compact_execution()
        self._warn("messages.execution_stopped_user_activity")

    def _cancel_pending_schedule(self) -> None:
        if self.execution_running:
            self._stop_execution()
        self.repo.set_pending_schedule(None)
        self._refresh_pending_schedule_label()
        self._append_log("info", "pending_schedule_cancelled")

    def _prompt_for_run_record(
        self,
        run: ExecutionRun | None,
        existing_record: RunRecord | None = None,
    ) -> None:
        if self.record_dialog is not None:
            self.record_dialog.close()
        self.record_dialog = RunRecordDialog(
            run,
            self.repo.state.app_settings,
            existing_record=existing_record,
            language=self.ui_language,
            parent=self,
        )
        self.record_dialog.finished.connect(self._handle_record_dialog_finished)
        self.record_dialog.show()
        self.record_dialog.raise_()
        self.record_dialog.activateWindow()

    @QtSlot(int)
    def _handle_record_dialog_finished(self, result: int) -> None:
        if self.record_dialog is None:
            return
        if result == QDialog.Accepted:
            record = self.record_dialog.build_record()
            if self.record_dialog.existing_record is not None:
                self.repo.replace_run_record(record)
            else:
                self.repo.append_run_record(record)
            self._refresh_records_view()
            self._append_log("info", "run_record_saved")
        self.record_dialog.deleteLater()
        self.record_dialog = None

    def _record_for_id(self, record_id: str | None) -> RunRecord | None:
        if record_id is None:
            return None
        return next((entry for entry in self.repo.state.run_records if entry.id == record_id), None)

    def _open_selected_record(self) -> None:
        record_id = self._row_user_data(self.records_table, self.records_table.currentRow())
        if not record_id:
            self._warn("messages.check_record_first")
            return
        record = self._record_for_id(record_id)
        if record is None:
            return
        QMessageBox.information(
            self,
            tr(self.ui_language, "messages.record_detail_title"),
            tr(
                self.ui_language,
                "messages.record_detail_body",
                device=record.device_label or tr(self.ui_language, "common.na"),
                lead=record.lead_time_ms,
                interval=record.click_interval_ms,
                result=translate_result_status(self.ui_language, record.result_status),
                rank=record.ranking_value if record.ranking_value is not None else tr(self.ui_language, "common.na"),
                fastest=record.fastest_position_label or tr(self.ui_language, "common.na"),
                note=record.ranking_note or tr(self.ui_language, "common.na"),
                trouble=record.trouble_issues or tr(self.ui_language, "common.na"),
                recorded_at=record.recorded_at,
            ),
        )

    def _edit_selected_record(self) -> None:
        record_id = self._row_user_data(self.records_table, self.records_table.currentRow())
        if not record_id:
            self._warn("messages.check_record_first")
            return
        record = self._record_for_id(record_id)
        if record is None:
            return
        self._prompt_for_run_record(None, existing_record=record)

    def _delete_selected_record(self) -> None:
        record_id = self._row_user_data(self.records_table, self.records_table.currentRow())
        if not record_id:
            self._warn("messages.check_record_first")
            return
        for record_id in [record_id]:
            self.repo.delete_run_record(record_id)
        self._refresh_records_view()

    def _clear_logs(self) -> None:
        self.repo.clear_logs()
        self._refresh_logs()

    def _append_log(self, level: str, message: str) -> None:
        self.repo.append_log(ExecutionLog.create(level, message))
        self._refresh_logs()

    def _check_time_sync(self) -> None:
        if self.time_sync_running:
            return
        self.time_sync_running = True
        self.check_time_button.setEnabled(False)
        self._refresh_hko_sync_status()

        def worker() -> None:
            try:
                snapshot = sync_hko_reference()
                self.time_sync_signals.check_completed.emit(snapshot)
            except Exception as exc:
                self.time_sync_signals.failed.emit(str(exc))

        threading.Thread(target=worker, daemon=True).start()

    @QtSlot(object)
    def _on_time_sync_completed(self, snapshot: TimeReferenceSnapshot) -> None:
        self.hko_reference_snapshot = snapshot
        self.time_sync_running = False
        self.check_time_button.setEnabled(True)
        self._append_log("info", f"hko_reference_synced server={snapshot.server} synced_at={snapshot.synced_at_iso}")
        self._refresh_hko_sync_status()
        self._refresh_preflight()
        self._restore_pending_schedule_if_needed()

    @QtSlot(str)
    def _on_time_sync_failed(self, message: str) -> None:
        self.time_sync_running = False
        self.check_time_button.setEnabled(True)
        self._append_log("error", message)
        self._refresh_hko_sync_status()
        self._refresh_preflight()

    def _restore_pending_schedule_if_needed(self) -> None:
        if self.execution_running or self.execution_starting or self.hko_reference_snapshot is None:
            return
        pending = self.repo.state.pending_schedule
        if pending is None:
            return
        fill_at = datetime.fromisoformat(pending.fill_at) if pending.fill_at else None
        login_at = datetime.fromisoformat(pending.login_at) if pending.login_at else None
        expiry_at = login_at or fill_at
        if expiry_at is None:
            self.repo.set_pending_schedule(None)
            self._append_log("error", "pending_schedule_has_no_target")
            self._refresh_pending_schedule_label()
            return
        now_value = self.hko_reference_snapshot.estimated_datetime_now()
        if pending_schedule_has_expired(now_value, expiry_at):
            expired = ExecutionRun.create("schedule_nightly", len(pending.target_slot_ids), pending.fill_at, pending.login_at)
            expired.started_at = utc_now_iso()
            expired.ended_at = utc_now_iso()
            expired.status = "expired"
            expired.stage = "expired"
            expired.message = "Missed scheduled nightly run"
            self.repo.append_execution_run(expired)
            self.repo.set_pending_schedule(None)
            self._append_log("warn", "pending_schedule_expired")
            self._refresh_pending_schedule_label()
            return
        request = self._build_execution_request(
            "schedule_nightly",
            fill_at,
            login_at,
            slot_ids=list(pending.target_slot_ids),
        )
        if request is None:
            self.repo.set_pending_schedule(None)
            self._append_log("error", "pending_schedule_has_no_valid_slots")
            self._refresh_pending_schedule_label()
            return
        self._start_execution(request)

    def _start_clock(self) -> None:
        self.clock_timer = QTimer(self)
        self.clock_timer.setInterval(50)
        self.clock_timer.timeout.connect(self._tick_clock)
        self.clock_timer.start()

    def _tick_clock(self) -> None:
        now_value = self.hko_reference_snapshot.estimated_datetime_now() if self.hko_reference_snapshot else datetime.now().astimezone()
        time_text = now_value.strftime("%H:%M:%S.%f")[:-3]
        self.current_time_label.setText(time_text)
        self.hko_header_value_label.setText(time_text)
        self.countdown_label.setText(self.latest_countdown)

    def _update_toggle_button_texts(self) -> None:
        dry_run_state = tr(
            self.ui_language,
            "common.on" if self.dry_run_checkbox.isChecked() else "common.off",
        )
        record_state = tr(
            self.ui_language,
            "common.on" if self.record_next_run_checkbox.isChecked() else "common.off",
        )
        self.dry_run_checkbox.setText(f"{tr(self.ui_language, 'labels.dry_run')}: {dry_run_state}")
        self.record_next_run_checkbox.setText(
            f"{tr(self.ui_language, 'labels.record_next_run')}: {record_state}"
        )

    def _apply_language(self) -> None:
        self.setWindowTitle(APP_DISPLAY_NAME)
        self.capture_overlay.set_language(self.ui_language)
        self.execution_compact_window.set_language(self.ui_language)
        self._refresh_navigation_items()
        if hasattr(self, "tabs"):
            for index, (_page, label_key, _icon_name) in enumerate(self._pages):
                self.tabs.setTabText(index, tr(self.ui_language, label_key))
        if not self.execution_running and not self.execution_starting:
            ready_text = tr(self.ui_language, "status.ready")
            self.status_value_label.setText(ready_text)
        self.hko_header_label.setText(tr(self.ui_language, "labels.hko_reference_time"))
        if isinstance(self.time_group, QGroupBox):
            self.time_group.setTitle(tr(self.ui_language, "groups.time_window"))
        self.current_time_title_label.setText(tr(self.ui_language, "labels.current_hko_time"))
        self.countdown_title_label.setText(tr(self.ui_language, "labels.countdown"))
        self.status_title_label.setText(tr(self.ui_language, "labels.status"))
        self.check_time_button.setText(tr(self.ui_language, "buttons.check_hko_time"))
        self.save_settings_button.setText(tr(self.ui_language, "buttons.save_settings"))
        self.time_note_label.setText(tr(self.ui_language, "notes.time_window"))
        self.settings_group.setTitle(tr(self.ui_language, "groups.execution_settings"))
        self.device_label_title_label.setText(tr(self.ui_language, "labels.device_label"))
        self.settings_lead_time_title_label.setText(tr(self.ui_language, "labels.lead_time_ms"))
        self.settings_click_interval_title_label.setText(tr(self.ui_language, "labels.click_interval_ms"))
        self.english_input_title_label.setText(tr(self.ui_language, "labels.english_input"))
        self.language_title_label.setText(tr(self.ui_language, "labels.language"))
        self.hko_sync_title_label.setText(tr(self.ui_language, "labels.hko_sync"))
        self.system_environment_title_label.setText(tr(self.ui_language, "labels.system_environment"))
        self.configure_input_button.setText(tr(self.ui_language, "buttons.configure_english_input"))
        self.language_status_label.setText(tr(self.ui_language, f"language.{self.ui_language}"))
        target_language = "zh" if self.ui_language == "en" else "en"
        self.toggle_language_button.setText(
            tr(self.ui_language, "buttons.language_toggle", target=tr(self.ui_language, f"language.{target_language}"))
        )
        self.slot_group.setTitle(tr(self.ui_language, "groups.slots_mapping"))
        self.slot_table.setHorizontalHeaderLabels([tr(self.ui_language, key) for key in SLOT_TABLE_HEADER_KEYS])
        for row in range(self.slot_table.rowCount()):
            use_widget = self.slot_table.cellWidget(row, SLOT_TABLE_USE_COLUMN)
            if isinstance(use_widget, UseToggleButton):
                use_widget.set_language(self.ui_language)
        self.add_slot_button.setText(tr(self.ui_language, "buttons.add_slot"))
        self.edit_slot_button.setText(tr(self.ui_language, "buttons.edit_slot"))
        self.delete_slot_button.setText(tr(self.ui_language, "buttons.delete_slot"))
        self.credential_group.setTitle(tr(self.ui_language, "groups.credentials"))
        self.credential_table.setHorizontalHeaderLabels(
            [
                tr(self.ui_language, "table.credential.select"),
                tr(self.ui_language, "table.credential.name"),
                tr(self.ui_language, "table.credential.account"),
                tr(self.ui_language, "table.credential.password"),
                tr(self.ui_language, "table.credential.protected"),
            ]
        )
        self.add_credential_button.setText(tr(self.ui_language, "buttons.add"))
        self.edit_credential_button.setText(tr(self.ui_language, "buttons.edit"))
        self.delete_credential_button.setText(tr(self.ui_language, "buttons.delete"))
        self.capture_group.setTitle(tr(self.ui_language, "groups.position_capture"))
        self.capture_helper_label.setText(tr(self.ui_language, "notes.capture_helper"))
        self.clear_positions_button.setText(tr(self.ui_language, "buttons.clear_positions"))
        for capture_key, button in self.capture_buttons.items():
            label = self._capture_label(capture_key)
            self.capture_name_labels[capture_key].setText(label)
            button.setText(f"{tr(self.ui_language, 'buttons.capture')} {label}")
        self.execution_group.setTitle(tr(self.ui_language, "groups.nightly_flow"))
        self.fill_target_title_label.setText(tr(self.ui_language, "labels.fill_target"))
        self.login_target_title_label.setText(tr(self.ui_language, "labels.login_target"))
        self.run_lead_time_title_label.setText(tr(self.ui_language, "labels.lead_time_ms"))
        self.run_click_interval_title_label.setText(tr(self.ui_language, "labels.click_interval_ms"))
        self.execution_note_label.setText(tr(self.ui_language, "notes.execution_reminder"))
        self.execution_note_label.show()
        self.fill_now_button.setText(tr(self.ui_language, "buttons.fill_now"))
        self.login_now_button.setText(tr(self.ui_language, "buttons.login_now"))
        self.schedule_nightly_button.setText(tr(self.ui_language, "buttons.schedule_nightly"))
        self.cancel_pending_button.setText(tr(self.ui_language, "buttons.cancel_pending_nightly"))
        self.stop_button.setText(tr(self.ui_language, "buttons.stop"))
        if hasattr(self, "preflight_group"):
            self.preflight_group.setTitle(tr(self.ui_language, "groups.preflight"))
        self.recent_results_group.setTitle(tr(self.ui_language, "groups.recent_results"))
        self.recent_results_table.setHorizontalHeaderLabels([tr(self.ui_language, key) for key in RECENT_RESULTS_HEADERS])
        self.records_table.setHorizontalHeaderLabels(
            [
                tr(self.ui_language, "table.records.select"),
                tr(self.ui_language, "table.records.device"),
                tr(self.ui_language, "table.records.lead"),
                tr(self.ui_language, "table.records.interval"),
                tr(self.ui_language, "table.records.result"),
                tr(self.ui_language, "table.records.rank"),
                tr(self.ui_language, "table.records.fastest"),
                tr(self.ui_language, "table.records.note"),
                tr(self.ui_language, "table.records.trouble"),
                tr(self.ui_language, "table.records.recorded_at"),
            ]
        )
        self.open_record_button.setText(tr(self.ui_language, "buttons.open_record"))
        self.edit_record_button.setText(tr(self.ui_language, "buttons.edit_record"))
        self.delete_record_button.setText(tr(self.ui_language, "buttons.delete_record"))
        self.clear_logs_button.setText(tr(self.ui_language, "buttons.clear_logs"))
        self._update_toggle_button_texts()
        self._refresh_hko_sync_status()
        self._refresh_system_environment()
        self._refresh_preflight()
        self._refresh_recent_results_table()
        self._update_execution_compact_display()
        self._apply_slot_table_layout()
        if self.record_dialog is not None:
            self.record_dialog.set_language(self.ui_language)

    def _refresh_navigation_items(self) -> None:
        if not hasattr(self, "tabs"):
            return
        for index, (_page, label_key, _icon_name) in enumerate(self._pages):
            self.tabs.setTabText(index, tr(self.ui_language, label_key))

    def _warn(self, message: str) -> None:
        translated = (
            tr(self.ui_language, message)
            if message.startswith(("messages.", "status.", "confirm.", "dialog.", "labels."))
            else translate_runtime_message(self.ui_language, message)
        )
        QMessageBox.warning(
            self,
            tr(self.ui_language, "app.window_title"),
            translated,
        )

    def _show_startup_checklist(self) -> None:
        if self._shutting_down:
            return
        settings = self.repo.state.app_settings
        english_label = self.input_profiles.label_for_profile(settings.english_target_profile)
        QMessageBox.information(
            self,
            tr(self.ui_language, "dialog.startup_checklist.title"),
            build_startup_checklist_body(self.ui_language, settings, english_label),
        )

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._apply_slot_table_layout()
        self._schedule_window_preferences_save()

    def moveEvent(self, event) -> None:
        super().moveEvent(event)
        self._schedule_window_preferences_save()

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        if event.type() != QEvent.WindowStateChange or self._shutting_down:
            return
        if self.execution_running or self.execution_starting:
            if self.isMinimized():
                self._compact_restored_by_user = False
                self._show_compact_execution()
            elif self.isVisible() and not self.isMinimized():
                self._schedule_window_preferences_save()

    def closeEvent(self, event: QCloseEvent) -> None:
        self.capture_overlay.hide()
        self.execution_start_countdown_timer.stop()
        self.window_preferences_save_timer.stop()
        self.execution_compact_window.close()
        self.capture_service.cleanup()
        self.user_activity_monitor.cleanup()
        self._persist_window_preferences(force=True)
        self._shutting_down = True
        if self.execution_worker is not None:
            self.execution_worker.request_stop()
        super().closeEvent(event)


def run_app() -> None:
    app = QApplication([])
    window = MainWindow()
    window.show()
    app.exec()
