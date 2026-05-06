from __future__ import annotations

from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.stores.coordinate_store import coordinate_ready


def set_button_variant(button: QPushButton, variant: str) -> QPushButton:
    button.setProperty("variant", variant)
    button.style().unpolish(button)
    button.style().polish(button)
    return button


def make_primary_button(text: str) -> QPushButton:
    return set_button_variant(QPushButton(text), "primary")


def make_danger_button(text: str) -> QPushButton:
    return set_button_variant(QPushButton(text), "danger")


def make_page_root() -> QWidget:
    root = QWidget()
    root.setObjectName("pageRoot")
    return root


def add_page_header(layout: QVBoxLayout, title: str, subtitle: str) -> None:
    title_label = QLabel(title)
    title_label.setObjectName("pageTitle")
    subtitle_label = QLabel(subtitle)
    subtitle_label.setObjectName("pageSubtitle")
    subtitle_label.setWordWrap(True)
    layout.addWidget(title_label)
    layout.addWidget(subtitle_label)


def make_surface() -> QFrame:
    frame = QFrame()
    frame.setProperty("surface", True)
    return frame


def configure_table(table: QTableWidget, row_height: int = 34) -> None:
    table.setAlternatingRowColors(True)
    table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    table.setEditTriggers(
        QAbstractItemView.EditTrigger.DoubleClicked
        | QAbstractItemView.EditTrigger.SelectedClicked
        | QAbstractItemView.EditTrigger.EditKeyPressed
    )
    table.verticalHeader().setVisible(False)
    table.verticalHeader().setDefaultSectionSize(row_height)
    table.horizontalHeader().setStretchLastSection(True)
    table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
    table.setWordWrap(False)
    table.setShowGrid(True)


def readonly_item(value: Any, *, color: str | None = None) -> QTableWidgetItem:
    item = QTableWidgetItem("" if value is None else str(value))
    item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
    if color:
        item.setForeground(QColor(color))
    return item


def editable_item(value: Any) -> QTableWidgetItem:
    return QTableWidgetItem("" if value is None else str(value))


def coordinate_value_text(coordinate: dict[str, Any] | None) -> str:
    if coordinate_ready(coordinate):
        return f"X:{coordinate.get('x')}, Y:{coordinate.get('y')}"
    return "未擷取"


def coordinate_status_text(coordinate: dict[str, Any] | None) -> str:
    if coordinate_ready(coordinate):
        return "● 已擷取"
    return "● 未擷取"


def coordinate_status_color(coordinate: dict[str, Any] | None, row_index: int = 0) -> str:
    if coordinate_ready(coordinate):
        return "#16A34A"
    return "#F59E0B" if row_index % 3 == 1 else "#6B7280"


def labeled_value(label: str, value: str) -> QWidget:
    widget = QWidget()
    layout = QHBoxLayout(widget)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(8)
    name = QLabel(label)
    name.setProperty("muted", True)
    text = QLabel(value)
    text.setObjectName("statusMeta")
    layout.addWidget(name)
    layout.addWidget(text, 1)
    return widget
