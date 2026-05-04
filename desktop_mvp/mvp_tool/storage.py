from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path

from .models import (
    AppSettings,
    AppState,
    Credential,
    ExecutionLog,
    ExecutionRun,
    PendingNightlySchedule,
    RunRecord,
    Slot,
    SlotMapping,
    SlotPositions,
    utc_now_iso,
)
from .secret_store import SecretStore, SecretStoreError


APP_DATA_DIR_NAME = "qt_scrcpy_clicker"


def default_base_dir() -> Path:
    local_appdata = os.environ.get("LOCALAPPDATA")
    if local_appdata:
        return Path(local_appdata) / APP_DATA_DIR_NAME
    return Path.home() / "AppData" / "Local" / APP_DATA_DIR_NAME


class JsonStorage:
    def __init__(
        self,
        base_dir: Path | None = None,
        app_root: Path | None = None,
        secret_store: SecretStore | None = None,
    ) -> None:
        self.base_dir = base_dir or default_base_dir()
        self.base_dir.mkdir(parents=True, exist_ok=True)
        self.app_root = app_root or Path(__file__).resolve().parents[1]
        self.secret_store = secret_store or SecretStore()
        self.state_path = self.base_dir / "state.json"
        self.legacy_logs_path = self.base_dir / "recent_logs.json"
        self.legacy_run_records_path = self.base_dir / "run_records.json"
        self.legacy_credentials_path = self.base_dir / "credentials.json"

    def load(self) -> AppState:
        legacy_timed_payload: dict | None = None
        if self.state_path.exists():
            payload = json.loads(self.state_path.read_text(encoding="utf-8"))
            if self._is_merged_payload(payload):
                state = AppState.from_dict(payload)
                state.credentials = [
                    self._deserialize_credential(item)
                    for item in payload.get("credentials", [])
                ]
                return state
            legacy_timed_payload = payload

        migrated = self._migrate_from_legacy(legacy_timed_payload)
        self.save(migrated)
        return migrated

    def save(self, state: AppState) -> None:
        state.app_meta.updated_at = utc_now_iso()
        payload = state.to_dict()
        payload["credentials"] = [self._serialize_credential(item) for item in state.credentials]
        self.state_path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def _is_merged_payload(self, payload: dict) -> bool:
        return "app_meta" in payload and "slots" in payload and "run_records" in payload

    def _migrate_from_legacy(self, legacy_timed_payload: dict | None) -> AppState:
        state = AppState()
        timed_present = (
            legacy_timed_payload is not None
            or self.legacy_logs_path.exists()
            or self.legacy_run_records_path.exists()
            or self.legacy_credentials_path.exists()
        )
        slot_fill_payload = self._load_legacy_slot_fill_payload()
        state.app_meta.migrated_from_timed_clicker = timed_present
        state.app_meta.migrated_from_slot_fill = slot_fill_payload is not None

        state.app_settings = self._build_migrated_settings(
            legacy_timed_payload,
            slot_fill_payload,
        )
        state.recent_logs = self._load_legacy_logs()
        state.run_records = self._load_legacy_run_records()
        state.execution_runs = self._load_legacy_execution_runs(legacy_timed_payload)

        if slot_fill_payload:
            state.slots = self._load_legacy_slot_fill_slots(slot_fill_payload)
            state.credentials = self._load_legacy_slot_fill_credentials(slot_fill_payload)
            state.slot_mappings = self._load_legacy_slot_fill_mappings(slot_fill_payload)
            state.slot_positions = self._load_legacy_slot_fill_positions(slot_fill_payload)
        else:
            state.credentials = self._load_legacy_timed_credentials()

        return state

    def _build_migrated_settings(
        self,
        legacy_timed_payload: dict | None,
        slot_fill_payload: dict | None,
    ) -> AppSettings:
        settings = AppSettings()
        if legacy_timed_payload:
            payload = legacy_timed_payload.get("app_settings", {})
            legacy_login_time = str(payload.get("target_time", settings.login_target_time)).strip()
            settings.login_target_time = legacy_login_time or settings.login_target_time
            settings.fill_target_time = self._shift_time_string(settings.login_target_time, seconds=-10)
            settings.lead_time_ms = int(payload.get("lead_time_ms", settings.lead_time_ms) or settings.lead_time_ms)
            settings.click_interval_ms = int(
                payload.get("click_interval_ms", settings.click_interval_ms) or settings.click_interval_ms
            )
            settings.dry_run = bool(payload.get("dry_run", settings.dry_run))
            settings.record_next_run = bool(payload.get("record_next_run", settings.record_next_run))
            settings.device_label = str(payload.get("device_label", settings.device_label))
            settings.updated_at = payload.get("updated_at", settings.updated_at)

        if slot_fill_payload:
            english_target = (
                slot_fill_payload.get("app_settings", {})
                .get("input_profiles", {})
                .get("english_target")
            )
            if english_target:
                settings.english_target_profile = str(english_target)
        return settings

    def _load_legacy_logs(self) -> list[ExecutionLog]:
        payload = self._read_json(self.legacy_logs_path, default=[])
        return [ExecutionLog.from_dict(item) for item in payload]

    def _load_legacy_run_records(self) -> list[RunRecord]:
        payload = self._read_json(self.legacy_run_records_path, default=[])
        return [RunRecord.from_dict(item) for item in payload]

    def _load_legacy_execution_runs(self, legacy_timed_payload: dict | None) -> list[ExecutionRun]:
        if not legacy_timed_payload:
            return []
        return [
            ExecutionRun.from_dict(item)
            for item in legacy_timed_payload.get("execution_runs", [])
        ]

    def _load_legacy_timed_credentials(self) -> list[Credential]:
        payload = self._read_json(self.legacy_credentials_path, default=[])
        credentials: list[Credential] = []
        for index, item in enumerate(payload):
            credentials.append(
                Credential(
                    credential_id=item.get("id", item.get("credential_id", f"legacy_{index}")),
                    name=item.get("name", f"Credential {index + 1}"),
                    ac=item.get("ac", ""),
                    pw=item.get("pw", ""),
                    notes=item.get("notes", ""),
                    order_index=index,
                    created_at=item.get("created_at", utc_now_iso()),
                    updated_at=item.get("updated_at", item.get("created_at", utc_now_iso())),
                )
            )
        return credentials

    def _load_legacy_slot_fill_payload(self) -> dict | None:
        candidates: list[Path] = [self.app_root / "data" / "app_state.json"]
        if not getattr(sys, "frozen", False):
            parent_dir = self.app_root.parent.parent
            if parent_dir.exists():
                for sibling in parent_dir.iterdir():
                    if not sibling.is_dir():
                        continue
                    candidate = sibling / "data" / "app_state.json"
                    source_main = sibling / "src" / "slot_fill_tool" / "app.py"
                    if candidate.exists() and source_main.exists():
                        candidates.append(candidate)
        seen: set[Path] = set()
        for path in candidates:
            if path in seen:
                continue
            seen.add(path)
            if path.exists():
                return self._read_json(path, default=None)
        return None

    def _load_legacy_slot_fill_slots(self, payload: dict) -> list[Slot]:
        slots = [Slot.from_dict(item) for item in payload.get("slots", [])]
        slots.sort(key=lambda item: (item.order_index, item.slot_label.lower()))
        return slots

    def _load_legacy_slot_fill_credentials(self, payload: dict) -> list[Credential]:
        credentials = [
            self._deserialize_credential(item)
            for item in payload.get("credentials", [])
        ]
        credentials.sort(key=lambda item: (item.order_index, item.name.lower()))
        return credentials

    def _load_legacy_slot_fill_mappings(self, payload: dict) -> list[SlotMapping]:
        return [SlotMapping.from_dict(item) for item in payload.get("slot_mappings", [])]

    def _load_legacy_slot_fill_positions(self, payload: dict) -> list[SlotPositions]:
        positions: list[SlotPositions] = []
        for item in payload.get("slot_positions", []):
            position = SlotPositions.from_dict(item)
            if "login_button_x" not in item:
                position.login_button_x = None
                position.login_button_y = None
            positions.append(position)
        return positions

    def _serialize_credential(self, credential: Credential) -> dict:
        protected_ac = self.secret_store.protect(credential.ac) if credential.ac else ""
        protected = self.secret_store.protect(credential.pw) if credential.pw else ""
        return {
            "credential_id": credential.credential_id,
            "name": credential.name,
            "ac_protected": protected_ac or None,
            "pw_protected": protected or None,
            "notes": credential.notes,
            "order_index": credential.order_index,
            "created_at": credential.created_at,
            "updated_at": credential.updated_at,
        }

    def _deserialize_credential(self, payload: dict) -> Credential:
        credential = Credential.from_dict(payload)
        protected_ac = payload.get("ac_protected")
        if protected_ac:
            try:
                credential.ac = self.secret_store.unprotect(protected_ac)
            except (SecretStoreError, ValueError):
                credential.ac = payload.get("ac", "")
        protected = payload.get("pw_protected")
        if protected:
            try:
                credential.pw = self.secret_store.unprotect(protected)
            except (SecretStoreError, ValueError):
                credential.pw = ""
        return credential

    @staticmethod
    def _read_json(path: Path, default):
        if not path.exists():
            return default
        return json.loads(path.read_text(encoding="utf-8"))

    @staticmethod
    def _shift_time_string(target_time: str, seconds: int) -> str:
        parsed_time = None
        for fmt in ("%H:%M:%S.%f", "%H:%M:%S"):
            try:
                parsed_time = datetime.strptime(target_time, fmt)
                break
            except ValueError:
                continue
        if parsed_time is None:
            return "06:59:50"
        shifted = parsed_time + timedelta(seconds=seconds)
        return shifted.strftime("%H:%M:%S")


