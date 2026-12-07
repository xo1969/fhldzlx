"""读取本地文本文件，尽量不挑编码。"""
from __future__ import annotations

from pathlib import Path

ENCODINGS = ("utf-8-sig", "utf-8", "gb18030", "gbk", "big5", "utf-16")
MAX_CHARS = 20_000_000


class TextFileError(Exception):
    """读文件失败（文件不存在、编码无法识别、内容为空等）。"""


def read_text_file(path: str | Path, max_chars: int = MAX_CHARS) -> tuple[str, str]:
    """返回 (文本, 使用的编码)。依次尝试常见编码，避免中文 TXT 乱码。"""
    p = Path(path)
    try:
        raw = p.read_bytes()
    except OSError as exc:
        raise TextFileError(f"读取失败：{exc}") from exc
    if not raw.strip():
        raise TextFileError("文件是空的")
    for enc in ENCODINGS:
        try:
            text = raw.decode(enc)
        except (UnicodeDecodeError, LookupError):
            continue
        # 解出来的文本如果满是替换符，说明选错了编码
        if text.count("\ufffd") > max(3, len(text) // 50):
            continue
        text = text.replace("\ufeff", "").strip()
        if not text:
            raise TextFileError("文件里没有可用文字")
        return text[:max_chars], enc
    raise TextFileError("无法识别文件编码（支持 UTF-8 / GBK / BIG5 / UTF-16）")


def title_for(path: str | Path) -> str:
    """用文件名当练习标题。"""
    stem = Path(path).stem.strip()
    return stem[:24] or "导入的文本"
