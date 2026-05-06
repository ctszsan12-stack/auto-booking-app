from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable
from uuid import uuid4


APP_ROOT = Path(__file__).resolve().parents[1]


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid4().hex[:10]}"


class JsonStore:
    def __init__(self, base_dir: Path | None, relative_path: str, sample_factory: Callable[[], Any]) -> None:
        self.base_dir = Path(base_dir) if base_dir is not None else APP_ROOT
        self.path = self.base_dir / relative_path
        self._sample_factory = sample_factory
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            self.write(self._sample_factory())

    def read(self) -> Any:
        if not self.path.exists():
            self.write(self._sample_factory())
        with self.path.open("r", encoding="utf-8") as file:
            return json.load(file)

    def write(self, data: Any) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp_path = self.path.with_suffix(f"{self.path.suffix}.tmp")
        with temp_path.open("w", encoding="utf-8") as file:
            json.dump(data, file, ensure_ascii=False, indent=2)
            file.write("\n")
        temp_path.replace(self.path)
