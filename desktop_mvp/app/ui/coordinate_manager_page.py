from __future__ import annotations

from typing import Any

from PySide6.QtCore import Signal, Qt
from PySide6.QtGui import QCursor, QKeyEvent, QMouseEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDialog,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QSplitter,
    QTableWidget,
    QVBoxLayout,
    QWidget,
)

from app.stores.account_store import AccountStore
from app.stores.coordinate_store import COORDINATE_FIELDS, CoordinateStore
from .theme import current_profile
from .widgets import (
    add_page_header,
    configure_table,
    coordinate_status_color,
    coordinate_status_text,
    coordinate_value_text,
    make_danger_button,
    make_page_root,
    make_primary_button,
    readonly_item,
)


class PointCaptureDialog(QDialog):
    """Full-screen click target capture used by coordinate management."""

    def __init__(self, parent: QWidget | None, title: str) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setModal(True)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setMouseTracking(True)
        self._point: tuple[int, int] | None = None
        self.setStyleSheet(
            """
            QDialog {
                background: rgba(17, 24, 39, 224);
                color: #FFFFFF;
                font-family: "Noto Sans TC", "Microsoft JhengHei UI";
            }
            QLabel#captureTitle {
                font-size: 22pt;
                font-weight: 800;
                color: #FFFFFF;
            }
            QLabel#captureHint {
                font-size: 12pt;
                color: #E5E7EB;
            }
            QPushButton {
                background: #FFFFFF;
                color: #111827;
                border: 1px solid #D1D5DB;
                border-radius: 6px;
                padding: 8px 16px;
                font-weight: 700;
            }
            """
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(36, 36, 36, 36)
        layout.setSpacing(14)
        layout.addStretch(1)

        title_label = QLabel("點位捕捉")
        title_label.setObjectName("captureTitle")
        hint_label = QLabel("移動滑鼠到目標位置，按左鍵擷取座標。按 Esc 或取消可離開。")
        hint_label.setObjectName("captureHint")
        hint_label.setWordWrap(True)
        cancel_button = QPushButton("取消")
        cancel_button.setFixedWidth(96)
        cancel_button.clicked.connect(self.reject)

        layout.addWidget(title_label, alignment=Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(hint_label, alignment=Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(cancel_button, alignment=Qt.AlignmentFlag.AlignCenter)
        layout.addStretch(1)

    def exec(self) -> int:  # noqa: A003
        self.showFullScreen()
        return super().exec()

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            point = event.globalPosition().toPoint()
            self._point = (point.x(), point.y())
            self.accept()
            return
        super().mousePressEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        if event.key() == Qt.Key.Key_Escape:
            self.reject()
            return
        super().keyPressEvent(event)

    def point(self) -> tuple[int, int]:
        if self._point is None:
            pos = QCursor.pos()
            return pos.x(), pos.y()
        return self._point


class CoordinateManagerPage(QWidget):
    coordinates_changed = Signal()

    HEADERS = ("次序", "位置", "已對應帳號", "帳號輸入框", "密碼輸入框", "主頁「登入」鍵", "登入鍵")

    def __init__(self, account_store: AccountStore, coordinate_store: CoordinateStore) -> None:
        super().__init__()
        self.account_store = account_store
        self.coordinate_store = coordinate_store
        self.positions: list[dict[str, Any]] = []
        self._loading = False
        self._detail_value_labels: dict[str, QLabel] = {}
        self._detail_status_labels: dict[str, QLabel] = {}

        root = make_page_root()
        layout = QVBoxLayout(root)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(12)
        add_page_header(layout, "管理座標", "多部手機座標與帳號對應設定")

        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.table = QTableWidget(0, len(self.HEADERS))
        self.table.setHorizontalHeaderLabels(self.HEADERS)
        configure_table(self.table, int(current_profile()["row_height"]))
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setMinimumWidth(620)
        self.table.setColumnWidth(0, 54)
        self.table.setColumnWidth(1, 82)
        self.table.setColumnWidth(2, 118)
        self.table.setColumnWidth(3, 102)
        self.table.setColumnWidth(4, 102)
        self.table.setColumnWidth(5, 118)
        self.table.setColumnWidth(6, 92)
        self.splitter.addWidget(self.table)

        self.detail_panel = self._build_detail_panel()
        self.splitter.addWidget(self.detail_panel)
        self.splitter.setSizes([740, 340])
        layout.addWidget(self.splitter, 1)

        action_row = QHBoxLayout()
        self.add_button = QPushButton("新增位置")
        self.delete_button = make_danger_button("刪除位置")
        self.save_button = make_primary_button("儲存設定")
        action_row.addWidget(self.add_button)
        action_row.addWidget(self.delete_button)
        action_row.addStretch(1)
        action_row.addWidget(self.save_button)
        layout.addLayout(action_row)

        page_layout = QVBoxLayout(self)
        page_layout.setContentsMargins(0, 0, 0, 0)
        page_layout.addWidget(root)

        self.table.currentCellChanged.connect(lambda row, _col, _prev_row, _prev_col: self.sync_detail_from_row(row))
        self.add_button.clicked.connect(self.add_position)
        self.delete_button.clicked.connect(self.delete_position)
        self.save_button.clicked.connect(self.save_positions)
        self.refresh()

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        narrow = event.size().width() < 760
        if narrow and self.splitter.orientation() != Qt.Orientation.Vertical:
            self.splitter.setOrientation(Qt.Orientation.Vertical)
            self.table.setMinimumWidth(0)
            self.detail_panel.setMinimumWidth(0)
            self.splitter.setSizes([210, 430])
        elif not narrow and self.splitter.orientation() != Qt.Orientation.Horizontal:
            self.splitter.setOrientation(Qt.Orientation.Horizontal)
            self.table.setMinimumWidth(620)
            self.detail_panel.setMinimumWidth(320)
            self.splitter.setSizes([740, 340])

    def _build_detail_panel(self) -> QFrame:
        panel = QFrame()
        panel.setProperty("surface", True)
        panel.setMinimumWidth(320)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(12)

        title = QLabel("目前選取位置")
        title.setObjectName("pageSubtitle")
        title.setStyleSheet("font-weight: 750; color: #111827;")
        layout.addWidget(title)

        form = QFormLayout()
        self.detail_order_label = QLabel("-")
        self.detail_position_label = QLabel("-")
        self.detail_account_combo = QComboBox()
        self.detail_account_combo.currentIndexChanged.connect(self.update_selected_account_from_detail)
        form.addRow("次序", self.detail_order_label)
        form.addRow("位置", self.detail_position_label)
        form.addRow("已對應帳號", self.detail_account_combo)
        layout.addLayout(form)

        coord_group = QGroupBox("座標項目")
        coord_layout = QVBoxLayout(coord_group)
        coord_layout.setSpacing(8)
        for field_key, label in COORDINATE_FIELDS:
            item = QWidget()
            item_layout = QVBoxLayout(item)
            item_layout.setContentsMargins(0, 2, 0, 2)
            item_layout.setSpacing(4)

            name = QLabel(label)
            name.setStyleSheet("font-weight: 700; color: #111827;")

            meta_row = QHBoxLayout()
            meta_row.setContentsMargins(0, 0, 0, 0)
            meta_row.setSpacing(6)
            value = QLabel("未擷取")
            value.setProperty("muted", True)
            value.setMinimumWidth(88)
            status = QLabel("未擷取")
            capture_button = QPushButton("擷取")
            capture_button.setFixedWidth(68)
            capture_button.setToolTip("點位捕捉")
            capture_button.clicked.connect(lambda _checked=False, key=field_key: self.capture_coordinate(key))

            item_layout.addWidget(name)
            meta_row.addWidget(value, 1)
            meta_row.addWidget(status)
            meta_row.addStretch(1)
            meta_row.addWidget(capture_button)
            item_layout.addLayout(meta_row)
            coord_layout.addWidget(item)

            self._detail_value_labels[field_key] = value
            self._detail_status_labels[field_key] = status

        layout.addWidget(coord_group)
        layout.addStretch(1)
        return panel

    def refresh(self) -> None:
        self._loading = True
        current_id = self.selected_position_id()
        self.positions = self.coordinate_store.load_positions()
        self.table.setRowCount(0)
        for row, position in enumerate(self.positions):
            self.table.insertRow(row)
            self.table.setItem(row, 0, readonly_item(position.get("order")))
            self.table.setItem(row, 1, readonly_item(position.get("position", "")))
            self.table.setCellWidget(row, 2, self._account_combo(position))
            for column, (field_key, _label) in enumerate(COORDINATE_FIELDS, start=3):
                coord = position.get(field_key)
                self.table.setItem(row, column, readonly_item(coordinate_status_text(coord), color=coordinate_status_color(coord, row)))
        self._loading = False
        if self.positions:
            target_row = 0
            if current_id:
                for index, position in enumerate(self.positions):
                    if position["id"] == current_id:
                        target_row = index
                        break
            self.table.selectRow(target_row)
            self.sync_detail_from_row(target_row)
        else:
            self.sync_detail_from_row(-1)

    def refresh_accounts(self) -> None:
        self.refresh()

    def _account_combo(self, position: dict[str, Any]) -> QComboBox:
        combo = QComboBox()
        combo.addItem("未選擇", "")
        for account in self.account_store.get_enabled_accounts():
            combo.addItem(account.get("name", "未命名"), account["id"])
        account_id = position.get("account_id", "")
        index = combo.findData(account_id)
        combo.setCurrentIndex(index if index >= 0 else 0)
        combo.currentIndexChanged.connect(lambda _index, position_id=position["id"], box=combo: self.update_position_account(position_id, box.currentData()))
        return combo

    def populate_detail_account_combo(self, selected_id: str | None) -> None:
        self.detail_account_combo.blockSignals(True)
        self.detail_account_combo.clear()
        self.detail_account_combo.addItem("未選擇", "")
        for account in self.account_store.get_enabled_accounts():
            self.detail_account_combo.addItem(account.get("name", "未命名"), account["id"])
        index = self.detail_account_combo.findData(selected_id or "")
        self.detail_account_combo.setCurrentIndex(index if index >= 0 else 0)
        self.detail_account_combo.blockSignals(False)

    def selected_position_id(self) -> str | None:
        row = self.table.currentRow()
        if row < 0 or row >= len(self.positions):
            return None
        return self.positions[row]["id"]

    def selected_position(self) -> dict[str, Any] | None:
        row = self.table.currentRow()
        if row < 0 or row >= len(self.positions):
            return None
        return self.positions[row]

    def sync_detail_from_row(self, row: int) -> None:
        if row < 0 or row >= len(self.positions):
            self.detail_order_label.setText("-")
            self.detail_position_label.setText("-")
            self.populate_detail_account_combo("")
            for key, _label in COORDINATE_FIELDS:
                self._detail_value_labels[key].setText("未擷取")
                self._detail_status_labels[key].setText("未擷取")
            return
        position = self.positions[row]
        self.detail_order_label.setText(str(position.get("order", "")))
        self.detail_position_label.setText(position.get("position", ""))
        self.populate_detail_account_combo(position.get("account_id", ""))
        for key, _label in COORDINATE_FIELDS:
            coord = position.get(key)
            self._detail_value_labels[key].setText(coordinate_value_text(coord))
            status = self._detail_status_labels[key]
            status.setText(coordinate_status_text(coord).replace("● ", ""))
            status.setStyleSheet(f"color: {coordinate_status_color(coord, row)}; font-weight: 700;")

    def update_position_account(self, position_id: str, account_id: str | None) -> None:
        if self._loading:
            return
        self.coordinate_store.update_position(position_id, {"account_id": account_id or ""})
        self.coordinates_changed.emit()
        self.positions = self.coordinate_store.load_positions()
        self.sync_detail_from_row(self.table.currentRow())

    def update_selected_account_from_detail(self) -> None:
        if self._loading:
            return
        position_id = self.selected_position_id()
        if position_id is None:
            return
        self.update_position_account(position_id, self.detail_account_combo.currentData())
        self.refresh()

    def capture_coordinate(self, field_key: str) -> None:
        position = self.selected_position()
        if position is None:
            QMessageBox.information(self, "未選取位置", "請先選取要設定的座標位置。")
            return
        label = dict(COORDINATE_FIELDS)[field_key]
        dialog = PointCaptureDialog(self, f"點位捕捉 - {label}")
        if dialog.exec() == QDialog.DialogCode.Accepted:
            x, y = dialog.point()
            self.coordinate_store.update_coordinate(position["id"], field_key, x, y)
            self.refresh()
            self.coordinates_changed.emit()

    def add_position(self) -> None:
        self.coordinate_store.add_position()
        self.refresh()
        self.coordinates_changed.emit()

    def delete_position(self) -> None:
        position = self.selected_position()
        if position is None:
            QMessageBox.information(self, "未選取位置", "請先選取要刪除的位置。")
            return
        if QMessageBox.question(self, "刪除位置", f"確定刪除「{position.get('position', '')}」？") == QMessageBox.StandardButton.Yes:
            self.coordinate_store.delete_position(position["id"])
            self.refresh()
            self.coordinates_changed.emit()

    def save_positions(self) -> None:
        self.coordinate_store.save_positions(self.coordinate_store.load_positions())
        QMessageBox.information(self, "已儲存", "座標設定已儲存。")
        self.coordinates_changed.emit()
