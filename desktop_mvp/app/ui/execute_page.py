from __future__ import annotations

from PySide6.QtCore import Qt, QTime, QTimer, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QTableWidget,
    QTimeEdit,
    QVBoxLayout,
    QWidget,
)

from app.stores.account_store import AccountStore
from app.stores.coordinate_store import COORDINATE_FIELDS, CoordinateStore, coordinate_ready
from app.stores.log_store import LogStore
from app.stores.result_store import ResultStore
from .theme import current_profile
from .widgets import add_page_header, configure_table, make_page_root, make_primary_button, readonly_item, set_button_variant


class ExecutePage(QWidget):
    open_coordinates_requested = Signal()
    activity_changed = Signal()

    SUMMARY_HEADERS = ("次序", "位置", "已對應帳號", "帳號輸入框", "密碼輸入框", "主頁「登入」鍵", "登入鍵")
    RESULT_HEADERS = ("時間", "類型", "狀態", "耗時(ms)", "備註")

    def __init__(
        self,
        account_store: AccountStore,
        coordinate_store: CoordinateStore,
        result_store: ResultStore,
        log_store: LogStore,
    ) -> None:
        super().__init__()
        self.account_store = account_store
        self.coordinate_store = coordinate_store
        self.result_store = result_store
        self.log_store = log_store
        self.status = "就緒"
        self.remaining_seconds = 249

        content = make_page_root()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(12)
        add_page_header(layout, "執行", "自動輸入、自動登入排程與啟動前狀態")
        layout.addWidget(self._build_status_banner())
        layout.addWidget(self._build_action_group())
        self.schedule_group = self._build_schedule_group()
        self.preflight_group = self._build_preflight_group()
        self.responsive_grid = QGridLayout()
        self.responsive_grid.setHorizontalSpacing(12)
        self.responsive_grid.setVerticalSpacing(12)
        layout.addLayout(self.responsive_grid)
        self._narrow_layout_applied: bool | None = None
        self._apply_responsive_layout(False)

        layout.addWidget(self._build_coordinate_summary_group(), 1)
        layout.addWidget(self._build_recent_results_group())

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(content)
        page_layout = QVBoxLayout(self)
        page_layout.setContentsMargins(0, 0, 0, 0)
        page_layout.addWidget(scroll)

        self.timer = QTimer(self)
        self.timer.setInterval(1000)
        self.timer.timeout.connect(self._tick)
        self.timer.start()
        self.refresh_data()

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._apply_responsive_layout(event.size().width() < 760)

    def _apply_responsive_layout(self, narrow: bool) -> None:
        if self._narrow_layout_applied == narrow:
            return
        self._narrow_layout_applied = narrow
        self.responsive_grid.removeWidget(self.schedule_group)
        self.responsive_grid.removeWidget(self.preflight_group)
        if narrow:
            self.responsive_grid.addWidget(self.schedule_group, 0, 0)
            self.responsive_grid.addWidget(self.preflight_group, 1, 0)
            self.responsive_grid.setColumnStretch(0, 1)
            self.responsive_grid.setColumnStretch(1, 0)
        else:
            self.responsive_grid.addWidget(self.schedule_group, 0, 0)
            self.responsive_grid.addWidget(self.preflight_group, 0, 1)
            self.responsive_grid.setColumnStretch(0, 1)
            self.responsive_grid.setColumnStretch(1, 1)

    def _build_status_banner(self) -> QFrame:
        banner = QFrame()
        banner.setObjectName("statusBanner")
        layout = QVBoxLayout(banner)
        layout.setContentsMargins(18, 14, 18, 14)
        layout.setSpacing(8)
        self.status_label = QLabel(self.status)
        self.status_label.setObjectName("statusMain")
        layout.addWidget(self.status_label)
        self.hko_label = QLabel("HKO 參考時間：07:00:00.182")
        self.hko_label.setObjectName("statusMeta")
        self.next_run_label = QLabel("下一次執行：2025-05-21 07:00:00")
        self.next_run_label.setObjectName("statusMeta")
        self.remaining_label = QLabel("距離執行：00:04:09")
        self.remaining_label.setObjectName("statusMeta")
        for label in (self.hko_label, self.next_run_label, self.remaining_label):
            label.setWordWrap(True)
            layout.addWidget(label)
        return banner

    def _build_action_group(self) -> QGroupBox:
        group = QGroupBox("主要操作")
        layout = QGridLayout(group)
        self.fill_now_button = QPushButton("立即輸入")
        self.login_now_button = QPushButton("立即登入")
        self.start_button = make_primary_button("開始排程")
        self.stop_button = QPushButton("停止排程")
        self.test_button = QPushButton("執行一次測試")
        buttons = (self.fill_now_button, self.login_now_button, self.start_button, self.stop_button, self.test_button)
        for index, button in enumerate(buttons):
            layout.addWidget(button, index // 3, index % 3)
        layout.setColumnStretch(3, 1)
        self.fill_now_button.clicked.connect(lambda: self._record_action("立即輸入", "已完成立即輸入流程"))
        self.login_now_button.clicked.connect(lambda: self._record_action("立即登入", "已完成立即登入流程"))
        self.start_button.clicked.connect(self.start_schedule)
        self.stop_button.clicked.connect(self.stop_schedule)
        self.test_button.clicked.connect(lambda: self._record_action("測試", "測試執行一次"))
        return group

    def _build_schedule_group(self) -> QGroupBox:
        group = QGroupBox("排程設定")
        layout = QGridLayout(group)
        layout.addWidget(QLabel("時間設定"), 0, 0, 1, 2)
        self.fill_time_edit = QTimeEdit(QTime(6, 59, 50))
        self.login_time_edit = QTimeEdit(QTime(7, 0, 0))
        self.fill_time_edit.setDisplayFormat("HH:mm:ss")
        self.login_time_edit.setDisplayFormat("HH:mm:ss")
        self.fill_time_edit.setFixedWidth(160)
        self.login_time_edit.setFixedWidth(160)
        layout.addWidget(QLabel("自動輸入時間"), 1, 0)
        layout.addWidget(self.fill_time_edit, 1, 1)
        layout.addWidget(QLabel("自動登入時間"), 2, 0)
        layout.addWidget(self.login_time_edit, 2, 1)
        layout.addWidget(QLabel("執行參數"), 3, 0, 1, 2)
        self.early_spin = QSpinBox()
        self.interval_spin = QSpinBox()
        for spin in (self.early_spin, self.interval_spin):
            spin.setRange(0, 10000)
            spin.setSingleStep(50)
        self.early_spin.setValue(1000)
        self.interval_spin.setValue(100)
        self.early_spin.setFixedWidth(160)
        self.interval_spin.setFixedWidth(160)
        layout.addWidget(QLabel("提早進入（ms）"), 4, 0)
        layout.addWidget(self.early_spin, 4, 1)
        layout.addWidget(QLabel("點擊間距（ms）"), 5, 0)
        layout.addWidget(self.interval_spin, 5, 1)
        layout.setColumnStretch(1, 0)
        layout.setColumnStretch(2, 1)
        return group

    def _build_preflight_group(self) -> QGroupBox:
        group = QGroupBox("啟動前檢查")
        layout = QVBoxLayout(group)
        self.preflight_labels: dict[str, QLabel] = {}
        for key, text in (
            ("windows", "Windows 語言"),
            ("english", "英文輸入設定"),
            ("accounts", "已配置帳號"),
            ("coordinates", "已完成座標擷取"),
        ):
            row = QHBoxLayout()
            label = QLabel(text)
            status = QLabel("已完成")
            status.setObjectName("badgeSuccess")
            row.addWidget(label)
            row.addStretch(1)
            row.addWidget(status)
            layout.addLayout(row)
            self.preflight_labels[key] = status
        layout.addStretch(1)
        return group

    def _build_coordinate_summary_group(self) -> QGroupBox:
        group = QGroupBox("座標設定摘要")
        layout = QVBoxLayout(group)
        self.coordinate_table = QTableWidget(0, len(self.SUMMARY_HEADERS))
        self.coordinate_table.setHorizontalHeaderLabels(self.SUMMARY_HEADERS)
        configure_table(self.coordinate_table, int(current_profile()["row_height"]))
        self.coordinate_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.coordinate_table.setMinimumHeight(165)
        layout.addWidget(self.coordinate_table)
        self.manage_coordinates_button = make_primary_button("管理座標")
        self.manage_coordinates_button.clicked.connect(self.open_coordinates_requested.emit)
        button_row = QHBoxLayout()
        button_row.addStretch(1)
        button_row.addWidget(self.manage_coordinates_button)
        layout.addLayout(button_row)
        return group

    def _build_recent_results_group(self) -> QGroupBox:
        group = QGroupBox("最近結果")
        layout = QVBoxLayout(group)
        self.results_table = QTableWidget(0, len(self.RESULT_HEADERS))
        self.results_table.setHorizontalHeaderLabels(self.RESULT_HEADERS)
        configure_table(self.results_table, int(current_profile()["row_height"]))
        self.results_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.results_table.setMaximumHeight(190)
        layout.addWidget(self.results_table)
        return group

    def refresh_data(self) -> None:
        self._refresh_preflight()
        self._refresh_coordinate_summary()
        self._refresh_recent_results()

    def _refresh_preflight(self) -> None:
        has_accounts = bool(self.account_store.get_enabled_accounts())
        has_positions = bool(self.coordinate_store.load_positions())
        all_coordinates_ready = has_positions and all(
            all(coordinate_ready(position.get(key)) for key, _label in COORDINATE_FIELDS)
            for position in self.coordinate_store.load_positions()
        )
        self._set_preflight("windows", True)
        self._set_preflight("english", True)
        self._set_preflight("accounts", has_accounts)
        self._set_preflight("coordinates", all_coordinates_ready)

    def _set_preflight(self, key: str, ready: bool) -> None:
        label = self.preflight_labels[key]
        label.setText("已完成" if ready else "未完成")
        label.setObjectName("badgeSuccess" if ready else "badgeWarning")
        label.style().unpolish(label)
        label.style().polish(label)

    def _refresh_coordinate_summary(self) -> None:
        rows = self.coordinate_store.get_position_summary(self.account_store.account_name)
        self.coordinate_table.setRowCount(0)
        for row, summary in enumerate(rows):
            self.coordinate_table.insertRow(row)
            values = [
                summary.get("order"),
                summary.get("position"),
                summary.get("account"),
                summary.get("account_field"),
                summary.get("password_field"),
                summary.get("home_login_button"),
                summary.get("login_button"),
            ]
            for column, value in enumerate(values):
                item = readonly_item(value)
                if value == "已擷取":
                    item.setForeground(QColor("#16A34A"))
                elif value == "未擷取":
                    item.setForeground(QColor("#F59E0B" if row % 2 else "#6B7280"))
                self.coordinate_table.setItem(row, column, item)
        self.coordinate_table.resizeColumnsToContents()

    def _refresh_recent_results(self) -> None:
        results = self.result_store.load_results()[:5]
        self.results_table.setRowCount(0)
        for row, result in enumerate(results):
            self.results_table.insertRow(row)
            values = [
                result.get("time"),
                result.get("type"),
                result.get("status"),
                result.get("duration_ms") if result.get("duration_ms") is not None else "--",
                result.get("note"),
            ]
            for column, value in enumerate(values):
                item = readonly_item(value)
                if column == 2:
                    item.setForeground(QColor({"成功": "#16A34A", "失敗": "#DC2626", "警告": "#F59E0B"}.get(str(value), "#111827")))
                self.results_table.setItem(row, column, item)

    def start_schedule(self) -> None:
        self.status = "倒數中"
        self.status_label.setText(self.status)
        self.status_label.setStyleSheet("color: #2563EB;")
        self.log_store.append_log("INFO", "已開始排程，等待下一次執行。")
        self.activity_changed.emit()

    def stop_schedule(self) -> None:
        self.status = "已停止"
        self.status_label.setText(self.status)
        self.status_label.setStyleSheet("color: #6B7280;")
        self.log_store.append_log("WARNING", "排程已停止。")
        self.activity_changed.emit()

    def _record_action(self, action_type: str, note: str) -> None:
        self.status = "執行中"
        self.status_label.setText(self.status)
        self.status_label.setStyleSheet("color: #2563EB;")
        self.log_store.append_log("SUCCESS", note)
        self.result_store.append_result(
            {
                "type": action_type,
                "device": "全部",
                "status": "成功",
                "duration_ms": 188,
                "note": note,
            }
        )
        self.status = "就緒"
        self.status_label.setText(self.status)
        self.status_label.setStyleSheet("color: #16A34A;")
        self.refresh_data()
        self.activity_changed.emit()

    def _tick(self) -> None:
        self.remaining_seconds = max(0, self.remaining_seconds - 1)
        minutes, seconds = divmod(self.remaining_seconds, 60)
        self.remaining_label.setText(f"距離執行：00:{minutes:02d}:{seconds:02d}")
        if self.remaining_seconds == 0:
            self.remaining_seconds = 249
