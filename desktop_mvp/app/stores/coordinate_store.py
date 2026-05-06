from __future__ import annotations

from pathlib import Path
from typing import Any

from .base import JsonStore, new_id


COORDINATE_FIELDS = (
    ("account_field", "帳號輸入框"),
    ("password_field", "密碼輸入框"),
    ("home_login_button", "主頁「登入」鍵"),
    ("login_button", "登入鍵"),
)


def empty_coordinate() -> dict[str, int | None]:
    return {"x": None, "y": None}


def _coord(x: int | None, y: int | None) -> dict[str, int | None]:
    return {"x": x, "y": y}


def _sample_positions() -> list[dict[str, Any]]:
    return [
        {
            "id": "pos_left_bottom",
            "order": 1,
            "position": "左下",
            "account_id": "acc_chan",
            "account_field": _coord(1234, 567),
            "password_field": _coord(1238, 612),
            "home_login_button": _coord(1290, 650),
            "login_button": _coord(1315, 702),
        },
        {
            "id": "pos_middle_bottom",
            "order": 2,
            "position": "中下",
            "account_id": "acc_yuki",
            "account_field": _coord(934, 568),
            "password_field": _coord(938, 612),
            "home_login_button": _coord(990, 650),
            "login_button": _coord(None, None),
        },
        {
            "id": "pos_right_top",
            "order": 3,
            "position": "右上",
            "account_id": "acc_aimee",
            "account_field": _coord(None, None),
            "password_field": _coord(None, None),
            "home_login_button": _coord(None, None),
            "login_button": _coord(None, None),
        },
        {
            "id": "pos_office",
            "order": 4,
            "position": "辦公室",
            "account_id": "",
            "account_field": _coord(None, None),
            "password_field": _coord(None, None),
            "home_login_button": _coord(None, None),
            "login_button": _coord(None, None),
        },
    ]


def coordinate_ready(coordinate: dict[str, Any] | None) -> bool:
    return bool(coordinate and coordinate.get("x") is not None and coordinate.get("y") is not None)


class CoordinateStore:
    def __init__(self, base_dir: Path | None = None) -> None:
        self._store = JsonStore(base_dir, "data/coordinates.json", _sample_positions)

    def load_positions(self) -> list[dict[str, Any]]:
        positions = list(self._store.read())
        positions.sort(key=lambda item: int(item.get("order", 0)))
        return positions

    def save_positions(self, positions: list[dict[str, Any]]) -> None:
        for index, position in enumerate(positions, start=1):
            position["order"] = index
            for key, _ in COORDINATE_FIELDS:
                position.setdefault(key, empty_coordinate())
        self._store.write(positions)

    def add_position(self) -> dict[str, Any]:
        positions = self.load_positions()
        next_order = len(positions) + 1
        position = {
            "id": new_id("pos"),
            "order": next_order,
            "position": f"位置 {next_order}",
            "account_id": "",
            "account_field": empty_coordinate(),
            "password_field": empty_coordinate(),
            "home_login_button": empty_coordinate(),
            "login_button": empty_coordinate(),
        }
        positions.append(position)
        self.save_positions(positions)
        return position

    def delete_position(self, position_id: str) -> bool:
        positions = self.load_positions()
        next_positions = [position for position in positions if position["id"] != position_id]
        self.save_positions(next_positions)
        return len(next_positions) != len(positions)

    def update_position(self, position_id: str, changes: dict[str, Any]) -> dict[str, Any] | None:
        positions = self.load_positions()
        updated: dict[str, Any] | None = None
        for position in positions:
            if position["id"] == position_id:
                position.update({key: value for key, value in changes.items() if key != "id"})
                updated = position
                break
        self.save_positions(positions)
        return updated

    def update_coordinate(self, position_id: str, field_key: str, x: int | None, y: int | None) -> dict[str, Any] | None:
        if field_key not in {key for key, _ in COORDINATE_FIELDS}:
            raise ValueError(f"Unknown coordinate field: {field_key}")
        positions = self.load_positions()
        updated: dict[str, Any] | None = None
        for position in positions:
            if position["id"] == position_id:
                position[field_key] = {"x": x, "y": y}
                updated = position
                break
        self.save_positions(positions)
        return updated

    def get_position_summary(self, account_name_lookup) -> list[dict[str, Any]]:
        summary: list[dict[str, Any]] = []
        for position in self.load_positions():
            row = {
                "order": position.get("order"),
                "position": position.get("position", ""),
                "account": account_name_lookup(position.get("account_id")),
            }
            for key, label in COORDINATE_FIELDS:
                row[key] = "已擷取" if coordinate_ready(position.get(key)) else "未擷取"
                row[f"{key}_label"] = label
            summary.append(row)
        return summary
