from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from datetime import datetime, timedelta

from PySide6.QtCore import QObject, Signal, Slot as QtSlot

from .automation import FillAutomationService, WindowsClicker
from .input_profiles import InputProfileService
from .models import (
    AppSettings,
    Credential,
    ExecutionLog,
    ExecutionRun,
    Slot as SlotModel,
    SlotExecutionResult,
    SlotPositions,
    utc_now_iso,
)
from .time_sync import TimeReferenceSnapshot


class ExecutionCancelled(RuntimeError):
    pass


@dataclass(slots=True)
class SlotExecutionBundle:
    slot: SlotModel
    credential: Credential | None
    positions: SlotPositions | None


@dataclass(slots=True)
class ExecutionRequest:
    mode: str
    settings: AppSettings
    bundles: list[SlotExecutionBundle]
    time_reference_snapshot: TimeReferenceSnapshot | None = None
    fill_target_at: datetime | None = None
    login_target_at: datetime | None = None


def parse_target_time(target_time: str) -> tuple[int, int, int, int]:
    normalized = target_time.strip()
    for fmt in ("%H:%M:%S.%f", "%H:%M:%S"):
        try:
            parsed = datetime.strptime(normalized, fmt)
            return parsed.hour, parsed.minute, parsed.second, parsed.microsecond
        except ValueError:
            continue
    raise ValueError("invalid_target_time")


def compute_next_target_datetime(target_time: str, reference_now: datetime) -> datetime | None:
    if not target_time.strip():
        return None
    parts = parse_target_time(target_time)
    target_at = reference_now.replace(
        hour=parts[0],
        minute=parts[1],
        second=parts[2],
        microsecond=parts[3],
    )
    if target_at <= reference_now:
        target_at += timedelta(days=1)
    return target_at


def compute_nightly_schedule(
    fill_target_time: str,
    login_target_time: str,
    reference_now: datetime,
) -> tuple[datetime | None, datetime | None]:
    fill_target_time = fill_target_time.strip()
    login_target_time = login_target_time.strip()
    if not fill_target_time and not login_target_time:
        raise ValueError("schedule_target_required")

    if fill_target_time and login_target_time:
        fill_parts = parse_target_time(fill_target_time)
        login_parts = parse_target_time(login_target_time)
        fill_value = fill_parts[0:3] + (fill_parts[3],)
        login_value = login_parts[0:3] + (login_parts[3],)
        if login_value <= fill_value:
            raise ValueError("login_target_must_be_after_fill_target")

        fill_at = reference_now.replace(
            hour=fill_parts[0],
            minute=fill_parts[1],
            second=fill_parts[2],
            microsecond=fill_parts[3],
        )
        if fill_at <= reference_now:
            fill_at += timedelta(days=1)

        login_at = fill_at.replace(
            hour=login_parts[0],
            minute=login_parts[1],
            second=login_parts[2],
            microsecond=login_parts[3],
        )
        if login_at <= fill_at:
            raise ValueError("login_target_must_be_after_fill_target")
        return fill_at, login_at

    return (
        compute_next_target_datetime(fill_target_time, reference_now),
        compute_next_target_datetime(login_target_time, reference_now),
    )


def format_seconds_as_timedelta(value: float) -> str:
    total_milliseconds = max(0, int(value * 1000))
    total_seconds, milliseconds = divmod(total_milliseconds, 1000)
    hours, remainder = divmod(total_seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}.{milliseconds:03d}"


def compute_login_start_unix(login_target_at: datetime, lead_time_ms: int) -> float:
    return login_target_at.timestamp() - (max(0, lead_time_ms) / 1000.0)


