from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any
from uuid import uuid4


SCHEMA_VERSION = 4


def utc_now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="milliseconds")


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid4().hex[:12]}"


@dataclass(slots=True)
class AppMeta:
    schema_version: int = SCHEMA_VERSION
    updated_at: str = field(default_factory=utc_now_iso)
    migrated_from_timed_clicker: bool = False
    migrated_from_slot_fill: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: dict[str, Any] | None) -> "AppMeta":
        data = payload or {}
        return cls(
            schema_version=max(int(data.get("schema_version", 0) or 0), SCHEMA_VERSION),
            updated_at=data.get("updated_at", utc_now_iso()),
            migrated_from_timed_clicker=bool(data.get("migrated_from_timed_clicker", False)),
            migrated_from_slot_fill=bool(data.get("migrated_from_slot_fill", False)),
        )


@dataclass(slots=True)
class AppSettings:
    fill_target_time: str = "06:59:50"
    login_target_time: str = "07:00:00"
    lead_time_ms: int = 500
    click_interval_ms: int = 100
    dry_run: bool = False
    record_next_run: bool = False
    device_label: str = ""
    english_target_profile: str | None = None
    ui_language: str = "en"
    window_geometry_b64: str | None = None
    window_is_maximized: bool = False
    run_splitter_sizes: list[int] = field(default_factory=list)
    middle_splitter_sizes: list[int] = field(default_factory=list)
    updated_at: str = field(default_factory=utc_now_iso)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: dict[str, Any] | None) -> "AppSettings":
        data = payload or {}
        allowed = {
            "fill_target_time",
            "login_target_time",
            "lead_time_ms",
            "click_interval_ms",
            "dry_run",
            "record_next_run",
            "device_label",
            "english_target_profile",
            "ui_language",
            "window_geometry_b64",
            "window_is_maximized",
            "run_splitter_sizes",
            "middle_splitter_sizes",
            "updated_at",
        }
        filtered = {key: value for key, value in data.items() if key in allowed}
        settings = cls(**filtered)
        settings.window_is_maximized = bool(settings.window_is_maximized)
        settings.run_splitter_sizes = [int(item) for item in (settings.run_splitter_sizes or [])]
        settings.middle_splitter_sizes = [int(item) for item in (settings.middle_splitter_sizes or [])]
        return settings


@dataclass(slots=True)
class Slot:
    slot_id: str = field(default_factory=lambda: new_id("slot"))
    slot_label: str = "New Slot"
    screen_hint: str = ""
    note: str = ""
    enabled: bool = True
    selected_for_nightly: bool = False
    order_index: int = 0
    created_at: str = field(default_factory=utc_now_iso)
    updated_at: str = field(default_factory=utc_now_iso)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "Slot":
        data = dict(payload)
        now = utc_now_iso()
        return cls(
            slot_id=data.get("slot_id", new_id("slot")),
            slot_label=data.get("slot_label", "New Slot"),
            screen_hint=data.get("screen_hint", ""),
            note=data.get("note", ""),
            enabled=bool(data.get("enabled", True)),
            selected_for_nightly=bool(
                data.get("selected_for_nightly", data.get("selected_for_fill", False))
            ),
            order_index=int(data.get("order_index", 0) or 0),
            created_at=data.get("created_at", now),
            updated_at=data.get("updated_at", data.get("created_at", now)),
        )


@dataclass(slots=True)
class Credential:
    credential_id: str = field(default_factory=lambda: new_id("cred"))
    name: str = "New Credential"
    ac: str = ""
    pw: str = ""
    notes: str = ""
    order_index: int = 0
    pw_protected: str | None = None
    created_at: str = field(default_factory=utc_now_iso)
    updated_at: str = field(default_factory=utc_now_iso)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "Credential":
        data = dict(payload)
        now = utc_now_iso()
        return cls(
            credential_id=data.get("credential_id", data.get("id", new_id("cred"))),
            name=data.get("name", "New Credential"),
            ac=data.get("ac", ""),
            pw=data.get("pw", ""),
            notes=data.get("notes", ""),
            order_index=int(data.get("order_index", 0) or 0),
            pw_protected=data.get("pw_protected"),
            created_at=data.get("created_at", now),
            updated_at=data.get("updated_at", data.get("created_at", now)),
        )


@dataclass(slots=True)
class SlotMapping:
    slot_id: str
    credential_id: str
    updated_at: str = field(default_factory=utc_now_iso)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "SlotMapping":
        return cls(
            slot_id=str(payload["slot_id"]),
            credential_id=str(payload["credential_id"]),
            updated_at=payload.get("updated_at", utc_now_iso()),
        )


