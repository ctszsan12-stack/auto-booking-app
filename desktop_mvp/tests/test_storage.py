from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from mvp_tool.models import AppSettings, Credential, PendingNightlySchedule, RunRecord, Slot, SlotPositions
from mvp_tool.storage import JsonStorage, Repository


class FakeSecretStore:
    def protect(self, plaintext: str) -> str:
        return f"protected::{plaintext}"

    def unprotect(self, protected_text: str) -> str:
        return protected_text.removeprefix("protected::")


class StorageTests(unittest.TestCase):
    def test_default_base_dir_uses_localappdata(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            with mock.patch.dict(os.environ, {"LOCALAPPDATA": temp_dir}):
                storage = JsonStorage(app_root=Path(temp_dir), secret_store=FakeSecretStore())

            self.assertEqual(storage.base_dir, Path(temp_dir) / "qt_scrcpy_clicker")

    def test_migration_prefers_slot_fill_slots_and_preserves_timed_settings(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            workspace = Path(temp_dir) / "workspace"
            app_root = workspace / "New project" / "desktop_mvp"
            app_root.mkdir(parents=True)
            base_dir = workspace / "legacy_local"
            base_dir.mkdir(parents=True)
            (workspace / "點位和輸入" / "src" / "slot_fill_tool").mkdir(parents=True)
            (workspace / "點位和輸入" / "data").mkdir(parents=True)
            (workspace / "點位和輸入" / "src" / "slot_fill_tool" / "app.py").write_text("", encoding="utf-8")

            (base_dir / "state.json").write_text(
                json.dumps(
                    {
                        "app_settings": {
                            "target_time": "07:00:00",
                            "lead_time_ms": 250,
                            "click_interval_ms": 80,
                            "device_label": "phone-rack",
                        },
                        "execution_runs": [],
                    }
                ),
                encoding="utf-8",
            )
            (base_dir / "recent_logs.json").write_text(
                json.dumps([{"level": "info", "message": "legacy-log"}]),
                encoding="utf-8",
            )
            (base_dir / "run_records.json").write_text(
                json.dumps([{"device_label": "rack", "lead_time_ms": 1, "click_interval_ms": 2}]),
                encoding="utf-8",
            )
            (workspace / "點位和輸入" / "data" / "app_state.json").write_text(
                json.dumps(
                    {
                        "app_settings": {
                            "input_profiles": {"english_target": "00000409"}
                        },
                        "slots": [
                            {"slot_id": "s1", "slot_label": "Phone 1", "selected_for_fill": True}
                        ],
                        "credentials": [
                            {
                                "credential_id": "c1",
                                "name": "User 1",
                                "ac": "acc",
                                "pw_protected": "protected::pw",
                            }
                        ],
                        "slot_mappings": [{"slot_id": "s1", "credential_id": "c1"}],
                        "slot_positions": [
                            {
                                "slot_id": "s1",
                                "anchor_x": 1,
                                "anchor_y": 2,
                                "account_field_x": 3,
                                "account_field_y": 4,
                                "password_field_x": 5,
                                "password_field_y": 6,
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )

            storage = JsonStorage(base_dir=base_dir, app_root=app_root, secret_store=FakeSecretStore())
            repo = Repository(storage)
            self.assertEqual(repo.state.app_settings.login_target_time, "07:00:00")
            self.assertEqual(repo.state.app_settings.fill_target_time, "06:59:50")
            self.assertEqual(repo.state.app_settings.english_target_profile, "00000409")
            self.assertEqual([slot.slot_id for slot in repo.state.slots], ["s1"])
            self.assertEqual(repo.state.credentials[0].pw, "pw")
            self.assertEqual(repo.state.credentials[0].ac, "acc")
            self.assertEqual(repo.state.recent_logs[0].message, "legacy-log")
            persisted = json.loads((base_dir / "state.json").read_text(encoding="utf-8"))
            self.assertEqual(persisted["credentials"][0]["ac_protected"], "protected::acc")
            self.assertEqual(persisted["credentials"][0]["pw_protected"], "protected::pw")
            self.assertNotIn("ac", persisted["credentials"][0])
            self.assertNotIn("pw", persisted["credentials"][0])

    def test_packaged_storage_skips_sibling_legacy_scan(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            workspace = Path(temp_dir) / "workspace"
            app_root = workspace / "New project" / "desktop_mvp"
            app_root.mkdir(parents=True)
            base_dir = workspace / "local_appdata"
            base_dir.mkdir(parents=True)
            sibling = workspace / "legacy_slot_fill"
            (sibling / "src" / "slot_fill_tool").mkdir(parents=True)
            (sibling / "data").mkdir(parents=True)
            (sibling / "src" / "slot_fill_tool" / "app.py").write_text("", encoding="utf-8")
            (sibling / "data" / "app_state.json").write_text(
                json.dumps(
                    {
                        "credentials": [{"credential_id": "legacy", "name": "Legacy"}],
                        "slots": [{"slot_id": "s1", "slot_label": "Legacy"}],
                    }
                ),
                encoding="utf-8",
            )
            had_frozen = hasattr(sys, "frozen")
            original_frozen = getattr(sys, "frozen", None)
            try:
                setattr(sys, "frozen", True)
                repo = Repository(
                    JsonStorage(base_dir=base_dir, app_root=app_root, secret_store=FakeSecretStore())
                )
            finally:
                if had_frozen:
                    setattr(sys, "frozen", original_frozen)
                else:
                    delattr(sys, "frozen")

            self.assertFalse(repo.state.app_meta.migrated_from_slot_fill)
            self.assertEqual(repo.list_credentials(), [])

    def test_pending_schedule_round_trip(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            storage = JsonStorage(base_dir=Path(temp_dir), app_root=Path(temp_dir), secret_store=FakeSecretStore())
            repo = Repository(storage)
            pending = PendingNightlySchedule.create(
                fill_at="2026-04-10T06:59:50.000",
                login_at="2026-04-10T07:00:00.000",
                target_slot_ids=["s1", "s2"],
            )
            repo.set_pending_schedule(pending)
            reloaded = Repository(JsonStorage(base_dir=Path(temp_dir), app_root=Path(temp_dir), secret_store=FakeSecretStore()))
            self.assertEqual(reloaded.state.pending_schedule.fill_at, pending.fill_at)
            self.assertEqual(reloaded.state.pending_schedule.target_slot_ids, ["s1", "s2"])

    def test_single_stage_pending_schedule_round_trip(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            storage = JsonStorage(base_dir=Path(temp_dir), app_root=Path(temp_dir), secret_store=FakeSecretStore())
            repo = Repository(storage)
            pending = PendingNightlySchedule.create(
                fill_at=None,
                login_at="2026-04-10T07:00:00.000",
                target_slot_ids=["s1"],
            )
            repo.set_pending_schedule(pending)
            reloaded = Repository(JsonStorage(base_dir=Path(temp_dir), app_root=Path(temp_dir), secret_store=FakeSecretStore()))
            self.assertIsNone(reloaded.state.pending_schedule.fill_at)
            self.assertEqual(reloaded.state.pending_schedule.login_at, pending.login_at)
            self.assertEqual(reloaded.state.pending_schedule.target_slot_ids, ["s1"])

    def test_blank_schedule_time_fields_round_trip(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            storage = JsonStorage(base_dir=Path(temp_dir), app_root=Path(temp_dir), secret_store=FakeSecretStore())
            repo = Repository(storage)
            repo.set_app_settings(AppSettings(fill_target_time="", login_target_time="07:00:00"))
            reloaded = Repository(JsonStorage(base_dir=Path(temp_dir), app_root=Path(temp_dir), secret_store=FakeSecretStore()))
            self.assertEqual(reloaded.state.app_settings.fill_target_time, "")
            self.assertEqual(reloaded.state.app_settings.login_target_time, "07:00:00")

    def test_delete_slot_removes_mapping_positions_and_pending_entry(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            storage = JsonStorage(base_dir=Path(temp_dir), app_root=Path(temp_dir), secret_store=FakeSecretStore())
            repo = Repository(storage)
            slot_a = Slot(slot_id="s1", slot_label="Phone 1", order_index=0)
            slot_b = Slot(slot_id="s2", slot_label="Phone 2", order_index=1)
            credential = Credential(credential_id="c1", name="User 1", ac="acc", pw="pw", order_index=0)
            repo.add_slot(slot_a)
            repo.add_slot(slot_b)
            repo.add_credential(credential)
            repo.set_mapping("s1", "c1")
            repo.update_positions(SlotPositions(slot_id="s1", anchor_x=1, anchor_y=2))
            repo.set_pending_schedule(
                PendingNightlySchedule.create(
                    fill_at="2026-04-10T06:59:50.000",
                    login_at="2026-04-10T07:00:00.000",
                    target_slot_ids=["s1", "s2"],
                )
            )

            repo.delete_slot("s1")

            self.assertEqual([slot.slot_id for slot in repo.list_slots()], ["s2"])
            self.assertIsNone(repo.get_mapping_for_slot("s1"))
            self.assertEqual([item.slot_id for item in repo.state.slot_positions], [])
            self.assertEqual(repo.state.pending_schedule.target_slot_ids, ["s2"])
            self.assertEqual(repo.list_slots()[0].order_index, 0)

    def test_move_credential_and_ui_language_round_trip(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            storage = JsonStorage(base_dir=Path(temp_dir), app_root=Path(temp_dir), secret_store=FakeSecretStore())
            repo = Repository(storage)
            repo.add_credential(Credential(credential_id="c1", name="First", ac="a1", pw="p1", order_index=-1))
            repo.add_credential(Credential(credential_id="c2", name="Second", ac="a2", pw="p2", order_index=-1))
            settings = repo.state.app_settings
            settings.ui_language = "zh"
            repo.set_app_settings(settings)

            repo.move_credential("c2", -1)

            self.assertEqual([item.credential_id for item in repo.list_credentials()], ["c2", "c1"])
            self.assertEqual([item.order_index for item in repo.list_credentials()], [0, 1])
            reloaded = Repository(
                JsonStorage(base_dir=Path(temp_dir), app_root=Path(temp_dir), secret_store=FakeSecretStore())
            )
            self.assertEqual(reloaded.state.app_settings.ui_language, "zh")
            self.assertEqual(reloaded.list_credentials()[0].ac, "a2")
            self.assertEqual([item.credential_id for item in reloaded.list_credentials()], ["c2", "c1"])

    def test_reorder_slots_and_credentials_round_trip(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            storage = JsonStorage(base_dir=Path(temp_dir), app_root=Path(temp_dir), secret_store=FakeSecretStore())
            repo = Repository(storage)
            repo.add_slot(Slot(slot_id="s1", slot_label="Phone 1"))
            repo.add_slot(Slot(slot_id="s2", slot_label="Phone 2"))
            repo.add_credential(Credential(credential_id="c1", name="First", ac="a1", pw="p1", order_index=-1))
            repo.add_credential(Credential(credential_id="c2", name="Second", ac="a2", pw="p2", order_index=-1))

            repo.reorder_slots(["s2", "s1"])
            repo.reorder_credentials(["c2", "c1"])

            self.assertEqual([item.slot_id for item in repo.list_slots()], ["s2", "s1"])
            self.assertEqual([item.order_index for item in repo.list_slots()], [0, 1])
            self.assertEqual([item.credential_id for item in repo.list_credentials()], ["c2", "c1"])
            self.assertEqual([item.order_index for item in repo.list_credentials()], [0, 1])

    def test_replace_run_record_preserves_identity(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            storage = JsonStorage(base_dir=Path(temp_dir), app_root=Path(temp_dir), secret_store=FakeSecretStore())
            repo = Repository(storage)
            original = RunRecord.create(
                run_id="run_1",
                device_label="rack",
                lead_time_ms=1,
                click_interval_ms=2,
                result_status="success",
                ranking_value=1,
                trouble_issues="",
                fastest_position_label="A1",
                ranking_note="first",
            )
            repo.append_run_record(original)

            updated = RunRecord(
                id=original.id,
                run_id=original.run_id,
                recorded_at=original.recorded_at,
                device_label="rack-2",
                lead_time_ms=original.lead_time_ms,
                click_interval_ms=original.click_interval_ms,
                result_status="partial",
                ranking_value=3,
                trouble_issues="issue",
                fastest_position_label="A2",
                ranking_note="updated",
            )
            repo.replace_run_record(updated)

            self.assertEqual(len(repo.state.run_records), 1)
            self.assertEqual(repo.state.run_records[0].id, original.id)
            self.assertEqual(repo.state.run_records[0].recorded_at, original.recorded_at)
            self.assertEqual(repo.state.run_records[0].device_label, "rack-2")

    def test_window_preferences_round_trip(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            storage = JsonStorage(base_dir=Path(temp_dir), app_root=Path(temp_dir), secret_store=FakeSecretStore())
            repo = Repository(storage)
            settings = repo.state.app_settings
            settings.window_geometry_b64 = "dGVzdA=="
            settings.window_is_maximized = True
            settings.run_splitter_sizes = [500, 320, 410]
            settings.middle_splitter_sizes = [280, 220]
            repo.set_app_settings(settings)

            reloaded = Repository(
                JsonStorage(base_dir=Path(temp_dir), app_root=Path(temp_dir), secret_store=FakeSecretStore())
            )

            self.assertEqual(reloaded.state.app_settings.window_geometry_b64, "dGVzdA==")
            self.assertTrue(reloaded.state.app_settings.window_is_maximized)
            self.assertEqual(reloaded.state.app_settings.run_splitter_sizes, [500, 320, 410])
            self.assertEqual(reloaded.state.app_settings.middle_splitter_sizes, [280, 220])


if __name__ == "__main__":
    unittest.main()
