"""断点续打：把当前练习的计划与进度存到本地，下次打开继续。"""
from __future__ import annotations

import json
import time
from pathlib import Path

from .config import user_dir

MAX_PLAN_CHARS = 60_000


class ResumeStore:
    """只保留最近一局未完成的练习（resume.json）。"""

    def __init__(self, path: Path | None = None):
        self.path = Path(path) if path else user_dir() / "resume.json"

    # -- 读写 -------------------------------------------------------
    def save(self, plan: dict, state: dict) -> bool:
        plan = dict(plan or {})
        # 防御：异常大的计划不落盘（自定义文本已限制在 2000 字以内）
        size = len(str(plan.get("text") or "")) + sum(len(x) for x in plan.get("lines") or [])
        if size > MAX_PLAN_CHARS:
            return False
        payload = {
            "v": 1,
            "saved_at": time.time(),
            "plan": plan,
            "state": state,
            "progress": self._progress(state, plan),
        }
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
            tmp.replace(self.path)
            return True
        except OSError:
            return False

    def load(self) -> dict | None:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        if not isinstance(raw, dict) or raw.get("v") != 1:
            return None
        plan, state = raw.get("plan"), raw.get("state")
        if not isinstance(plan, dict) or not isinstance(state, dict):
            return None
        if not plan.get("engine") or not (plan.get("text") or plan.get("lines")):
            return None
        return raw

    def exists(self) -> bool:
        return self.load() is not None

    def clear(self) -> None:
        try:
            self.path.unlink()
        except OSError:
            pass

    # -- 展示 -------------------------------------------------------
    @staticmethod
    def _progress(state: dict, plan: dict) -> dict:
        if plan.get("engine") == "cn":
            lines = plan.get("lines") or []
            done = int(state.get("completed_chars") or 0) + len(str(state.get("buf") or ""))
            done = max(0, min(done, sum(len(x) for x in lines)))
            total = sum(len(x) for x in lines) or 1
        else:
            total = int(plan.get("total") or len(plan.get("text") or "") or 1)
            done = int(state.get("ok_count") or 0)
        elapsed = state.get("elapsed")
        if elapsed is None:
            elapsed = (state.get("stats") or {}).get("elapsed")
        return {
            "done": done,
            "total": total,
            "ratio": max(0.0, min(1.0, done / total)),
            "elapsed": float(elapsed or 0.0),
        }
