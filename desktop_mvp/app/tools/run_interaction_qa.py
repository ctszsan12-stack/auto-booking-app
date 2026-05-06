from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from PySide6.QtWidgets import QApplication, QDialog, QMessageBox  # noqa: E402

from app.ui.account_manager_page import AccountDialog  # noqa: E402
from app.ui.coordinate_manager_page import CoordinateDialog  # noqa: E402
from app.ui.main_window import MainWindow  # noqa: E402


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    QMessageBox.information = lambda *args, **kwargs: QMessageBox.StandardButton.Ok
    QMessageBox.question = lambda *args, **kwargs: QMessageBox.StandardButton.Yes
    CoordinateDialog.exec = lambda self: QDialog.DialogCode.Accepted
    CoordinateDialog.coordinates = lambda self: (432, 765)
    AccountDialog.exec = lambda self: QDialog.DialogCode.Accepted
    AccountDialog.get_data = lambda self: {
        "name": "QA新增帳號",
        "account": "qa_ac",
        "password": "qa_pw",
        "note": "互動測試",
        "enabled": True,
    }

    with tempfile.TemporaryDirectory() as temp_dir:
        window = MainWindow(Path(temp_dir))
        window.resize(920, 680)
        window.show()
        app.processEvents()

        checks: list[tuple[str, bool]] = []

        window.execute_page.manage_coordinates_button.click()
        app.processEvents()
        checks.append(("執行頁進入管理座標", window.stack.currentWidget() is window.coordinate_page))

        coordinate_page = window.coordinate_page
        coordinate_page.table.selectRow(1)
        app.processEvents()
        checks.append(("座標 detail 同步 row", coordinate_page.detail_position_label.text() == "中下"))
        coordinate_page.detail_account_combo.setCurrentIndex(1)
        app.processEvents()
        checks.append(("座標帳號 dropdown 可更新", coordinate_page.selected_position()["account_id"] != ""))
        coordinate_page.capture_coordinate("account_field")
        checks.append(("座標擷取 placeholder 可寫入", coordinate_page.selected_position()["account_field"] == {"x": 432, "y": 765}))
        before_count = len(coordinate_page.positions)
        coordinate_page.add_button.click()
        app.processEvents()
        checks.append(("新增位置", len(coordinate_page.positions) == before_count + 1))
        coordinate_page.delete_button.click()
        app.processEvents()
        checks.append(("刪除位置", len(coordinate_page.positions) == before_count))

        window.show_page("accounts")
        window.account_page.add_account()
        app.processEvents()
        checks.append(("新增帳號", any(account["name"] == "QA新增帳號" for account in window.account_store.load_accounts())))
        window.on_accounts_changed()
        window.show_page("coordinates")
        combo = window.coordinate_page.table.cellWidget(0, 2)
        checks.append(("帳號變動刷新座標 dropdown", combo.findText("QA新增帳號") >= 0))

        window.show_page("results")
        window.results_page.status_combo.setCurrentText("失敗")
        window.results_page.search_edit.setText("密碼")
        app.processEvents()
        checks.append(("結果記錄 filter", window.results_page.table.rowCount() >= 1))
        window.results_page.export_results()
        checks.append(("結果記錄匯出", window.results_page.last_export_path and window.results_page.last_export_path.exists()))

        window.show_page("logs")
        window.logs_page.level_combo.setCurrentText("ERROR")
        app.processEvents()
        checks.append(("日誌 level filter", "ERROR" in window.logs_page.console.toPlainText()))
        window.logs_page.export_logs()
        checks.append(("日誌匯出", window.logs_page.last_export_path and window.logs_page.last_export_path.exists()))
        window.logs_page.clear_logs()
        checks.append(("日誌清除", not window.logs_page.console.toPlainText().strip()))

        window.show_page("settings")
        window.settings_page.device_prefix_edit.setText("QA裝置")
        window.settings_page.save_settings()
        checks.append(("設定儲存", window.settings_store.load_settings()["device_prefix"] == "QA裝置"))

        failed = [name for name, ok in checks if not ok]
        for name, ok in checks:
            print(f"{name}: {'PASS' if ok else 'FAIL'}")
        window.close()
        return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
