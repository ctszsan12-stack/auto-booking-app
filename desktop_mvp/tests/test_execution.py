from __future__ import annotations

import sys
import threading
import time
import unittest
from datetime import datetime, timedelta
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from mvp_tool.models import AppSettings, Credential, Slot, SlotPositions
from mvp_tool.scheduler import ExecutionRequest, NightlyExecutionEngine, SlotExecutionBundle


class FakeAutomation:
    def __init__(self, events: list[str] | None = None) -> None:
        self.actions: list[str] = []
        self.events = events

    def validate_fill(self, slot, credential, positions):
        if credential is None or positions is None or not positions.has_anchor():
            return False, "missing"
        return True, "ready"

    def validate_login(self, slot, positions):
        if positions is None or not positions.has_login_button():
            return False, "missing login"
        return True, "ready"

    def perform_click(self, x, y):
        action = f"click:{x},{y}"
        self.actions.append(action)
        if self.events is not None:
            self.events.append(action)

    def type_text(self, value):
        self.actions.append(f"type:{value}")

    def fill_field(self, x, y, value, field_name, log_callback=None, stop_checker=None):
        if stop_checker is not None:
            stop_checker()
        if log_callback is not None:
            log_callback(f"Focusing {field_name} field ({len(value)} chars, attempt 1)")
            log_callback(f"Clearing {field_name} field ({len(value)} chars, attempt 1)")
            log_callback(f"Typing {field_name} field ({len(value)} chars, attempt 1)")
        action = f"fill:{field_name}:{x},{y}:{value}"
        self.actions.append(action)
        if self.events is not None:
            self.events.append(action)
        if log_callback is not None:
            log_callback(f"Completed {field_name} field ({len(value)} chars, attempt 1)")


class MonitoringAutomation(FakeAutomation):
    def __init__(self, is_activity_active) -> None:
        super().__init__()
        self.is_activity_active = is_activity_active

    def perform_click(self, x, y):
        if not self.is_activity_active():
            raise AssertionError("activity monitor was not active before automation click")
        super().perform_click(x, y)

    def fill_field(self, x, y, value, field_name, log_callback=None, stop_checker=None):
        if not self.is_activity_active():
            raise AssertionError("activity monitor was not active before field fill")
        super().fill_field(x, y, value, field_name, log_callback=log_callback, stop_checker=stop_checker)


class FakeClicker:
    def __init__(self) -> None:
        self.actions: list[str] = []

    def click(self, x, y, pre_click_delay_ms=0):
        self.actions.append(f"login:{x},{y}")


class FakeInputProfiles:
    def __init__(self, succeed: bool = True, events: list[str] | None = None) -> None:
        self.succeed = succeed
        self.calls: list[str] = []
        self.events = events

    def switch_to_english(self, target_profile_id):
        target = target_profile_id or ""
        self.calls.append(target)
        if self.events is not None:
            self.events.append(f"switch:{target}")
        if self.succeed:
            return True, "Switched"
        return False, "Switch failed"


class FakeSnapshot:
    def estimated_unix_now(self) -> float:
        return time.time()


class ManualSnapshot:
    def __init__(self, current: float = 0.0) -> None:
        self.current = current

    def estimated_unix_now(self) -> float:
        return self.current


class RecordingClicker(FakeClicker):
    def __init__(self, snapshot: ManualSnapshot) -> None:
        super().__init__()
        self.snapshot = snapshot
        self.clicked_at: float | None = None

    def click(self, x, y, pre_click_delay_ms=0):
        self.clicked_at = self.snapshot.current
        super().click(x, y, pre_click_delay_ms=pre_click_delay_ms)


