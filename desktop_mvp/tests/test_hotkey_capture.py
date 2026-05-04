from __future__ import annotations

import sys
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from PySide6.QtWidgets import QApplication

from mvp_tool.hotkey_capture import HOTKEY_ID_CANCEL, HotkeyCaptureService


class HotkeyCaptureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication(sys.argv)

    def test_left_click_confirm_and_cancel_flow(self) -> None:
        service = HotkeyCaptureService()
        events: list[tuple] = []
        service.state_changed.connect(lambda value: events.append(("state", value)))
        service.capture_confirmed.connect(lambda key, x, y: events.append(("confirm", key, x, y)))
        service.capture_cancelled.connect(lambda key: events.append(("cancel", key)))
        service._register_cancel_hotkey = lambda: None  # type: ignore[method-assign]
        service._unregister_cancel_hotkey = lambda: None  # type: ignore[method-assign]
        service._install_mouse_hook = lambda: None  # type: ignore[method-assign]
        service._uninstall_mouse_hook = lambda: None  # type: ignore[method-assign]
        service.set_capture_guard(lambda x, y: (x, y) != (1, 1))

        self.assertTrue(service.arm("anchor"))
        service._handle_mouse_up(1, 1)
        self.assertNotIn(("confirm", "anchor", 1, 1), events)
        service._handle_mouse_up(10, 20)
        self.assertIn(("confirm", "anchor", 10, 20), events)

        self.assertTrue(service.arm("account_field"))
        service._on_hotkey_pressed(HOTKEY_ID_CANCEL)
        self.assertIn(("cancel", "account_field"), events)
        service.cleanup()


if __name__ == "__main__":
    unittest.main()
