from __future__ import annotations

from datetime import datetime
import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from mvp_tool.models import AppSettings, ExecutionRun
from mvp_tool.ui.i18n import tr
from mvp_tool.ui.main_window import (
    APP_DISPLAY_NAME,
    OptionalTimeEdit,
    SLOT_TABLE_CREDENTIAL_COLUMN,
    SLOT_TABLE_HEADER_KEYS,
    SLOT_TABLE_LABEL_COLUMN,
    SLOT_TABLE_ORDER_COLUMN,
    SLOT_TABLE_SELECT_COLUMN,
    SLOT_TABLE_USE_COLUMN,
    build_app_stylesheet,
    build_preflight_state,
    build_startup_checklist_body,
    pending_schedule_has_expired,
    pending_schedule_should_clear_after_finish,
)


class UiConfigTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def test_slot_table_column_order_matches_expected_layout(self) -> None:
        self.assertEqual(
            SLOT_TABLE_HEADER_KEYS,
            (
                "table.slot.order",
                "table.slot.select",
                "table.slot.use",
                "table.slot.slot",
                "table.slot.mapped_credential",
            ),
        )
        self.assertEqual(SLOT_TABLE_ORDER_COLUMN, 0)
        self.assertEqual(SLOT_TABLE_SELECT_COLUMN, 1)
        self.assertEqual(SLOT_TABLE_USE_COLUMN, 2)
        self.assertEqual(SLOT_TABLE_LABEL_COLUMN, 3)
        self.assertEqual(SLOT_TABLE_CREDENTIAL_COLUMN, 4)

    def test_pending_schedule_only_expires_after_login_deadline(self) -> None:
        fill_at = datetime(2026, 4, 16, 6, 55, 0)
        login_at = datetime(2026, 4, 16, 7, 0, 0)
        self.assertFalse(pending_schedule_has_expired(fill_at, login_at))
        self.assertFalse(pending_schedule_has_expired(datetime(2026, 4, 16, 6, 59, 59), login_at))
        self.assertTrue(pending_schedule_has_expired(login_at, login_at))

    def test_pending_schedule_is_preserved_when_nightly_run_stops(self) -> None:
        run = ExecutionRun.create("schedule_nightly", 6)
        run.status = "stopped"
        self.assertFalse(pending_schedule_should_clear_after_finish("schedule_nightly", run))
        run.status = "completed"
        self.assertTrue(pending_schedule_should_clear_after_finish("schedule_nightly", run))
        self.assertFalse(pending_schedule_should_clear_after_finish("fill_now", run))

    def test_startup_checklist_body_formats_for_supported_languages(self) -> None:
        english_body = build_startup_checklist_body(
            "en",
            AppSettings(device_label="rack-1"),
            "US keyboard",
        )
        chinese_body = build_startup_checklist_body(
            "zh",
            AppSettings(device_label="機架一"),
            "英文輸入法",
        )

        self.assertIn("- Device: rack-1", english_body)
        self.assertIn("- Language: English", english_body)
        self.assertIn("- English input: US keyboard", english_body)
        self.assertIn("1. Go to Settings", english_body)
        self.assertIn("7. Check the slots", english_body)
        self.assertIn("裝置名稱：機架一", chinese_body)
        self.assertIn("語言：中文", chinese_body)
        self.assertIn("英文輸入設定：英文輸入法", chinese_body)
        self.assertIn("1. 到設定頁", chinese_body)
        self.assertIn("7. 勾選要使用的位置", chinese_body)

    def test_app_title_and_capture_labels_match_product_language(self) -> None:
        self.assertEqual(APP_DISPLAY_NAME, "催鍵幫v1.0")
        self.assertEqual(tr("en", "app.window_title"), "催鍵幫v1.0")
        self.assertEqual(tr("zh", "app.window_title"), "催鍵幫v1.0")
        self.assertEqual(tr("zh", "capture.anchor"), '主頁"登入"')
        self.assertEqual(tr("zh", "capture.login_button"), "登入鍵")
        self.assertNotEqual(tr("zh", "capture.anchor"), tr("zh", "capture.login_button"))

    def test_optional_time_edit_preserves_empty_and_time_values(self) -> None:
        editor = OptionalTimeEdit()
        editor.setText("")
        self.assertEqual(editor.text(), "")
        self.assertFalse(editor.is_configured())
        editor.setText("06:59:50")
        self.assertEqual(editor.text(), "06:59:50")
        self.assertTrue(editor.is_configured())

    def test_preflight_blocks_account_and_coordinate_gaps(self) -> None:
        missing_account = build_preflight_state(
            has_schedule_target=True,
            has_checked_slots=True,
            english_input_ready=True,
            account_errors=["missing account"],
            coordinate_errors=[],
            hko_ready=True,
        )
        self.assertFalse(missing_account.can_schedule)
        self.assertFalse(missing_account.account_config_ready)

        missing_coordinate = build_preflight_state(
            has_schedule_target=True,
            has_checked_slots=True,
            english_input_ready=True,
            account_errors=[],
            coordinate_errors=["missing login button"],
            hko_ready=True,
        )
        self.assertFalse(missing_coordinate.can_schedule)
        self.assertTrue(missing_coordinate.account_config_ready)
        self.assertFalse(missing_coordinate.coordinate_capture_ready)

        login_only_ready = build_preflight_state(
            has_schedule_target=True,
            has_checked_slots=True,
            english_input_ready=True,
            account_errors=[],
            coordinate_errors=[],
            hko_ready=True,
        )
        self.assertTrue(login_only_ready.can_schedule)

    def test_fluent_stylesheet_and_qrc_icons_are_available(self) -> None:
        stylesheet = build_app_stylesheet()
        self.assertIn("#202020", stylesheet)
        self.assertIn("QTabWidget::pane", stylesheet)
        self.assertFalse(QIcon(":/icons/run.svg").isNull())
        self.assertFalse(QIcon(":/icons/eye.svg").isNull())


if __name__ == "__main__":
    unittest.main()