@dataclass(slots=True)
class SlotPositions:
    slot_id: str
    anchor_x: int | None = None
    anchor_y: int | None = None
    account_field_x: int | None = None
    account_field_y: int | None = None
    password_field_x: int | None = None
    password_field_y: int | None = None
    login_button_x: int | None = None
    login_button_y: int | None = None
    updated_at: str = field(default_factory=utc_now_iso)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "SlotPositions":
        return cls(
            slot_id=str(payload["slot_id"]),
            anchor_x=payload.get("anchor_x"),
            anchor_y=payload.get("anchor_y"),
            account_field_x=payload.get("account_field_x"),
            account_field_y=payload.get("account_field_y"),
            password_field_x=payload.get("password_field_x"),
            password_field_y=payload.get("password_field_y"),
            login_button_x=payload.get("login_button_x"),
            login_button_y=payload.get("login_button_y"),
            updated_at=payload.get("updated_at", utc_now_iso()),
        )

    def has_anchor(self) -> bool:
        return None not in (self.anchor_x, self.anchor_y)

    def has_account_field(self) -> bool:
        return None not in (self.account_field_x, self.account_field_y)

    def has_password_field(self) -> bool:
        return None not in (self.password_field_x, self.password_field_y)

    def has_login_button(self) -> bool:
        return None not in (self.login_button_x, self.login_button_y)


@dataclass(slots=True)
class SlotExecutionResult:
    slot_id: str
    slot_label: str
    fill_status: str = "pending"
    fill_message: str = ""
    login_status: str = "pending"
    login_message: str = ""
    started_at: str | None = None
    fill_finished_at: str | None = None
    login_finished_at: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def create(cls, slot_id: str, slot_label: str) -> "SlotExecutionResult":
        return cls(slot_id=slot_id, slot_label=slot_label, started_at=utc_now_iso())

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "SlotExecutionResult":
        return cls(
            slot_id=str(payload["slot_id"]),
            slot_label=payload.get("slot_label", payload["slot_id"]),
            fill_status=payload.get("fill_status", "pending"),
            fill_message=payload.get("fill_message", ""),
            login_status=payload.get("login_status", "pending"),
            login_message=payload.get("login_message", ""),
            started_at=payload.get("started_at"),
            fill_finished_at=payload.get("fill_finished_at"),
            login_finished_at=payload.get("login_finished_at"),
        )


@dataclass(slots=True)
class ExecutionRun:
    id: str
    mode: str
    fill_target_at: str | None
    login_target_at: str | None
    started_at: str | None
    ended_at: str | None
    status: str
    stage: str
    total_slots: int
    successful_fills: int
    failed_fills: int
    successful_logins: int
    failed_logins: int
    message: str
    slot_results: list[SlotExecutionResult] = field(default_factory=list)

    @classmethod
    def create(
        cls,
        mode: str,
        total_slots: int,
        fill_target_at: str | None = None,
        login_target_at: str | None = None,
    ) -> "ExecutionRun":
        return cls(
            id=new_id("run"),
            mode=mode,
            fill_target_at=fill_target_at,
            login_target_at=login_target_at,
            started_at=None,
            ended_at=None,
            status="pending",
            stage="pending",
            total_slots=total_slots,
            successful_fills=0,
            failed_fills=0,
            successful_logins=0,
            failed_logins=0,
            message="",
        )

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["slot_results"] = [item.to_dict() for item in self.slot_results]
        return data

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "ExecutionRun":
        return cls(
            id=payload.get("id", payload.get("run_id", new_id("run"))),
            mode=payload.get("mode", "schedule_nightly"),
            fill_target_at=payload.get("fill_target_at"),
            login_target_at=payload.get("login_target_at"),
            started_at=payload.get("started_at"),
            ended_at=payload.get("ended_at", payload.get("finished_at")),
            status=payload.get("status", "pending"),
            stage=payload.get("stage", payload.get("status", "pending")),
            total_slots=int(
                payload.get(
                    "total_slots",
                    len(payload.get("slot_results", payload.get("target_slot_ids", []))),
                )
            ),
            successful_fills=int(payload.get("successful_fills", 0) or 0),
            failed_fills=int(payload.get("failed_fills", 0) or 0),
            successful_logins=int(payload.get("successful_logins", 0) or 0),
            failed_logins=int(payload.get("failed_logins", 0) or 0),
            message=payload.get("message", ""),
            slot_results=[
                SlotExecutionResult.from_dict(item)
                for item in payload.get("slot_results", [])
            ],
        )


@dataclass(slots=True)
class ExecutionLog:
    id: str
    timestamp: str
    level: str
    message: str
    run_id: str | None = None
    slot_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def create(
        cls,
        level: str,
        message: str,
        run_id: str | None = None,
        slot_id: str | None = None,
    ) -> "ExecutionLog":
        return cls(
            id=new_id("log"),
            timestamp=utc_now_iso(),
            level=level,
            message=message,
            run_id=run_id,
            slot_id=slot_id,
        )

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "ExecutionLog":
        return cls(
            id=payload.get("id", new_id("log")),
            timestamp=payload.get("timestamp", utc_now_iso()),
            level=payload.get("level", "info"),
            message=payload.get("message", ""),
            run_id=payload.get("run_id"),
            slot_id=payload.get("slot_id", payload.get("position_id")),
        )


