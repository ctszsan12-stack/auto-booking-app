from __future__ import annotations

import sys
import unittest
from datetime import datetime, timedelta
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from mvp_tool.scheduler import (
    compute_login_start_unix,
    compute_nightly_schedule,
    format_seconds_as_timedelta,
)


class SchedulerTests(unittest.TestCase):
    def test_format_seconds_as_timedelta(self) -> None:
        self.assertEqual(format_seconds_as_timedelta(3723.045), "01:02:03.045")

    def test_compute_nightly_schedule_rolls_fill_to_next_day(self) -> None:
        reference = datetime(2026, 4, 9, 23, 55, 0)
        fill_at, login_at = compute_nightly_schedule("06:59:50", "07:00:00", reference)
        self.assertEqual(fill_at, datetime(2026, 4, 10, 6, 59, 50))
        self.assertEqual(login_at, datetime(2026, 4, 10, 7, 0, 0))

    def test_compute_nightly_schedule_rejects_login_not_after_fill(self) -> None:
        reference = datetime(2026, 4, 9, 22, 0, 0)
        with self.assertRaises(ValueError):
            compute_nightly_schedule("07:00:00", "06:59:59", reference)

    def test_compute_nightly_schedule_allows_fill_only(self) -> None:
        reference = datetime(2026, 4, 9, 23, 55, 0)
        fill_at, login_at = compute_nightly_schedule("06:59:50", "", reference)
        self.assertEqual(fill_at, datetime(2026, 4, 10, 6, 59, 50))
        self.assertIsNone(login_at)

    def test_compute_nightly_schedule_allows_login_only(self) -> None:
        reference = datetime(2026, 4, 9, 23, 55, 0)
        fill_at, login_at = compute_nightly_schedule("", "07:00:00", reference)
        self.assertIsNone(fill_at)
        self.assertEqual(login_at, datetime(2026, 4, 10, 7, 0, 0))

    def test_compute_nightly_schedule_rejects_empty_targets(self) -> None:
        reference = datetime(2026, 4, 9, 22, 0, 0)
        with self.assertRaises(ValueError):
            compute_nightly_schedule("", "", reference)

    def test_login_start_applies_configured_lead_time(self) -> None:
        login_at = datetime(2026, 4, 18, 7, 0, 0)
        start_unix = compute_login_start_unix(
            login_target_at=login_at,
            lead_time_ms=450,
        )
        self.assertAlmostEqual(start_unix, login_at.timestamp() - 0.45)


if __name__ == "__main__":
    unittest.main()
