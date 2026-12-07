"""中文文章的智能排版：把一段文字切成适合逐行输入的“文章行”。

排版目标（用户能直接感觉到的部分）：
- 一行不会太长，也不会只剩两三个字；
- 尽量在逗号、句号等标点处断行，而不是把词拆开；
- 行首不出现收尾标点，行尾不出现开引号/开括号；
- 每个自然段第一行带两个全角空格的视觉缩进（不参与打字计分）；
- 段与段之间留一个空行，看起来像真正的文章。

结果用 ``{"lines": [...], "gaps": [...], "indents": [...]}`` 表示：
- lines   要输入的正文行（不含缩进、不含空行）
- gaps    在这些行的下标之后插入一个仅用于显示的空白行
- indents 这些行的显示缩进（两个全角空格，仅显示，不计入输入）
"""
from __future__ import annotations

import re

_TRANS = {
    "\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"',
    "\u2013": "-", "\u2014": "-", "\u2026": "...", "\u00a0": " ",
}


def _normalize(text: str) -> str:
    for src, dst in _TRANS.items():
        text = text.replace(src, dst)
    return text.replace("\r\n", "\n").replace("\r", "\n")

# 行首不该出现的标点
_START_FORBIDDEN = "，。！？；：、）】》」』”’…—·,.;:!?)]}>"
# 行尾不该出现的标点
_END_FORBIDDEN = "（【《「『“‘([{<"
_SENT_END = "。！？!?；;…"
_CLAUSE_END = "，、；：,;:。"

INDENT = "　　"  # 两个全角空格


def _split_sentences(paragraph: str) -> list[str]:
    parts = re.split(r"(?<=[。！？!?；;…])", paragraph)
    return [p.strip() for p in parts if p.strip()]


def _wrap_paragraph(text: str, max_len: int) -> list[str]:
    """把一段（不含换行）文字折成若干行，优先在标点处断行。"""
    text = text.strip()
    if not text:
        return []
    lines: list[str] = []
    while text:
        if len(text) <= max_len:
            lines.append(text)
            break
        cut = max_len
        # 在 [max_len*0.6, max_len] 里找一个标点作为断点
        lowest = max(6, int(max_len * 0.6))
        for i in range(max_len, lowest - 1, -1):
            if i <= len(text) and text[i - 1] in _CLAUSE_END + "\n":
                cut = i
                break
        else:
            # 没有标点：行尾别停在开引号/开括号上
            while cut > lowest and text[cut - 1] in _END_FORBIDDEN:
                cut -= 1
        line, rest = text[:cut], text[cut:]
        # 行首别出现标点：能并进上一行就并；上一行已满则把末字挪到下一行
        if rest and rest[0] in _START_FORBIDDEN and len(line) >= max_len:
            moved = line[-1]
            if moved not in _END_FORBIDDEN:
                line = line[:-1]
                rest = moved + rest
        guard = 0
        while rest and rest[0] in _START_FORBIDDEN and len(line) < max_len and guard < 3:
            line += rest[0]
            rest = rest[1:]
            guard += 1
        # 行尾别停在开引号/开括号上
        while rest and line and line[-1] in _END_FORBIDDEN and len(line) < max_len + 2:
            line += rest[0]
            rest = rest[1:]
        lines.append(line)
        text = rest
    # 均衡末行：最后一行太短时从上一行挪几个字过来
    if len(lines) >= 2:
        floor = max(6, max_len // 2)
        while len(lines[-1]) < floor and len(lines[-2]) > floor:
            moved = lines[-2][-1]
            if moved in _START_FORBIDDEN:
                break
            lines[-1] = moved + lines[-1]
            lines[-2] = lines[-2][:-1]
            if lines[-2].endswith(tuple(_END_FORBIDDEN)):
                break
    return [ln for ln in lines if ln]


def _paragraphs(text: str) -> list[str]:
    """按空行/换行切自然段；单行内的连续句子仍算同一段。"""
    text = _normalize(text)
    blocks: list[str] = []
    buf: list[str] = []
    for raw in text.split("\n"):
        line = raw.strip()
        if not line:
            if buf:
                blocks.append("".join(buf))
                buf = []
            continue
        # 制表符、连续空格收拾干净
        buf.append(re.sub(r"[ \t\u00a0]+", " ", line))
    if buf:
        blocks.append("".join(buf))
    # 没有空行时，把“句号结尾 + 下一句开头”也当分段依据（长文的常见写法）
    if len(blocks) == 1 and len(blocks[0]) > 260:
        one = blocks[0]
        pieces: list[str] = []
        buf = ""
        for sent in _split_sentences(one):
            buf += sent
            if len(buf) >= 120:
                pieces.append(buf)
                buf = ""
        if buf:
            pieces.append(buf)
        if len(pieces) > 1:
            blocks = pieces
    return [b for b in blocks if b.strip()]


def layout_article(text: str, max_len: int = 28, indent: bool = True,
                   gap_between_paragraphs: bool = True) -> dict:
    """把整篇文章排成逐行练习内容。"""
    lines: list[str] = []
    gaps: list[int] = []
    indents: list[int] = []
    for block in _paragraphs(text):
        # 段内：先按句号拼到接近一行，再折行
        merged: list[str] = []
        buf = ""
        for sent in _split_sentences(block) or [block]:
            if buf and len(buf) + len(sent) > max_len:
                merged.append(buf)
                buf = sent
            else:
                buf += sent
        if buf:
            merged.append(buf)
        start_idx = len(lines)
        for piece in merged:
            lines.extend(_wrap_paragraph(piece, max_len))
        if not lines:
            continue
        if indent:
            indents.append(start_idx)
        if gap_between_paragraphs and start_idx > 0:
            # 在上一段最后一行之后留空行
            gaps.append(start_idx - 1)
    return {"lines": lines, "gaps": gaps, "indents": indents}


def layout_article_limited(text: str, max_len: int = 28, limit_chars: int = 600,
                           indent: bool = True) -> dict:
    """排版后按字数截断，仍保留段落信息。"""
    full = layout_article(text, max_len=max_len, indent=indent)
    lines: list[str] = []
    gaps: list[int] = []
    indents: list[int] = []
    total = 0
    for i, line in enumerate(full["lines"]):
        if total >= limit_chars and lines:
            break
        if i in full["indents"]:
            indents.append(len(lines))
        lines.append(line)
        if i in full["gaps"] and i < len(full["lines"]) - 1:
            gaps.append(i)
        total += len(line)
    return {"lines": lines, "gaps": gaps, "indents": indents}