class NightlyExecutionEngine:
    INPUT_SWITCH_SETTLE_DELAY_SECONDS = 0.35
    COUNTDOWN_UPDATE_INTERVAL_SECONDS = 0.25
    WAIT_COARSE_SLEEP_SECONDS = 0.05
    WAIT_FINE_SLEEP_SECONDS = 0.005
    WAIT_FINAL_SLEEP_SECONDS = 0.001
    WAIT_SPIN_THRESHOLD_SECONDS = 0.003

    def __init__(
        self,
        fill_automation: FillAutomationService | None = None,
        clicker: WindowsClicker | None = None,
        input_profiles: InputProfileService | None = None,
        stop_event: threading.Event | None = None,
        log_callback=None,
        run_callback=None,
        countdown_callback=None,
        activity_callback=None,
        sleeper=None,
    ) -> None:
        self.fill_automation = fill_automation or FillAutomationService()
        self.clicker = clicker or WindowsClicker()
        self.input_profiles = input_profiles or InputProfileService()
        self.stop_event = stop_event or threading.Event()
        self.log_callback = log_callback or (lambda _entry: None)
        self.run_callback = run_callback or (lambda _run: None)
        self.countdown_callback = countdown_callback or (lambda _value: None)
        self.activity_callback = activity_callback or (lambda _active: None)
        self._sleep = sleeper or time.sleep

    def execute(self, request: ExecutionRequest) -> ExecutionRun:
        run = ExecutionRun.create(
            mode=request.mode,
            total_slots=len(request.bundles),
            fill_target_at=request.fill_target_at.isoformat(timespec="milliseconds")
            if request.fill_target_at
            else None,
            login_target_at=request.login_target_at.isoformat(timespec="milliseconds")
            if request.login_target_at
            else None,
        )
        run.started_at = utc_now_iso()
        run.message = "Pending"
        run.slot_results = [
            SlotExecutionResult.create(bundle.slot.slot_id, bundle.slot.slot_label)
            for bundle in request.bundles
        ]
        self._emit_run(run)

        try:
            if request.mode == "schedule_nightly":
                if request.time_reference_snapshot is None or (
                    request.fill_target_at is None and request.login_target_at is None
                ):
                    raise RuntimeError("hko_reference_not_synced")
                if request.fill_target_at is not None:
                    run.status = "waiting"
                    run.stage = "waiting_fill"
                    run.message = "Waiting for fill stage"
                    self.activity_callback(False)
                    self._emit_log("info", "waiting_for_fill_stage", run.id)
                    self._emit_run(run)
                    self._wait_until(
                        request.fill_target_at.timestamp(),
                        request.time_reference_snapshot,
                    )

            if request.mode == "login_now":
                self._mark_fill_stage_skipped_for_login_only(run)
                self._run_login_stage(run, request)
            elif request.mode == "schedule_nightly" and request.fill_target_at is None:
                self._mark_fill_stage_skipped_for_login_only(run)
            else:
                self._run_fill_stage(run, request)
                if request.mode == "schedule_nightly" and request.login_target_at is None:
                    self._mark_login_stage_skipped_for_fill_only(run)

            if request.mode == "schedule_nightly" and request.login_target_at is not None:
                assert request.time_reference_snapshot is not None
                login_start_unix = compute_login_start_unix(
                    request.login_target_at,
                    request.settings.lead_time_ms,
                )
                run.status = "waiting"
                run.stage = "waiting_login"
                run.message = "Waiting for login stage"
                self.activity_callback(False)
                self._emit_log(
                    "info",
                    (
                        "login_lead_applied "
                        f"lead_ms={request.settings.lead_time_ms} "
                        f"slots={run.successful_fills}"
                    ),
                    run.id,
                )
                self._emit_log("info", "waiting_for_login_stage", run.id)
                self._emit_run(run)
                self._wait_until(login_start_unix, request.time_reference_snapshot)
                self._run_login_stage(run, request)

            self._finalize_run(run)
        except ExecutionCancelled:
            run.status = "stopped"
            run.stage = "stopped"
            run.message = "Execution stopped"
            run.ended_at = utc_now_iso()
            self._emit_log("warn", "execution_stopped", run.id)
            self._emit_run(run)
        except Exception as exc:
            run.status = "failed"
            run.stage = "failed"
            run.message = str(exc)
            run.ended_at = utc_now_iso()
            self._emit_log("error", str(exc), run.id)
            self._emit_run(run)
        finally:
            self.activity_callback(False)
            self.countdown_callback("--:--:--.---")
        return run

    def _mark_fill_stage_skipped_for_login_only(self, run: ExecutionRun) -> None:
        for slot_result in run.slot_results:
            slot_result.fill_status = "skipped"
            slot_result.fill_message = "skipped_login_only"
            slot_result.fill_finished_at = utc_now_iso()
        self._emit_run(run)

    def _mark_login_stage_skipped_for_fill_only(self, run: ExecutionRun) -> None:
        for slot_result in run.slot_results:
            if slot_result.login_status == "pending":
                slot_result.login_status = "skipped"
                slot_result.login_message = "skipped_fill_only"
                slot_result.login_finished_at = utc_now_iso()
        self._emit_run(run)

    def _run_fill_stage(self, run: ExecutionRun, request: ExecutionRequest) -> None:
        self.activity_callback(True)
        run.status = "running"
        run.stage = "filling"
        run.message = "Filling account credentials"
        self._emit_log("info", "fill_stage_started", run.id)
        self._emit_run(run)

        begin_clipboard_session = getattr(self.fill_automation, "begin_clipboard_session", None)
        end_clipboard_session = getattr(self.fill_automation, "end_clipboard_session", None)
        if not request.settings.dry_run and callable(begin_clipboard_session):
            begin_clipboard_session()

        try:
            for bundle, slot_result in zip(request.bundles, run.slot_results):
                self._run_fill_slot(run, request, bundle, slot_result)
        finally:
            if not request.settings.dry_run and callable(end_clipboard_session):
                end_clipboard_session()

    def _run_fill_slot(
        self,
        run: ExecutionRun,
        request: ExecutionRequest,
        bundle: SlotExecutionBundle,
        slot_result: SlotExecutionResult,
    ) -> None:
        self._check_stop()
        ready, message = self.fill_automation.validate_fill(
            bundle.slot,
            bundle.credential,
            bundle.positions,
        )
        if not ready:
            slot_result.fill_status = "failed"
            slot_result.fill_message = message
            slot_result.fill_finished_at = utc_now_iso()
            run.failed_fills += 1
            self._emit_log("error", message, run.id, bundle.slot.slot_id)
            self._emit_run(run)
            return

        if not request.settings.english_target_profile:
            slot_result.fill_status = "failed"
            slot_result.fill_message = "english_input_profile_not_configured"
            slot_result.fill_finished_at = utc_now_iso()
            run.failed_fills += 1
            self._emit_log("error", "english_input_profile_not_configured", run.id, bundle.slot.slot_id)
            self._emit_run(run)
            return

        try:
            self._emit_log(
                "info",
                f"fill_slot_started label={bundle.slot.slot_label} dry_run={request.settings.dry_run}",
                run.id,
                bundle.slot.slot_id,
            )
            if not request.settings.dry_run:
                self._emit_log("info", "anchor_click_before_fill", run.id, bundle.slot.slot_id)
                self.fill_automation.perform_click(bundle.positions.anchor_x, bundle.positions.anchor_y)
                self._check_stop()

            if request.settings.dry_run:
                switched, switch_message = True, "dry_run_skip_switch_to_english"
            else:
                switched, switch_message = self.input_profiles.switch_to_english(
                    request.settings.english_target_profile
                )
            self._emit_log("info", switch_message, run.id, bundle.slot.slot_id)
            if not switched:
                slot_result.fill_status = "failed"
                slot_result.fill_message = switch_message
                slot_result.fill_finished_at = utc_now_iso()
                run.failed_fills += 1
                return
            if not request.settings.dry_run:
                self._sleep(self.INPUT_SWITCH_SETTLE_DELAY_SECONDS)
                self._check_stop()

                self.fill_automation.fill_field(
                    bundle.positions.account_field_x,
                    bundle.positions.account_field_y,
                    bundle.credential.ac,
                    "account",
                    log_callback=lambda message, run_id=run.id, slot_id=bundle.slot.slot_id: self._emit_log(
                        "info",
                        message,
                        run_id,
                        slot_id,
                    ),
                    stop_checker=self._check_stop,
                )
                self._check_stop()
                self.fill_automation.fill_field(
                    bundle.positions.password_field_x,
                    bundle.positions.password_field_y,
                    bundle.credential.pw,
                    "password",
                    log_callback=lambda message, run_id=run.id, slot_id=bundle.slot.slot_id: self._emit_log(
                        "info",
                        message,
                        run_id,
                        slot_id,
                    ),
                    stop_checker=self._check_stop,
                )
                self._check_stop()
                self._emit_log("info", "anchor_click_after_fill", run.id, bundle.slot.slot_id)
                self.fill_automation.perform_click(bundle.positions.anchor_x, bundle.positions.anchor_y)
            slot_result.fill_status = "success"
            slot_result.fill_message = "fill_completed"
            slot_result.fill_finished_at = utc_now_iso()
            run.successful_fills += 1
            self._emit_log("info", "fill_completed", run.id, bundle.slot.slot_id)
        except ExecutionCancelled:
            raise
        except Exception as exc:
            slot_result.fill_status = "failed"
            slot_result.fill_message = str(exc)
            slot_result.fill_finished_at = utc_now_iso()
            run.failed_fills += 1
            self._emit_log("error", str(exc), run.id, bundle.slot.slot_id)
        finally:
            self._emit_run(run)

    def _run_login_stage(self, run: ExecutionRun, request: ExecutionRequest) -> None:
        self.activity_callback(True)
        run.status = "running"
        run.stage = "logging_in"
        run.message = "Clicking login buttons"
        self._emit_log("info", "login_stage_started", run.id)
        self._emit_run(run)

        if request.mode == "login_now" or (
            request.mode == "schedule_nightly" and request.fill_target_at is None
        ):
            login_targets = list(zip(request.bundles, run.slot_results))
        else:
            successful_fill_slot_ids = {
                result.slot_id for result in run.slot_results if result.fill_status == "success"
            }
            login_targets = [
                (bundle, result)
                for bundle, result in zip(request.bundles, run.slot_results)
                if result.slot_id in successful_fill_slot_ids
            ]
        for index, (bundle, slot_result) in enumerate(login_targets):
            self._check_stop()
            ready, message = self.fill_automation.validate_login(bundle.slot, bundle.positions)
            if not ready:
                slot_result.login_status = "failed"
                slot_result.login_message = message
                slot_result.login_finished_at = utc_now_iso()
                run.failed_logins += 1
                self._emit_log("error", message, run.id, bundle.slot.slot_id)
                self._emit_run(run)
                continue

            try:
                self._emit_log(
                    "info",
                    f"login_click_started label={bundle.slot.slot_label} dry_run={request.settings.dry_run}",
                    run.id,
                    bundle.slot.slot_id,
                )
                if not request.settings.dry_run:
                    self.clicker.click(
                        bundle.positions.login_button_x,
                        bundle.positions.login_button_y,
                    )
                slot_result.login_status = "success"
                slot_result.login_message = "login_click_completed"
                slot_result.login_finished_at = utc_now_iso()
                run.successful_logins += 1
                self._emit_log("info", "login_click_completed", run.id, bundle.slot.slot_id)
            except ExecutionCancelled:
                raise
            except Exception as exc:
                slot_result.login_status = "failed"
                slot_result.login_message = str(exc)
                slot_result.login_finished_at = utc_now_iso()
                run.failed_logins += 1
                self._emit_log("error", str(exc), run.id, bundle.slot.slot_id)
            finally:
                self._emit_run(run)

            if index < len(login_targets) - 1 and request.settings.click_interval_ms > 0:
                pause_until = time.time() + (request.settings.click_interval_ms / 1000.0)
                while time.time() < pause_until:
                    self._check_stop()
                    time.sleep(0.01)

        if request.mode != "login_now":
            for slot_result in run.slot_results:
                if slot_result.fill_status != "success" and slot_result.login_status == "pending":
                    slot_result.login_status = "skipped"
                    slot_result.login_message = "skipped_because_fill_failed"

    def _finalize_run(self, run: ExecutionRun) -> None:
        run.ended_at = utc_now_iso()
        if run.mode == "fill_now":
            if run.failed_fills and run.successful_fills:
                run.status = "partial"
                run.message = f"{run.successful_fills} fill(s) succeeded, {run.failed_fills} failed"
            elif run.failed_fills:
                run.status = "failed"
                run.message = f"{run.failed_fills} fill(s) failed"
            else:
                run.status = "completed"
                run.message = f"Filled {run.successful_fills} slot(s)"
        elif run.mode == "login_now":
            if run.failed_logins and run.successful_logins:
                run.status = "partial"
                run.message = (
                    f"{run.successful_logins} login click(s) succeeded, "
                    f"{run.failed_logins} failed"
                )
            elif run.failed_logins:
                run.status = "failed"
                run.message = f"{run.failed_logins} login click(s) failed"
            else:
                run.status = "completed"
                run.message = f"Clicked {run.successful_logins} login button(s)"
        else:
            total_failures = run.failed_fills + run.failed_logins
            total_success = run.successful_fills + run.successful_logins
            if total_failures and total_success:
                run.status = "partial"
                run.message = (
                    f"fill {run.successful_fills}/{run.total_slots}, "
                    f"login {run.successful_logins}/{run.successful_fills}"
                )
            elif total_failures:
                run.status = "failed"
                run.message = "Nightly flow failed"
            elif run.login_target_at is None:
                run.status = "completed"
                run.message = f"Filled {run.successful_fills} slot(s)"
            elif run.fill_target_at is None:
                run.status = "completed"
                run.message = f"Clicked {run.successful_logins} login button(s)"
            else:
                run.status = "completed"
                run.message = (
                    f"Filled {run.successful_fills} slot(s), "
                    f"clicked {run.successful_logins} login button(s)"
                )
        run.stage = run.status
        self._emit_log("info", "execution_completed", run.id)
        self._emit_run(run)

    def _wait_until(
        self,
        target_unix: float,
        snapshot: TimeReferenceSnapshot,
    ) -> None:
        next_countdown_update = 0.0
        while True:
            remaining_seconds = target_unix - snapshot.estimated_unix_now()
            if remaining_seconds <= 0:
                return
            self._check_stop()
            now_monotonic = time.monotonic()
            if now_monotonic >= next_countdown_update:
                self.countdown_callback(format_seconds_as_timedelta(remaining_seconds))
                next_countdown_update = now_monotonic + self.COUNTDOWN_UPDATE_INTERVAL_SECONDS

            if remaining_seconds <= self.WAIT_SPIN_THRESHOLD_SECONDS and self._sleep is time.sleep:
                continue
            if remaining_seconds > 0.25:
                sleep_seconds = min(self.WAIT_COARSE_SLEEP_SECONDS, remaining_seconds - 0.20)
            elif remaining_seconds > 0.03:
                sleep_seconds = min(self.WAIT_FINE_SLEEP_SECONDS, remaining_seconds / 2)
            else:
                sleep_seconds = min(self.WAIT_FINAL_SLEEP_SECONDS, remaining_seconds)
            self._sleep(max(0.0, sleep_seconds))

    def _check_stop(self) -> None:
        if self.stop_event.is_set():
            raise ExecutionCancelled()

    def _emit_log(
        self,
        level: str,
        message: str,
        run_id: str | None = None,
        slot_id: str | None = None,
    ) -> None:
        self.log_callback(ExecutionLog.create(level, message, run_id, slot_id))

    def _emit_run(self, run: ExecutionRun) -> None:
        self.run_callback(run)


class ExecutionWorker(QObject):
    log_emitted = Signal(object)
    run_updated = Signal(object)
    finished = Signal()
    countdown_updated = Signal(str)
    activity_changed = Signal(bool)

    def __init__(self) -> None:
        super().__init__()
        self._request: ExecutionRequest | None = None
        self._stop_event = threading.Event()

    def configure(self, request: ExecutionRequest) -> None:
        self._request = request
        self._stop_event.clear()

    def request_stop(self) -> None:
        self._stop_event.set()

    @QtSlot()
    def run(self) -> None:
        if self._request is None:
            self.log_emitted.emit(ExecutionLog.create("error", "execution_not_configured"))
            self.finished.emit()
            return

        engine = NightlyExecutionEngine(
            stop_event=self._stop_event,
            log_callback=self.log_emitted.emit,
            run_callback=self.run_updated.emit,
            countdown_callback=self.countdown_updated.emit,
            activity_callback=self.activity_changed.emit,
        )
        try:
            engine.execute(self._request)
        finally:
            self.finished.emit()
