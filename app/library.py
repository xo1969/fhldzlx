"""导入文本库：把用户导入的 TXT 存在本机，随时续练或重练。"""
from __future__ import annotations

import json
import time
from pathlib import Path

from . import config as CFG


class TextLibrary:
    """user_dir()/texts 下的文本库。

    每篇文本存成单独的 .txt（UTF-8），index.json 记录标题、字数、进度等。
    进度 offset 表示「下一次从第几个字符开始」，打完一篇后归零/停在末尾。
    """

    def __init__(self, folder: Path | None = None):
        self.folder = Path(folder) if folder else (CFG.user_dir() / "texts")
        self.index_path = self.folder / "index.json"
        self._entries: list[dict] | None = None

    # ------------------------------------------------------------ 索引
    def _load(self) -> list[dict]:
        if self._entries is not None:
            return self._entries
        entries: list[dict] = []
        try:
            raw = json.loads(self.index_path.read_text(encoding="utf-8"))
            if isinstance(raw, list):
                entries = [e for e in raw if isinstance(e, dict) and e.get("id")]
        except (OSError, ValueError):
            entries = []
        # 丢弃文本文件已经丢失的条目
        entries = [e for e in entries if (self.folder / f"{e['id']}.txt").exists()]
        self._entries = entries
        return entries

    def _flush(self) -> None:
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            tmp = self.index_path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self._entries or [], ensure_ascii=False, indent=1),
                           encoding="utf-8")
            tmp.replace(self.index_path)
        except OSError:
            pass

    def list(self) -> list[dict]:
        entries = self._load()
        return sorted(entries, key=lambda e: float(e.get("updated") or 0), reverse=True)

    def get(self, text_id: str) -> dict | None:
        for entry in self._load():
            if entry.get("id") == text_id:
                return entry
        return None

    # ------------------------------------------------------------ 增删
    def add(self, title: str, text: str, encoding: str = "", source: str = "") -> dict | None:
        text = (text or "").strip("\n")
        if not text.strip():
            return None
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
        except OSError:
            return None
        now = time.time()
        text_id = f"t{int(now)}{abs(hash(title + str(len(text)))) % 10000:04d}"
        try:
            (self.folder / f"{text_id}.txt").write_text(text, encoding="utf-8")
        except OSError:
            return None
        entry = {"id": text_id, "title": (title or "导入文本").strip()[:80],
                 "chars": len(text), "offset": 0, "added": now, "updated": now,
                 "encoding": encoding, "source": str(source or "")[:300]}
        self._load().append(entry)
        self._flush()
        return entry

    def update(self, text_id: str, **fields) -> dict | None:
        entry = self.get(text_id)
        if not entry:
            return None
        entry.update({k: v for k, v in fields.items() if k in
                      ("title", "offset", "chars", "source")})
        entry["updated"] = time.time()
        self._flush()
        return entry

    def remove(self, text_id: str) -> None:
        entries = self._load()
        self._entries = [e for e in entries if e.get("id") != text_id]
        self._flush()
        try:
            (self.folder / f"{text_id}.txt").unlink()
        except OSError:
            pass

    # ------------------------------------------------------------ 内容/进度
    def load_text(self, text_id: str) -> str:
        try:
            return (self.folder / f"{text_id}.txt").read_text(encoding="utf-8")
        except OSError:
            return ""

    def progress(self, text_id: str) -> dict:
        entry = self.get(text_id) or {}
        chars = int(entry.get("chars") or 0)
        offset = int(entry.get("offset") or 0)
        offset = max(0, min(chars, offset))
        ratio = (offset / chars) if chars else 0.0
        return {"chars": chars, "offset": offset, "ratio": ratio,
                "done": offset >= chars > 0}

    def set_progress(self, text_id: str, offset: int) -> None:
        entry = self.get(text_id)
        if not entry:
            return
        chars = int(entry.get("chars") or 0)
        entry["offset"] = max(0, min(chars, int(offset)))
        entry["updated"] = time.time()
        self._flush()
