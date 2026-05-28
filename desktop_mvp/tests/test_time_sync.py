from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from mvp_tool.time_sync import sync_hko_reference


class TimeSyncTests(unittest.TestCase):
    def test_sync_snapshot_uses_current_time_with_measured_offset(self) -> None:
        with (
            patch(
                "mvp_tool.time_sync._ntp_query",
                side_effect=[(100.0, 20.0), (300.0, 10.0), (200.0, 15.0)],
            ),
            patch("mvp_tool.time_sync.time.time", return_value=1000.0),
            patch("mvp_tool.time_sync.time.monotonic", return_value=500.0),
        ):
            snapshot = sync_hko_reference(samples=3, best_sample_count=2)

        self.assertEqual(snapshot.delay_ms, 10.0)
        self.assertEqual(snapshot.offset_ms, 250.0)
        self.assertEqual(snapshot.reference_unix_at_sync, 1000.25)
        self.assertEqual(snapshot.monotonic_at_sync, 500.0)


if __name__ == "__main__":
    unittest.main()