@dataclass(slots=True)
class RunRecord:
    id: str
    run_id: str | None
    recorded_at: str
    device_label: str
    lead_time_ms: int
    click_interval_ms: int
    result_status: str
    ranking_value: int | None
    trouble_issues: str
    fastest_position_label: str
    ranking_note: str

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "RunRecord":
        normalized = dict(payload)
        normalized.setdefault("id", new_id("rec"))
        normalized.setdefault("run_id", None)
        normalized.setdefault("recorded_at", utc_now_iso())
        normalized.setdefault("device_label", "")
        normalized.setdefault("lead_time_ms", 0)
        normalized.setdefault("click_interval_ms", 0)
        if "result_status" not in normalized:
            normalized["result_status"] = (
                "partial" if normalized.get("trouble_issues") else "success"
            )
        normalized.setdefault("ranking_value", None)
        normalized.setdefault("trouble_issues", "")
        normalized.setdefault("fastest_position_label", "")
        normalized.setdefault("ranking_note", "")
        return cls(**normalized)

    @classmethod
    def create(
        cls,
        run_id: str | None,
        device_label: str,
        lead_time_ms: int,
        click_interval_ms: int,
        result_status: str,
        ranking_value: int | None,
        trouble_issues: str,
        fastest_position_label: str,
        ranking_note: str,
    ) -> "RunRecord":
        return cls(
            id=new_id("rec"),
            run_id=run_id,
            recorded_at=utc_now_iso(),
            device_label=device_label,
            lead_time_ms=lead_time_ms,
            click_interval_ms=click_interval_ms,
            result_status=result_status,
            ranking_value=ranking_value,
            trouble_issues=trouble_issues,
            fastest_position_label=fastest_position_label,
            ranking_note=ranking_note,
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class PendingNightlySchedule:
    id: str
    fill_at: str | None
    login_at: str | None
    target_slot_ids: list[str]
    created_at: str = field(default_factory=utc_now_iso)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def create(
        cls,
        fill_at: str | None,
        login_at: str | None,
        target_slot_ids: list[str],
    ) -> "PendingNightlySchedule":
        return cls(
            id=new_id("pending"),
            fill_at=fill_at,
            login_at=login_at,
            target_slot_ids=list(target_slot_ids),
        )

    @classmethod
    def from_dict(cls, payload: dict[str, Any] | None) -> "PendingNightlySchedule | None":
        if not payload:
            return None
        return cls(
            id=payload.get("id", new_id("pending")),
            fill_at=payload.get("fill_at"),
            login_at=payload.get("login_at"),
            target_slot_ids=list(payload.get("target_slot_ids", [])),
            created_at=payload.get("created_at", utc_now_iso()),
        )


@dataclass(slots=True)
class AppState:
    app_meta: AppMeta = field(default_factory=AppMeta)
    app_settings: AppSettings = field(default_factory=AppSettings)
    slots: list[Slot] = field(default_factory=list)
    credentials: list[Credential] = field(default_factory=list)
    slot_mappings: list[SlotMapping] = field(default_factory=list)
    slot_positions: list[SlotPositions] = field(default_factory=list)
    pending_schedule: PendingNightlySchedule | None = None
    execution_runs: list[ExecutionRun] = field(default_factory=list)
    recent_logs: list[ExecutionLog] = field(default_factory=list)
    run_records: list[RunRecord] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "app_meta": self.app_meta.to_dict(),
            "app_settings": self.app_settings.to_dict(),
            "slots": [item.to_dict() for item in self.slots],
            "credentials": [item.to_dict() for item in self.credentials],
            "slot_mappings": [item.to_dict() for item in self.slot_mappings],
            "slot_positions": [item.to_dict() for item in self.slot_positions],
            "pending_schedule": (
                self.pending_schedule.to_dict() if self.pending_schedule else None
            ),
            "execution_runs": [item.to_dict() for item in self.execution_runs],
            "recent_logs": [item.to_dict() for item in self.recent_logs],
            "run_records": [item.to_dict() for item in self.run_records],
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "AppState":
        return cls(
            app_meta=AppMeta.from_dict(payload.get("app_meta")),
            app_settings=AppSettings.from_dict(payload.get("app_settings")),
            slots=[Slot.from_dict(item) for item in payload.get("slots", [])],
            credentials=[Credential.from_dict(item) for item in payload.get("credentials", [])],
            slot_mappings=[SlotMapping.from_dict(item) for item in payload.get("slot_mappings", [])],
            slot_positions=[SlotPositions.from_dict(item) for item in payload.get("slot_positions", [])],
            pending_schedule=PendingNightlySchedule.from_dict(payload.get("pending_schedule")),
            execution_runs=[ExecutionRun.from_dict(item) for item in payload.get("execution_runs", [])],
            recent_logs=[ExecutionLog.from_dict(item) for item in payload.get("recent_logs", [])],
            run_records=[RunRecord.from_dict(item) for item in payload.get("run_records", [])],
        )
