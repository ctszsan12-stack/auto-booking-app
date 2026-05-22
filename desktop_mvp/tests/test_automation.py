from __future__ import annotations

import sys
import subprocess
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from mvp_tool.automation import AdbTextInput, FillAutomationService


class RecordingBackend:
    def __init__(self) -> None:
        self.actions: list[str] = []
        self.fail_first_write = False
        self._write_calls = 0

    def click(self, x: int, y: int) -> None:
        self.actions.append(f"click:{x},{y}")

    def write(self, value: str, interval: float = 0.0) -> None:
        self._write_calls += 1
        if self.fail_first_write and self._write_calls == 1:
            raise RuntimeError("simulated write failure")
        self.actions.append(f"write:{value}:{interval:.3f}")

    def hotkey(self, *keys: str) -> None:
        self.actions.append(f"hotkey:{'+'.join(keys)}")

    def press(self, key: str) -> None:
        self.actions.append(f"press:{key}")


class RecordingClipboard:
    def __init__(self, value: str = "clipboard-before") -> None:
        self.value = value
        self.actions: list[str] = []

    def paste(self) -> str:
        self.actions.append("paste")
        return self.value

    def copy(self, value: str) -> None:
        self.actions.append(f"copy:{value}")
        self.value = value


class FailingClipboard:
    def paste(self) -> str:
        raise RuntimeError("clipboard unavailable")

    def copy(self, value: str) -> None:
        raise RuntimeError("clipboard unavailable")


class RecordingAndroidInput:
    def __init__(self, succeed: bool = True) -> None:
        self.succeed = succeed
        self.calls: list[str] = []

    def type_text(self, value: str, focus_point=None) -> tuple[bool, str]:
        self.calls.append(value)
        if self.succeed:
            return True, "adb_input_ok serial=device1"
        return False, "adb_failed"


class RecordingTitleProvider:
    def __init__(self) -> None:
        self.calls: list[tuple[int, int]] = []

    def __call__(self) -> str:
        return "QtScrcpy"

    def title_at_point(self, x: int, y: int) -> str:
        self.calls.append((x, y))
        return "Phone-6463be8d"


