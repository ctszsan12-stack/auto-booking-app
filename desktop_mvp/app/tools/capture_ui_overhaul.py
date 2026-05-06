from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from PySide6.QtCore import QSize  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from app.ui.main_window import MainWindow  # noqa: E402


VERSIONS = {
    "a": "version-a",
    "b": "version-b",
    "c": "version-c",
}


def capture_window(profile: str, size: QSize, output_path: Path) -> None:
    os.environ["CUIBANG_THEME_PROFILE"] = profile
    window = MainWindow(PROJECT_ROOT / "artifacts" / "ui-overhaul-v2" / "runtime" / VERSIONS[profile])
    window.resize(size)
    window.show()
    app = QApplication.instance()
    assert app is not None
    for _ in range(8):
        app.processEvents()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    window.grab().save(str(output_path))
    window.close()
    app.processEvents()


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    output_root = PROJECT_ROOT / "artifacts" / "ui-overhaul-v2"
    for profile, folder in VERSIONS.items():
        version_dir = output_root / folder
        capture_window(profile, QSize(1200, 760), version_dir / "desktop.png")
        capture_window(profile, QSize(520, 760), version_dir / "narrow.png")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
