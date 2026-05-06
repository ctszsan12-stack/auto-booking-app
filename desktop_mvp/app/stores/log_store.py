from __future__ import annotations

from datetime import datetime
from pathlib import Path


SAMPLE_LOG_LINES = [
    "2026-05-21 06:50:01.182 [INFO] 系統啟動完成，版本 1.0.0",
    "2026-05-21 06:50:01.315 [INFO] 載入設定：config.json",
    "2026-05-21 06:50:01.386 [SUCCESS] 座標設定已完成，全部項目正常",
    "2026-05-21 06:50:01.504 [INFO] 下一次執行：2026-05-21 07:00:00",
    "2026-05-21 06:55:30.126 [WARNING] 偵測到輸入法可能不是英文，已提示用戶確認",
    "2026-05-21 06:55:30.567 [ERROR] 模擬失敗：左下位置未找到登入鍵",
]


class LogStore:
    def __init__(self, base_dir: Path | None = None) -> None:
        self.base_dir = Path(base_dir) if base_dir is not None else Path(__file__).resolve().parents[1]
        self.path = self.base_dir / "logs" / "app.log"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            self.path.write_text("\n".join(SAMPLE_LOG_LINES) + "\n", encoding="utf-8")

    def load_logs(self) -> list[str]:
        if not self.path.exists():
            self.path.write_text("\n".join(SAMPLE_LOG_LINES) + "\n", encoding="utf-8")
        return self.path.read_text(encoding="utf-8").splitlines()

    def append_log(self, level: str, message: str) -> str:
        line = f"{datetime.now():%Y-%m-%d %H:%M:%S.%f}"[:23] + f" [{level}] {message}"
        with self.path.open("a", encoding="utf-8") as file:
            file.write(line + "\n")
        return line

    def clear_logs(self) -> None:
        self.path.write_text("", encoding="utf-8")
