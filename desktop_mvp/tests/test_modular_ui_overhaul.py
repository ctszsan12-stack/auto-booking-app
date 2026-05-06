from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QComboBox, QPushButton

from app import APP_NAME
from app.stores.account_store import AccountStore
from app.stores.coordinate_store import CoordinateStore
from app.stores.settings_store import SettingsStore
from app.ui.main_window import MainWindow


def qt_app() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


class StoreTests(unittest.TestCase):
    def test_stores_create_sample_data_when_missing(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            base = Path(temp_dir)
            accounts = AccountStore(base).load_accounts()
            positions = CoordinateStore(base).load_positions()
            settings = SettingsStore(base).load_settings()

            self.assertTrue(accounts)
            self.assertTrue(positions)
            self.assertEqual(settings["ui_language"], "繁體中文")
            self.assertTrue((base / "data" / "accounts.json").exists())
            self.assertTrue((base / "data" / "coordinates.json").exists())
            self.assertTrue((base / "data" / "settings.json").exists())

    def test_account_store_crud_and_enabled_accounts(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            store = AccountStore(Path(temp_dir))
            item = store.add_account(
                {
                    "name": "新增測試",
                    "account": "new_ac",
                    "password": "pw",
                    "note": "測試",
                    "enabled": True,
                }
            )
            self.assertIn(item["id"], {account["id"] for account in store.get_enabled_accounts()})
            store.update_account(item["id"], {"enabled": False, "note": "已停用"})
            self.assertNotIn(item["id"], {account["id"] for account in store.get_enabled_accounts()})
            self.assertTrue(store.delete_account(item["id"]))

    def test_coordinate_store_crud_and_summary(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            base = Path(temp_dir)
            accounts = AccountStore(base)
            store = CoordinateStore(base)
            item = store.add_position()
            store.update_position(item["id"], {"account_id": "acc_chan"})
            store.update_coordinate(item["id"], "login_button", 10, 20)
            summary = store.get_position_summary(accounts.account_name)

            self.assertTrue(any(row["position"] == item["position"] for row in summary))
            self.assertEqual(store.load_positions()[-1]["login_button"], {"x": 10, "y": 20})
            self.assertTrue(store.delete_position(item["id"]))


class ModularUiTests(unittest.TestCase):
    def setUp(self) -> None:
        qt_app()
        self.temp_dir = tempfile.TemporaryDirectory()
        self.base = Path(self.temp_dir.name)
        self.window = MainWindow(self.base)
        self.window.show()
        QApplication.processEvents()

    def tearDown(self) -> None:
        self.window.close()
        self.temp_dir.cleanup()

    def test_main_window_pages_and_coordinate_entry(self) -> None:
        self.assertEqual(self.window.windowTitle(), APP_NAME)
        self.assertEqual(self.window.stack.count(), 6)
        self.assertEqual(self.window.stack.currentWidget().__class__.__name__, "ExecutePage")

        self.window.execute_page.manage_coordinates_button.click()
        QApplication.processEvents()

        self.assertEqual(self.window.stack.currentWidget().__class__.__name__, "CoordinateManagerPage")
        self.assertTrue(self.window.sidebar._buttons["execute"].isChecked())

    def test_coordinate_position_is_readonly_and_detail_syncs(self) -> None:
        page = self.window.coordinate_page
        page.table.selectRow(1)
        QApplication.processEvents()

        item = page.table.item(1, 1)
        self.assertFalse(bool(item.flags() & Qt.ItemFlag.ItemIsEditable))
        self.assertEqual(page.detail_order_label.text(), "2")
        self.assertEqual(page.detail_position_label.text(), "中下")

    def test_coordinate_detail_only_uses_capture_buttons(self) -> None:
        buttons = [button.text() for button in self.window.coordinate_page.findChildren(QPushButton)]

        self.assertNotIn("編輯", buttons)
        self.assertEqual(buttons.count("擷取"), 4)

    def test_account_changes_refresh_coordinate_dropdown(self) -> None:
        self.window.account_store.add_account(
            {
                "name": "新增測試",
                "account": "added_ac",
                "password": "pw",
                "note": "",
                "enabled": True,
            }
        )
        self.window.on_accounts_changed()
        QApplication.processEvents()

        combo = self.window.coordinate_page.table.cellWidget(0, 2)
        self.assertIsInstance(combo, QComboBox)
        self.assertGreaterEqual(combo.findText("新增測試"), 0)

    def test_results_filters_and_export(self) -> None:
        page = self.window.results_page
        page.status_combo.setCurrentText("失敗")
        page.search_edit.setText("密碼")
        QApplication.processEvents()

        self.assertGreaterEqual(page.table.rowCount(), 1)
        page.export_results()
        self.assertIsNotNone(page.last_export_path)
        self.assertTrue(page.last_export_path.exists())

    def test_logs_filter_clear_and_export(self) -> None:
        page = self.window.logs_page
        page.level_combo.setCurrentText("WARNING")
        QApplication.processEvents()
        self.assertIn("WARNING", page.console.toPlainText())

        page.export_logs()
        self.assertIsNotNone(page.last_export_path)
        self.assertTrue(page.last_export_path.exists())
        page.clear_logs()
        self.assertEqual(page.console.toPlainText().strip(), "")

    def test_settings_persist(self) -> None:
        page = self.window.settings_page
        page.device_prefix_edit.setText("測試裝置")
        page.save_settings()

        reloaded = SettingsStore(self.base).load_settings()
        self.assertEqual(reloaded["device_prefix"], "測試裝置")


class SourceScanTests(unittest.TestCase):
    def test_ui_source_does_not_contain_forbidden_product_name(self) -> None:
        forbidden = "Smart" + "Play"
        checked_suffixes = {".py", ".qss", ".json", ".md", ".txt"}
        hits: list[str] = []
        for path in PROJECT_ROOT.rglob("*"):
            if path.is_dir() or path.suffix not in checked_suffixes:
                continue
            if ".git" in path.parts or "__pycache__" in path.parts:
                continue
            if forbidden in path.read_text(encoding="utf-8", errors="ignore"):
                hits.append(str(path.relative_to(PROJECT_ROOT)))
        self.assertEqual([], hits)


if __name__ == "__main__":
    unittest.main()