class FillAutomationTests(unittest.TestCase):
    def test_fill_field_clears_then_types_with_original_keyboard_method(self) -> None:
        backend = RecordingBackend()
        logs: list[str] = []
        service = FillAutomationService(
            backend=backend,
            sleeper=lambda _seconds: None,
            prefer_clipboard=False,
        )

        service.fill_field(100, 200, "fredi", "account", log_callback=logs.append)

        self.assertEqual(
            backend.actions,
            [
                "click:100,200",
                "hotkey:ctrl+a",
                "press:backspace",
                "hotkey:ctrl+a",
                "press:backspace",
                "write:fredi:0.020",
            ],
        )
        self.assertEqual(
            logs,
            [
                "Focusing account field (5 chars, attempt 1)",
                "Clearing account field (5 chars, attempt 1)",
                "Inputting account field (5 chars, attempt 1)",
                "Completed account field (5 chars, attempt 1)",
            ],
        )

    def test_fill_field_retries_once_after_failure(self) -> None:
        backend = RecordingBackend()
        backend.fail_first_write = True
        logs: list[str] = []
        service = FillAutomationService(
            backend=backend,
            sleeper=lambda _seconds: None,
            prefer_clipboard=False,
        )

        service.fill_field(10, 20, "abc", "password", log_callback=logs.append)

        self.assertEqual(backend.actions.count("click:10,20"), 2)
        self.assertIn("Retrying password field (3 chars, attempt 2)", logs)
        self.assertEqual(backend.actions[-1], "write:abc:0.020")

    def test_fill_field_pastes_special_characters_and_restores_clipboard(self) -> None:
        backend = RecordingBackend()
        clipboard = RecordingClipboard("previous-value")
        service = FillAutomationService(
            backend=backend,
            sleeper=lambda _seconds: None,
            clipboard=clipboard,
            input_strategy_order=("clipboard", "keyboard"),
        )

        service.fill_field(10, 20, "272578Cat@?*", "password")

        self.assertIn("hotkey:ctrl+v", backend.actions)
        self.assertFalse(any(action.startswith("write:") for action in backend.actions))
        self.assertEqual(
            clipboard.actions,
            ["paste", "copy:272578Cat@?*", "paste", "copy:previous-value"],
        )
        self.assertEqual(clipboard.value, "previous-value")

    def test_default_input_strategy_uses_keyboard_typing(self) -> None:
        backend = RecordingBackend()
        clipboard = RecordingClipboard("previous-value")
        service = FillAutomationService(
            backend=backend,
            sleeper=lambda _seconds: None,
            clipboard=clipboard,
        )

        service.type_text_safely("account123")

        self.assertEqual(backend.actions, ["write:account123:0.020"])
        self.assertEqual(clipboard.actions, [])

    def test_adb_input_runs_before_clipboard_and_keyboard(self) -> None:
        backend = RecordingBackend()
        clipboard = RecordingClipboard("previous-value")
        android = RecordingAndroidInput(succeed=True)
        service = FillAutomationService(
            backend=backend,
            sleeper=lambda _seconds: None,
            clipboard=clipboard,
            android_input=android,
            input_strategy_order=("adb", "clipboard", "keyboard"),
        )

        service.type_text_safely("Case@?*")

        self.assertEqual(android.calls, ["Case@?*"])
        self.assertEqual(backend.actions, [])
        self.assertEqual(clipboard.actions, [])

    def test_adb_failure_falls_back_to_clipboard(self) -> None:
        backend = RecordingBackend()
        clipboard = RecordingClipboard("previous-value")
        android = RecordingAndroidInput(succeed=False)
        service = FillAutomationService(
            backend=backend,
            sleeper=lambda _seconds: None,
            clipboard=clipboard,
            android_input=android,
            input_strategy_order=("adb", "clipboard", "keyboard"),
        )

        service.type_text_safely("Case@?*")

        self.assertEqual(android.calls, ["Case@?*"])
        self.assertIn("hotkey:ctrl+v", backend.actions)

    def test_paste_keeps_target_text_on_clipboard_until_commit_delay_finishes(self) -> None:
        backend = RecordingBackend()
        clipboard = RecordingClipboard("previous-value")
        events: list[str] = []

        def sleep(seconds: float) -> None:
            events.append(f"sleep:{seconds:.2f}:clipboard={clipboard.value}")

        service = FillAutomationService(
            backend=backend,
            sleeper=sleep,
            clipboard=clipboard,
            input_strategy_order=("clipboard", "keyboard"),
        )

        service.type_text_safely("Case@?*")

        self.assertIn(
            f"sleep:{service.PASTE_COMMIT_DELAY_SECONDS:.2f}:clipboard=Case@?*",
            events,
        )
        self.assertEqual(events[-1], f"sleep:{service.FIELD_POST_TYPE_DELAY_SECONDS:.2f}:clipboard=previous-value")

    def test_clipboard_session_restores_original_only_after_session_ends(self) -> None:
        backend = RecordingBackend()
        clipboard = RecordingClipboard("previous-value")
        service = FillAutomationService(
            backend=backend,
            sleeper=lambda _seconds: None,
            clipboard=clipboard,
            input_strategy_order=("clipboard", "keyboard"),
        )

        service.begin_clipboard_session()
        service.type_text_safely("account@123")
        self.assertEqual(clipboard.value, "account@123")
        service.type_text_safely("Pass?456")
        self.assertEqual(clipboard.value, "Pass?456")
        service.end_clipboard_session()

        self.assertEqual(clipboard.value, "previous-value")

    def test_clipboard_failure_falls_back_to_slow_keyboard(self) -> None:
        backend = RecordingBackend()
        service = FillAutomationService(
            backend=backend,
            sleeper=lambda _seconds: None,
            clipboard=FailingClipboard(),
            input_strategy_order=("clipboard", "keyboard"),
        )

        service.type_text_safely("Case@?*")

        self.assertEqual(backend.actions, ["write:Case@?*:0.020"])

    def test_account_field_uses_longer_stabilization_delays(self) -> None:
        backend = RecordingBackend()
        sleeps: list[float] = []
        service = FillAutomationService(backend=backend, sleeper=sleeps.append, prefer_clipboard=False)

        service.fill_field(100, 200, "fredi", "account")

        self.assertIn(service.ACCOUNT_FIELD_FOCUS_DELAY_SECONDS, sleeps)
        self.assertIn(service.ACCOUNT_PRE_TYPE_DELAY_SECONDS, sleeps)

    def test_password_field_uses_password_focus_delay(self) -> None:
        backend = RecordingBackend()
        sleeps: list[float] = []
        service = FillAutomationService(backend=backend, sleeper=sleeps.append, prefer_clipboard=False)

        service.fill_field(100, 200, "secret", "password")

        self.assertIn(service.PASSWORD_FIELD_FOCUS_DELAY_SECONDS, sleeps)
        self.assertIn(service.FIELD_PRE_TYPE_DELAY_SECONDS, sleeps)


