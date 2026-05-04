from __future__ import annotations

import sys
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from mvp_tool.user_activity import (
    LLKHF_INJECTED,
    LLMHF_INJECTED,
    UserActivityMonitor,
    WM_KEYDOWN,
    WM_LBUTTONDOWN,
    WM_MOUSEMOVE,
    WM_MOUSEWHEEL,
    WM_SYSKEYDOWN,
)


class UserActivityMonitorTests(unittest.TestCase):
    def test_start_and_stop_toggle_active_state(self) -> None:
        monitor = UserActivityMonitor()
        calls: list[str] = []
        monitor._install_hooks = lambda: calls.append("install")  # type: ignore[method-assign]
        monitor._uninstall_hooks = lambda: calls.append("uninstall")  # type: ignore[method-assign]

        monitor.start()
        self.assertTrue(monitor.is_active)
        monitor.stop()
        self.assertFalse(monitor.is_active)
        self.assertEqual(calls, ["install", "uninstall"])

    def test_emit_activity_only_fires_once(self) -> None:
        monitor = UserActivityMonitor()
        events: list[str] = []
        monitor._uninstall_hooks = lambda: None  # type: ignore[method-assign]
        monitor.activity_detected.connect(events.append)

        monitor._active = True
        monitor._emit_activity("mouse_move")
        monitor._emit_activity("keyboard")

        self.assertEqual(events, ["mouse_move"])
        self.assertFalse(monitor.is_active)

    def test_injected_input_is_ignored(self) -> None:
        self.assertTrue(UserActivityMonitor._is_injected_mouse(LLMHF_INJECTED))
        self.assertTrue(UserActivityMonitor._is_injected_keyboard(LLKHF_INJECTED))
        self.assertFalse(UserActivityMonitor._is_injected_mouse(0))
        self.assertFalse(UserActivityMonitor._is_injected_keyboard(0))

    def test_supported_activity_messages_are_mapped(self) -> None:
        self.assertEqual(UserActivityMonitor._mouse_activity_name(WM_MOUSEMOVE), "mouse_move")
        self.assertEqual(UserActivityMonitor._mouse_activity_name(WM_LBUTTONDOWN), "mouse_click")
        self.assertEqual(UserActivityMonitor._mouse_activity_name(WM_MOUSEWHEEL), "mouse_wheel")
        self.assertIsNone(UserActivityMonitor._mouse_activity_name(WM_KEYDOWN))
        self.assertIsNone(UserActivityMonitor._mouse_activity_name(WM_SYSKEYDOWN))


if __name__ == "__main__":
    unittest.main()
