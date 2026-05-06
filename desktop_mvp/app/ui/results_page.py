from __future__ import annotations

import csv
from pathlib import Path
from typing import Any

from PySide6.QtCore import QDate
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDateEdit,
    QHBoxLayout,
    QLineEdit,
    QTableWidget,
    QVBoxLayout,
    QWidget,
)

from app.stores.result_store import ResultStore
from .theme import current_profile
from .widgets import add_page_header, configure_table, make_page_root, make_primary_button, readonly_item


class ResultsPage(QWidget):
    HEADERS = ("時間", "類型", "裝置 / 位置", "狀態", "耗時(ms)", "備註")

    def __init__(self, result_store: ResultStore) -> None:
        super().__init__()
        self.result_store = result_store
        self.results: list[dict[str, Any]] = []
        self.last_export_path: Path | None = None

        root = make_page_root()
        layout = QVBoxLayout(root)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(12)
        add_page_header(layout, "結果記錄", "查看執行結果、篩選狀態與匯出紀錄")

        filters = QHBoxLayout()
        self.use_date_filter = QCheckBox("日期篩選")
        self.date_edit = QDateEdit(QDate(2026, 5, 21))
        self.date_edit.setCalendarPopup(True)
        self.date_edit.setDisplayFormat("yyyy-MM-dd")
        self.status_combo = QComboBox()
        self.status_combo.addItems(["全部", "成功", "失敗", "警告"])
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("搜尋備註、類型、裝置 / 位置")
        self.export_button = make_primary_button("匯出")
        filters.addWidget(self.use_date_filter)
        filters.addWidget(self.date_edit)
        filters.addWidget(self.status_combo)
        filters.addWidget(self.search_edit, 1)
        filters.addWidget(self.export_button)
        layout.addLayout(filters)

        self.table = QTableWidget(0, len(self.HEADERS))
        self.table.setHorizontalHeaderLabels(self.HEADERS)
        configure_table(self.table, int(current_profile()["row_height"]))
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setColumnWidth(0, 175)
        self.table.setColumnWidth(1, 120)
        self.table.setColumnWidth(2, 130)
        self.table.setColumnWidth(3, 88)
        self.table.setColumnWidth(4, 95)
        layout.addWidget(self.table, 1)

        page_layout = QVBoxLayout(self)
        page_layout.setContentsMargins(0, 0, 0, 0)
        page_layout.addWidget(root)

        self.use_date_filter.toggled.connect(self.refresh)
        self.date_edit.dateChanged.connect(self.refresh)
        self.status_combo.currentTextChanged.connect(self.refresh)
        self.search_edit.textChanged.connect(self.refresh)
        self.export_button.clicked.connect(self.export_results)
        self.refresh()

    def refresh(self) -> None:
        self.results = self._filtered_results()
        self.table.setRowCount(0)
        for row, result in enumerate(self.results):
            self.table.insertRow(row)
            values = [
                result.get("time", ""),
                result.get("type", ""),
                result.get("device", ""),
                result.get("status", ""),
                result.get("duration_ms") if result.get("duration_ms") is not None else "--",
                result.get("note", ""),
            ]
            for column, value in enumerate(values):
                item = readonly_item(value)
                if column == 3:
                    item.setForeground(QColor({"成功": "#16A34A", "失敗": "#DC2626", "警告": "#F59E0B"}.get(str(value), "#111827")))
                self.table.setItem(row, column, item)

    def _filtered_results(self) -> list[dict[str, Any]]:
        results = self.result_store.load_results()
        if self.use_date_filter.isChecked():
            date_text = self.date_edit.date().toString("yyyy-MM-dd")
            results = [result for result in results if str(result.get("time", "")).startswith(date_text)]
        status = self.status_combo.currentText()
        if status != "全部":
            results = [result for result in results if result.get("status") == status]
        query = self.search_edit.text().strip().lower()
        if query:
            results = [
                result
                for result in results
                if query
                in " ".join(
                    [
                        str(result.get("time", "")),
                        str(result.get("type", "")),
                        str(result.get("device", "")),
                        str(result.get("status", "")),
                        str(result.get("note", "")),
                    ]
                ).lower()
            ]
        return results

    def export_results(self) -> None:
        base_dir = self.result_store._store.base_dir  # Kept local to the UI export workflow.
        export_dir = base_dir / "exports"
        export_dir.mkdir(parents=True, exist_ok=True)
        self.last_export_path = export_dir / "results_export.csv"
        with self.last_export_path.open("w", newline="", encoding="utf-8-sig") as file:
            writer = csv.writer(file)
            writer.writerow(self.HEADERS)
            for result in self.results:
                writer.writerow(
                    [
                        result.get("time", ""),
                        result.get("type", ""),
                        result.get("device", ""),
                        result.get("status", ""),
                        result.get("duration_ms") if result.get("duration_ms") is not None else "",
                        result.get("note", ""),
                    ]
                )