class Repository:
    def __init__(self, storage: JsonStorage) -> None:
        self.storage = storage
        self.state = storage.load()

    def save(self) -> None:
        self.storage.save(self.state)

    def list_slots(self) -> list[Slot]:
        return sorted(
            self.state.slots,
            key=lambda item: (item.order_index, item.slot_label.lower()),
        )

    def list_selected_slots(self) -> list[Slot]:
        return [item for item in self.list_slots() if item.selected_for_nightly]

    def add_slot(self, slot: Slot) -> None:
        slot.created_at = slot.created_at or utc_now_iso()
        slot.updated_at = utc_now_iso()
        slot.order_index = len(self.state.slots)
        self.state.slots.append(slot)
        self.save()

    def update_slot(self, slot: Slot) -> None:
        slot.updated_at = utc_now_iso()
        for index, item in enumerate(self.state.slots):
            if item.slot_id == slot.slot_id:
                self.state.slots[index] = slot
                break
        self.save()

    def get_slot(self, slot_id: str | None) -> Slot | None:
        if not slot_id:
            return None
        return next((item for item in self.state.slots if item.slot_id == slot_id), None)

    def move_slot(self, slot_id: str, delta: int) -> None:
        ordered = self.list_slots()
        current_index = next(
            (index for index, item in enumerate(ordered) if item.slot_id == slot_id),
            None,
        )
        if current_index is None:
            return
        swap_index = current_index + delta
        if swap_index < 0 or swap_index >= len(ordered):
            return
        ordered[current_index], ordered[swap_index] = ordered[swap_index], ordered[current_index]
        self._reindex_slots(ordered)
        self.state.slots = ordered
        self.save()

    def reorder_slots(self, ordered_slot_ids: list[str]) -> None:
        ordered = self._reorder_by_ids(self.list_slots(), ordered_slot_ids, key=lambda item: item.slot_id)
        self._reindex_slots(ordered)
        self.state.slots = ordered
        self.save()

    def delete_slot(self, slot_id: str) -> None:
        self.state.slots = [item for item in self.state.slots if item.slot_id != slot_id]
        self.state.slot_mappings = [item for item in self.state.slot_mappings if item.slot_id != slot_id]
        self.state.slot_positions = [item for item in self.state.slot_positions if item.slot_id != slot_id]
        if self.state.pending_schedule is not None:
            remaining_slot_ids = [
                item for item in self.state.pending_schedule.target_slot_ids if item != slot_id
            ]
            if remaining_slot_ids:
                self.state.pending_schedule.target_slot_ids = remaining_slot_ids
            else:
                self.state.pending_schedule = None
        self._reindex_slots(self.state.slots)
        self.save()

    def list_credentials(self) -> list[Credential]:
        return sorted(
            self.state.credentials,
            key=lambda item: (item.order_index, item.name.lower()),
        )

    def add_credential(self, credential: Credential) -> None:
        credential.created_at = credential.created_at or utc_now_iso()
        credential.updated_at = utc_now_iso()
        if credential.order_index < 0:
            credential.order_index = len(self.state.credentials)
        self.state.credentials.append(credential)
        self.save()

    def update_credential(self, credential: Credential) -> None:
        credential.updated_at = utc_now_iso()
        for index, item in enumerate(self.state.credentials):
            if item.credential_id == credential.credential_id:
                self.state.credentials[index] = credential
                break
        self.save()

    def move_credential(self, credential_id: str, delta: int) -> None:
        ordered = self.list_credentials()
        current_index = next(
            (index for index, item in enumerate(ordered) if item.credential_id == credential_id),
            None,
        )
        if current_index is None:
            return
        swap_index = current_index + delta
        if swap_index < 0 or swap_index >= len(ordered):
            return
        ordered[current_index], ordered[swap_index] = ordered[swap_index], ordered[current_index]
        self._reindex_credentials(ordered)
        self.state.credentials = ordered
        self.save()

    def reorder_credentials(self, ordered_credential_ids: list[str]) -> None:
        ordered = self._reorder_by_ids(
            self.list_credentials(),
            ordered_credential_ids,
            key=lambda item: item.credential_id,
        )
        self._reindex_credentials(ordered)
        self.state.credentials = ordered
        self.save()

    def delete_credential(self, credential_id: str) -> None:
        self.state.credentials = [
            item for item in self.state.credentials if item.credential_id != credential_id
        ]
        self.state.slot_mappings = [
            item for item in self.state.slot_mappings if item.credential_id != credential_id
        ]
        self._reindex_credentials(self.state.credentials)
        self.save()

    def get_credential(self, credential_id: str | None) -> Credential | None:
        if not credential_id:
            return None
        return next(
            (item for item in self.state.credentials if item.credential_id == credential_id),
            None,
        )

    def get_mapping_for_slot(self, slot_id: str | None) -> SlotMapping | None:
        if not slot_id:
            return None
        return next(
            (item for item in self.state.slot_mappings if item.slot_id == slot_id),
            None,
        )

    def set_mapping(self, slot_id: str, credential_id: str | None) -> None:
        self.state.slot_mappings = [
            item
            for item in self.state.slot_mappings
            if item.slot_id != slot_id and item.credential_id != credential_id
        ]
        if credential_id:
            self.state.slot_mappings.append(
                SlotMapping(slot_id=slot_id, credential_id=credential_id)
            )
        self.save()

    def get_positions(self, slot_id: str) -> SlotPositions:
        existing = next(
            (item for item in self.state.slot_positions if item.slot_id == slot_id),
            None,
        )
        if existing:
            return existing
        created = SlotPositions(slot_id=slot_id)
        self.state.slot_positions.append(created)
        self.save()
        return created

    def update_positions(self, positions: SlotPositions) -> None:
        positions.updated_at = utc_now_iso()
        for index, item in enumerate(self.state.slot_positions):
            if item.slot_id == positions.slot_id:
                self.state.slot_positions[index] = positions
                break
        else:
            self.state.slot_positions.append(positions)
        self.save()

    def set_app_settings(self, settings: AppSettings) -> None:
        settings.updated_at = utc_now_iso()
        self.state.app_settings = settings
        self.save()

    def set_pending_schedule(self, pending: PendingNightlySchedule | None) -> None:
        self.state.pending_schedule = pending
        self.save()

    def append_execution_run(self, run: ExecutionRun) -> None:
        self.state.execution_runs.insert(0, run)
        self.state.execution_runs = self.state.execution_runs[:100]
        self.save()

    def replace_execution_run(self, run: ExecutionRun) -> None:
        for index, item in enumerate(self.state.execution_runs):
            if item.id == run.id:
                self.state.execution_runs[index] = run
                break
        else:
            self.state.execution_runs.insert(0, run)
        self.state.execution_runs = self.state.execution_runs[:100]
        self.save()

    def append_log(self, entry: ExecutionLog) -> None:
        self.state.recent_logs.insert(0, entry)
        self.state.recent_logs = self.state.recent_logs[:500]
        self.save()

    def clear_logs(self) -> None:
        self.state.recent_logs = []
        self.save()

    def append_run_record(self, record: RunRecord) -> None:
        self.state.run_records.insert(0, record)
        self.state.run_records = self.state.run_records[:365]
        self.save()

    def replace_run_record(self, record: RunRecord) -> None:
        for index, item in enumerate(self.state.run_records):
            if item.id == record.id:
                self.state.run_records[index] = record
                break
        else:
            self.state.run_records.insert(0, record)
        self.state.run_records = self.state.run_records[:365]
        self.save()

    def delete_run_record(self, record_id: str) -> None:
        self.state.run_records = [
            item for item in self.state.run_records if item.id != record_id
        ]
        self.save()

    @staticmethod
    def _reindex_slots(slots: list[Slot]) -> None:
        for index, item in enumerate(slots):
            item.order_index = index
            item.updated_at = utc_now_iso()

    @staticmethod
    def _reindex_credentials(credentials: list[Credential]) -> None:
        for index, item in enumerate(credentials):
            item.order_index = index
            item.updated_at = utc_now_iso()

    @staticmethod
    def _reorder_by_ids(items: list, ordered_ids: list[str], key) -> list:
        by_id = {key(item): item for item in items}
        reordered = [by_id[item_id] for item_id in ordered_ids if item_id in by_id]
        remaining = [item for item in items if key(item) not in ordered_ids]
        return reordered + remaining