class ExecutionTests(unittest.TestCase):
    def _bundle(self, slot_id: str) -> SlotExecutionBundle:
        return SlotExecutionBundle(
            slot=Slot(slot_id=slot_id, slot_label=slot_id),
            credential=Credential(name=slot_id, ac=f"{slot_id}-ac", pw=f"{slot_id}-pw"),
            positions=SlotPositions(
                slot_id=slot_id,
                anchor_x=1,
                anchor_y=2,
                account_field_x=5,
                account_field_y=6,
                password_field_x=7,
                password_field_y=8,
                login_button_x=9,
                login_button_y=10,
            ),
        )

    def test_fill_now_uses_request_order_and_fill_flow(self) -> None:
        automation = FakeAutomation()
        log_messages: list[str] = []
        engine = NightlyExecutionEngine(
            fill_automation=automation,
            clicker=FakeClicker(),
            input_profiles=FakeInputProfiles(),
            stop_event=threading.Event(),
            log_callback=lambda entry: log_messages.append(entry.message),
        )
        request = ExecutionRequest(
            mode="fill_now",
            settings=AppSettings(english_target_profile="00000409"),
            bundles=[self._bundle("s2"), self._bundle("s1")],
        )
        run = engine.execute(request)
        self.assertEqual(run.status, "completed")
        self.assertEqual(
            automation.actions[:4],
            [
                "click:1,2",
                "fill:account:5,6:s2-ac",
                "fill:password:7,8:s2-pw",
                "click:1,2",
            ],
        )
        self.assertIn("Focusing account field (5 chars, attempt 1)", log_messages)
        self.assertIn("Completed password field (5 chars, attempt 1)", log_messages)

    def test_fill_switches_input_after_target_window_anchor_click(self) -> None:
        events: list[str] = []
        automation = FakeAutomation(events=events)
        input_profiles = FakeInputProfiles(events=events)
        engine = NightlyExecutionEngine(
            fill_automation=automation,
            clicker=FakeClicker(),
            input_profiles=input_profiles,
            stop_event=threading.Event(),
        )
        request = ExecutionRequest(
            mode="fill_now",
            settings=AppSettings(english_target_profile="00000409"),
            bundles=[self._bundle("s1")],
        )

        run = engine.execute(request)

        self.assertEqual(run.status, "completed")
        self.assertEqual(
            events[:3],
            [
                "click:1,2",
                "switch:00000409",
                "fill:account:5,6:s1-ac",
            ],
        )

    def test_schedule_nightly_performs_login_stage(self) -> None:
        clicker = FakeClicker()
        engine = NightlyExecutionEngine(
            fill_automation=FakeAutomation(),
            clicker=clicker,
            input_profiles=FakeInputProfiles(),
            stop_event=threading.Event(),
        )
        past = datetime.now() - timedelta(seconds=1)
        request = ExecutionRequest(
            mode="schedule_nightly",
            settings=AppSettings(english_target_profile="00000409"),
            bundles=[self._bundle("s1")],
            time_reference_snapshot=FakeSnapshot(),
            fill_target_at=past,
            login_target_at=past,
        )
        run = engine.execute(request)
        self.assertEqual(run.status, "completed")
        self.assertEqual(clicker.actions, ["login:9,10"])

    def test_schedule_nightly_resumes_fill_when_fill_target_is_already_past(self) -> None:
        automation = FakeAutomation()
        clicker = FakeClicker()
        engine = NightlyExecutionEngine(
            fill_automation=automation,
            clicker=clicker,
            input_profiles=FakeInputProfiles(),
            stop_event=threading.Event(),
        )
        request = ExecutionRequest(
            mode="schedule_nightly",
            settings=AppSettings(english_target_profile="00000409", lead_time_ms=0),
            bundles=[self._bundle("s1")],
            time_reference_snapshot=FakeSnapshot(),
            fill_target_at=datetime.now() - timedelta(seconds=2),
            login_target_at=datetime.now() + timedelta(milliseconds=50),
        )
        run = engine.execute(request)
        self.assertEqual(run.status, "completed")
        self.assertEqual(
            automation.actions,
            [
                "click:1,2",
                "fill:account:5,6:s1-ac",
                "fill:password:7,8:s1-pw",
                "click:1,2",
            ],
        )
        self.assertEqual(clicker.actions, ["login:9,10"])

    def test_schedule_nightly_fill_only_skips_login_stage(self) -> None:
        automation = FakeAutomation()
        clicker = FakeClicker()
        engine = NightlyExecutionEngine(
            fill_automation=automation,
            clicker=clicker,
            input_profiles=FakeInputProfiles(),
            stop_event=threading.Event(),
        )
        request = ExecutionRequest(
            mode="schedule_nightly",
            settings=AppSettings(english_target_profile="00000409"),
            bundles=[self._bundle("s1")],
            time_reference_snapshot=FakeSnapshot(),
            fill_target_at=datetime.now() - timedelta(seconds=1),
            login_target_at=None,
        )
        run = engine.execute(request)
        self.assertEqual(run.status, "completed")
        self.assertEqual(run.successful_fills, 1)
        self.assertEqual(run.successful_logins, 0)
        self.assertEqual(clicker.actions, [])
        self.assertEqual(run.slot_results[0].login_status, "skipped")

    def test_schedule_nightly_login_only_does_not_require_fill_inputs(self) -> None:
        clicker = FakeClicker()
        engine = NightlyExecutionEngine(
            fill_automation=FakeAutomation(),
            clicker=clicker,
            input_profiles=FakeInputProfiles(),
            stop_event=threading.Event(),
        )
        request = ExecutionRequest(
            mode="schedule_nightly",
            settings=AppSettings(),
            bundles=[
                SlotExecutionBundle(
                    slot=Slot(slot_id="s1", slot_label="s1"),
                    credential=None,
                    positions=SlotPositions(slot_id="s1", login_button_x=9, login_button_y=10),
                )
            ],
            time_reference_snapshot=FakeSnapshot(),
            fill_target_at=None,
            login_target_at=datetime.now() - timedelta(seconds=1),
        )
        run = engine.execute(request)
        self.assertEqual(run.status, "completed")
        self.assertEqual(clicker.actions, ["login:9,10"])
        self.assertEqual(run.slot_results[0].fill_status, "skipped")
        self.assertEqual(run.slot_results[0].login_status, "success")

    def test_schedule_nightly_clicks_at_login_target_minus_lead_time(self) -> None:
        base_unix = 2_000_000_000.0
        snapshot = ManualSnapshot(current=base_unix)
        sleeps: list[float] = []

        def sleeper(seconds: float) -> None:
            sleeps.append(seconds)
            snapshot.current += seconds

        clicker = RecordingClicker(snapshot)
        engine = NightlyExecutionEngine(
            fill_automation=FakeAutomation(),
            clicker=clicker,
            input_profiles=FakeInputProfiles(),
            stop_event=threading.Event(),
            sleeper=sleeper,
        )
        request = ExecutionRequest(
            mode="schedule_nightly",
            settings=AppSettings(lead_time_ms=500),
            bundles=[self._bundle("s1")],
            time_reference_snapshot=snapshot,
            fill_target_at=None,
            login_target_at=datetime.fromtimestamp(base_unix + 1.0),
        )

        run = engine.execute(request)

        self.assertEqual(run.status, "completed")
        self.assertEqual(clicker.actions, ["login:9,10"])
        self.assertIsNotNone(clicker.clicked_at)
        self.assertAlmostEqual(clicker.clicked_at or 0.0, base_unix + 0.5, places=3)
        self.assertLessEqual(max(sleeps), NightlyExecutionEngine.WAIT_COARSE_SLEEP_SECONDS)

    def test_wait_until_throttles_countdown_updates(self) -> None:
        snapshot = ManualSnapshot()
        sleeps: list[float] = []
        countdowns: list[str] = []

        def sleeper(seconds: float) -> None:
            sleeps.append(seconds)
            snapshot.current += seconds

        engine = NightlyExecutionEngine(
            fill_automation=FakeAutomation(),
            clicker=FakeClicker(),
            input_profiles=FakeInputProfiles(),
            stop_event=threading.Event(),
            sleeper=sleeper,
            countdown_callback=countdowns.append,
        )

        engine._wait_until(1.0, snapshot)

        self.assertLessEqual(len(countdowns), 6)
        self.assertLessEqual(max(sleeps), NightlyExecutionEngine.WAIT_COARSE_SLEEP_SECONDS)
        self.assertAlmostEqual(snapshot.current, 1.0, places=3)

    def test_missing_english_profile_fails_fill_stage(self) -> None:
        engine = NightlyExecutionEngine(
            fill_automation=FakeAutomation(),
            clicker=FakeClicker(),
            input_profiles=FakeInputProfiles(),
            stop_event=threading.Event(),
        )
        request = ExecutionRequest(
            mode="fill_now",
            settings=AppSettings(),
            bundles=[self._bundle("s1")],
        )
        run = engine.execute(request)
        self.assertEqual(run.status, "failed")
        self.assertEqual(run.slot_results[0].fill_status, "failed")

    def test_login_now_clicks_login_only_without_input_profile(self) -> None:
        automation = FakeAutomation()
        clicker = FakeClicker()
        engine = NightlyExecutionEngine(
            fill_automation=automation,
            clicker=clicker,
            input_profiles=FakeInputProfiles(),
            stop_event=threading.Event(),
        )
        request = ExecutionRequest(
            mode="login_now",
            settings=AppSettings(),
            bundles=[self._bundle("s2"), self._bundle("s1")],
        )
        run = engine.execute(request)
        self.assertEqual(run.status, "completed")
        self.assertEqual(clicker.actions, ["login:9,10", "login:9,10"])
        self.assertEqual(automation.actions, [])
        self.assertEqual([result.fill_status for result in run.slot_results], ["skipped", "skipped"])
        self.assertEqual([result.login_status for result in run.slot_results], ["success", "success"])

    def test_fill_now_activates_activity_monitor_before_actions(self) -> None:
        activity_state = {"active": False}

        def set_activity(active: bool) -> None:
            activity_state["active"] = active

        engine = NightlyExecutionEngine(
            fill_automation=MonitoringAutomation(lambda: activity_state["active"]),
            clicker=FakeClicker(),
            input_profiles=FakeInputProfiles(),
            stop_event=threading.Event(),
            activity_callback=set_activity,
        )
        request = ExecutionRequest(
            mode="fill_now",
            settings=AppSettings(english_target_profile="00000409"),
            bundles=[self._bundle("s1")],
        )
        run = engine.execute(request)
        self.assertEqual(run.status, "completed")
        self.assertFalse(activity_state["active"])


if __name__ == "__main__":
    unittest.main()
