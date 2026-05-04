from __future__ import annotations

import sys
import tempfile
import threading
from datetime import datetime, timedelta
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from mvp_tool.models import AppSettings, Credential, PendingNightlySchedule, Slot, SlotPositions
from mvp_tool.scheduler import ExecutionRequest, NightlyExecutionEngine, SlotExecutionBundle
from mvp_tool.storage import JsonStorage, Repository


class FakeSecretStore:
    def protect(self, plaintext: str) -> str:
        return f"protected::{plaintext}"

    def unprotect(self, protected_text: str) -> str:
        return protected_text.removeprefix("protected::")


class FakeAutomation:
    def __init__(self) -> None:
        self.actions: list[str] = []

    def validate_fill(self, slot, credential, positions):
        if credential is None or positions is None or not positions.has_anchor():
            return False, "missing"
        return True, "ready"

    def validate_login(self, slot, positions):
        if positions is None or not positions.has_login_button():
            return False, "missing login"
        return True, "ready"

    def perform_click(self, x, y):
        self.actions.append(f"click:{x},{y}")

    def type_text(self, value):
        self.actions.append(f"type:{value}")

    def fill_field(self, x, y, value, field_name, log_callback=None, stop_checker=None):
        if stop_checker is not None:
            stop_checker()
        if log_callback is not None:
            log_callback(f"Focusing {field_name} field ({len(value)} chars, attempt 1)")
            log_callback(f"Clearing {field_name} field ({len(value)} chars, attempt 1)")
            log_callback(f"Typing {field_name} field ({len(value)} chars, attempt 1)")
        self.actions.append(f"fill:{field_name}:{x},{y}:{value}")
        if log_callback is not None:
            log_callback(f"Completed {field_name} field ({len(value)} chars, attempt 1)")


class FakeClicker:
    def __init__(self) -> None:
        self.actions: list[str] = []

    def click(self, x, y, pre_click_delay_ms=0):
        self.actions.append(f"login:{x},{y}")


class FakeInputProfiles:
    def switch_to_english(self, target_profile_id):
        return True, f"Switched to {target_profile_id}"


class FakeSnapshot:
    def estimated_unix_now(self) -> float:
        return datetime.now().timestamp()


def main() -> int:
    results: list[tuple[str, bool, str]] = []

    with tempfile.TemporaryDirectory() as temp_dir:
        repo = Repository(
            JsonStorage(
                base_dir=Path(temp_dir),
                app_root=Path(temp_dir),
                secret_store=FakeSecretStore(),
            )
        )
        slot = Slot(slot_id="s1", slot_label="Phone 1", selected_for_nightly=True)
        credential = Credential(credential_id="c1", name="User 1", ac="acc", pw="pw")
        repo.add_slot(slot)
        repo.add_credential(credential)
        repo.set_mapping("s1", "c1")
        repo.update_positions(
            SlotPositions(
                slot_id="s1",
                anchor_x=1,
                anchor_y=2,
                account_field_x=3,
                account_field_y=4,
                password_field_x=5,
                password_field_y=6,
                login_button_x=7,
                login_button_y=8,
            )
        )
        repo.set_pending_schedule(
            PendingNightlySchedule.create(
                fill_at="2026-04-10T06:59:50.000",
                login_at="2026-04-10T07:00:00.000",
                target_slot_ids=["s1"],
            )
        )

        reloaded = Repository(
            JsonStorage(
                base_dir=Path(temp_dir),
                app_root=Path(temp_dir),
                secret_store=FakeSecretStore(),
            )
        )
        results.append(
            (
                "storage_roundtrip_slot_mapping",
                reloaded.get_mapping_for_slot("s1") is not None
                and reloaded.get_credential("c1").pw == "pw",
                "mapping and protected credential should round-trip",
            )
        )
        results.append(
            (
                "pending_schedule_roundtrip",
                reloaded.state.pending_schedule is not None
                and reloaded.state.pending_schedule.target_slot_ids == ["s1"],
                "pending nightly schedule should persist",
            )
        )

    bundle = SlotExecutionBundle(
        slot=Slot(slot_id="s1", slot_label="Phone 1"),
        credential=Credential(name="User 1", ac="acc", pw="pw"),
        positions=SlotPositions(
            slot_id="s1",
            anchor_x=1,
            anchor_y=2,
            account_field_x=3,
            account_field_y=4,
            password_field_x=5,
            password_field_y=6,
            login_button_x=7,
            login_button_y=8,
        ),
    )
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
        bundles=[bundle],
        time_reference_snapshot=FakeSnapshot(),
        fill_target_at=datetime.now() - timedelta(seconds=1),
        login_target_at=datetime.now() - timedelta(seconds=1),
    )
    run = engine.execute(request)
    results.append(
        (
            "nightly_execution_flow",
            run.status == "completed"
            and clicker.actions == ["login:7,8"]
            and automation.actions == [
                "click:1,2",
                "fill:account:3,4:acc",
                "fill:password:5,6:pw",
                "click:1,2",
            ],
            f"run.status={run.status} login_actions={clicker.actions} automation_actions={automation.actions}",
        )
    )

    failed = [name for name, ok, _ in results if not ok]
    for name, ok, detail in results:
        print(f"{name}: {'PASS' if ok else 'FAIL'} | {detail}")

    print("SUMMARY:", "PASS" if not failed else "FAIL", failed)
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