class AdbTextInputTests(unittest.TestCase):
    def test_escape_input_text_keeps_symbols_and_encodes_spaces(self) -> None:
        self.assertEqual(AdbTextInput.escape_input_text("272578 Cat@?*"), "'272578%sCat@?*'")
        self.assertEqual(AdbTextInput.escape_input_text("Case A%Z"), "Case%sA%25Z")
        self.assertEqual(AdbTextInput.escape_input_text("O'Neil?"), '\'O\'"\'"\'Neil?\'')

    def test_resolves_serial_from_foreground_window_title(self) -> None:
        calls: list[list[str]] = []

        def runner(args, capture_output, text, timeout):
            calls.append(list(args))
            if args[1:] == ["devices"]:
                return subprocess.CompletedProcess(args, 0, stdout="List of devices attached\n3753cac1\tdevice\n6463be8d\tdevice\n", stderr="")
            return subprocess.CompletedProcess(args, 0, stdout="", stderr="")

        adb = AdbTextInput(
            adb_path="adb",
            title_provider=lambda: "Phone-6463be8d",
            runner=runner,
            sleeper=lambda _seconds: None,
        )

        success, message = adb.type_text("272578 Cat@?*")

        self.assertTrue(success)
        self.assertIn("6463be8d", message)
        self.assertEqual(calls[-1], ["adb", "-s", "6463be8d", "shell", "input", "text", "'272578%sCat@?*'"])

    def test_prefers_window_title_at_focus_point(self) -> None:
        calls: list[list[str]] = []
        title_provider = RecordingTitleProvider()

        def runner(args, capture_output, text, timeout):
            calls.append(list(args))
            if args[1:] == ["devices"]:
                return subprocess.CompletedProcess(args, 0, stdout="List of devices attached\n6463be8d\tdevice\n3753cac1\tdevice\n", stderr="")
            return subprocess.CompletedProcess(args, 0, stdout="", stderr="")

        adb = AdbTextInput(
            adb_path="adb",
            title_provider=title_provider,
            runner=runner,
            sleeper=lambda _seconds: None,
        )

        success, message = adb.type_text("abc", focus_point=(100, 200))

        self.assertTrue(success)
        self.assertEqual(title_provider.calls, [(100, 200)])
        self.assertIn("6463be8d", message)

    def test_does_not_use_ambiguous_short_serial_prefix(self) -> None:
        calls: list[list[str]] = []

        def runner(args, capture_output, text, timeout):
            calls.append(list(args))
            if args[1:] == ["devices"]:
                return subprocess.CompletedProcess(
                    args,
                    0,
                    stdout="List of devices attached\nR8YY91K7FGX\tdevice\nR8YY91K8KZA\tdevice\n",
                    stderr="",
                )
            return subprocess.CompletedProcess(args, 0, stdout="", stderr="")

        adb = AdbTextInput(
            adb_path="adb",
            title_provider=lambda: "Phone-R8YY91K8KZA",
            runner=runner,
            sleeper=lambda _seconds: None,
        )

        success, message = adb.type_text("abc")

        self.assertTrue(success)
        self.assertIn("R8YY91K8KZA", message)
        self.assertEqual(calls[-1][2], "R8YY91K8KZA")


if __name__ == "__main__":
    unittest.main()
