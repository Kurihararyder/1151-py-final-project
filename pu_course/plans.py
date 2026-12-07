"""把排好的課表存成 JSON 檔（data/plans/方案名稱.json）。"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path

_UNSAFE = re.compile(r"[^\w\-]+", re.UNICODE)


class PlanStore:
    def __init__(self, folder: Path):
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)

    def _path(self, name: str) -> Path:
        slug = _UNSAFE.sub("_", name.strip()).strip("_")[:40]
        if not slug:
            raise ValueError("方案名稱不能是空的")
        return self.folder / f"{slug}.json"

    def list(self) -> list[dict]:
        plans = []
        for path in sorted(self.folder.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            plans.append({
                "name": data.get("name", path.stem),
                "yearsem": data.get("yearsem", ""),
                "savedAt": data.get("savedAt", ""),
                "count": len(data.get("courses", [])),
                "credits": sum(c.get("credit", 0) for c in data.get("courses", [])),
            })
        return plans

    def load(self, name: str) -> dict:
        path = self._path(name)
        if not path.exists():
            raise FileNotFoundError(name)
        return json.loads(path.read_text(encoding="utf-8"))

    def save(self, name: str, yearsem: str, courses: list[dict], conflicts: list[dict]) -> dict:
        plan = {
            "name": name.strip(),
            "yearsem": yearsem,
            "savedAt": time.strftime("%Y-%m-%d %H:%M"),
            "credits": sum(c.get("credit", 0) for c in courses),
            "conflicts": conflicts,
            "courses": courses,
        }
        self._path(name).write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
        return plan

    def delete(self, name: str) -> None:
        self._path(name).unlink(missing_ok=True)
