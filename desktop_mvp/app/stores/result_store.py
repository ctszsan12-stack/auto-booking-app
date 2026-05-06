from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

from .base import JsonStore, new_id


def _sample_results() -> list[dict[str, Any]]:
    return [
        {
            "id": "res_1",
            "time": "2026-05-21 06:50:01",
            "type": "測試",
            "device": "右上",
            "status": "成功",
            "duration_ms": 152,
            "note": "測試執行一次",
        },
        {
            "id": "res_2",
            "time": "2026-05-21 06:45:00",
            "type": "排程執行",
            "device": "中上",
            "status": "成功",
            "duration_ms": 318,
            "note": "自動登入成功",
        },
        {
            "id": "res_3",
            "time": "2026-05-21 06:40:00",
            "type": "排程執行",
            "device": "左下",
            "status": "失敗",
            "duration_ms": None,
            "note": "密碼錯誤",
        },
        {
            "id": "res_4",
            "time": "2026-05-21 06:35:00",
            "type": "測試",
            "device": "右下",
            "status": "警告",
            "duration_ms": 168,
            "note": "輸入法已自動切換",
        },
    ]


class ResultStore:
    def __init__(self, base_dir: Path | None = None) -> None:
        self._store = JsonStore(base_dir, "data/results.json", _sample_results)

    def load_results(self) -> list[dict[str, Any]]:
        return list(self._store.read())

    def save_results(self, results: list[dict[str, Any]]) -> None:
        self._store.write(results)

    def append_result(self, result: dict[str, Any]) -> dict[str, Any]:
        results = self.load_results()
        item = {
            "id": result.get("id") or new_id("res"),
            "time": result.get("time") or datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "type": result.get("type", "測試"),
            "device": result.get("device", "全部"),
            "status": result.get("status", "成功"),
            "duration_ms": result.get("duration_ms"),
            "note": result.get("note", ""),
        }
        results.insert(0, item)
        self.save_results(results)
        return item
