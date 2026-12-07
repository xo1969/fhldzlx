"""可选的 AI 出题：调用 OpenAI 兼容的 Chat Completions 接口。

不依赖第三方库，只用标准库 urllib；密钥只保存在本机 settings.json。
"""
from __future__ import annotations

import json
import re
import urllib.error
import urllib.request

from . import config as CFG

PRESETS = [
    {"id": "deepseek", "name": "DeepSeek", "base": "https://api.deepseek.com",
     "model": "deepseek-chat"},
    {"id": "openai", "name": "OpenAI", "base": "https://api.openai.com/v1",
     "model": "gpt-4o-mini"},
    {"id": "custom", "name": "自定义", "base": "", "model": ""},
]

KINDS = [
    ("cn_article", "中文短文"),
    ("en_article", "英文短文"),
    ("cn_sentences", "中文句子"),
    ("en_sentences", "英文句子"),
]

LENGTHS = [
    ("short", "短"),
    ("medium", "中"),
    ("long", "长"),
]

_KIND_HINTS = {
    "cn_article": ("用中文写一段适合打字练习的短文。只输出正文，不要标题、不要解释。"
                   "分 3~5 个自然段，每段 2~4 句，句号结尾。"),
    "en_article": ("Write a passage for typing practice. Output only the passage, no title, "
                   "no explanation. Use 3-5 short paragraphs of simple English."),
    "cn_sentences": ("用中文写 12~16 条互相独立的短句，每句 8~20 个字，"
                     "一行一句，句号结尾；只输出句子，不要标题或解释。"),
    "en_sentences": ("Write 12-16 independent English sentences for typing practice, "
                     "one per line, 6-14 words each. Output only the sentences."),
}

_LENGTH_HINTS = {
    "short": "总长度约 120~180 字。" ,
    "medium": "总长度约 220~320 字。",
    "long": "总长度约 400~550 字。",
}

_EN_LENGTH_HINTS = {
    "short": "About 60-90 words in total.",
    "medium": "About 120-160 words in total.",
    "long": "About 200-260 words in total.",
}


class AIError(Exception):
    """AI 请求失败（未配置/网络/接口返回异常）。"""


def preset_for(provider: str) -> dict:
    return next((p for p in PRESETS if p["id"] == provider), PRESETS[0])


def clean_output(raw: str, kind: str) -> str:
    """去掉代码围栏、标题行和多余空行。"""
    text = (raw or "").replace("\r\n", "\n").replace("\r", "\n").strip()
    text = re.sub(r"^```[a-zA-Z]*\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    lines = []
    for line in text.split("\n"):
        stripped = line.strip()
        if re.match(r"^(标题|题目|Title|###)\s*[:：]", stripped, re.I):
            continue
        if stripped.startswith("#"):
            stripped = stripped.lstrip("#").strip()
        lines.append(stripped)
    text = "\n".join(lines)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


class AIService:
    """按设置调用模型；线程安全（每次 generate 独立请求）。"""

    def __init__(self, settings):
        self.settings = settings

    # -- 配置 -------------------------------------------------------
    @property
    def base_url(self) -> str:
        return str(self.settings.get("ai_base_url") or "").strip().rstrip("/")

    @property
    def model(self) -> str:
        return str(self.settings.get("ai_model") or "").strip()

    @property
    def api_key(self) -> str:
        return str(self.settings.get("ai_api_key") or "").strip()

    def configured(self) -> bool:
        return bool(self.base_url and self.model and self.api_key)

    def status_text(self) -> str:
        if not self.api_key:
            return "还没有填写 API Key，请到「设置 → AI 出题」填写"
        if not self.base_url or not self.model:
            return "接口地址或模型名为空，请到「设置 → AI 出题」补全"
        return f"{self.model} · {self.base_url}"

    # -- 请求 -------------------------------------------------------
    def build_messages(self, kind: str, topic: str, length: str) -> list[dict]:
        hint = _KIND_HINTS.get(kind, _KIND_HINTS["cn_article"])
        length_hint = (_EN_LENGTH_HINTS if kind.startswith("en") else _LENGTH_HINTS)
        prompt = f"{hint} {length_hint.get(length, '')}".strip()
        topic = (topic or "").strip()
        if topic:
            prompt += f"\n主题：{topic}。请围绕这个主题写，不要出现「主题」二字。"
        return [
            {"role": "system",
             "content": "你是一名中文/英文打字练习内容作者，只输出干净的练习正文。"},
            {"role": "user", "content": prompt},
        ]

    def generate(self, kind: str = "cn_article", topic: str = "", length: str = "medium",
                 timeout: float = 45.0) -> str:
        if not self.api_key:
            raise AIError("还没有填写 API Key（设置 → AI 出题）")
        if not self.base_url or not self.model:
            raise AIError("接口地址或模型名为空（设置 → AI 出题）")
        url = self.base_url + "/chat/completions"
        payload = {
            "model": self.model,
            "messages": self.build_messages(kind, topic, length),
            "temperature": 0.9,
            "max_tokens": 1400,
            "stream": False,
        }
        request = urllib.request.Request(
            url,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                body = response.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as exc:
            detail = ""
            try:
                detail = exc.read().decode("utf-8", "replace")[:300]
            except Exception:
                pass
            message = _extract_error(detail) or f"HTTP {exc.code}"
            raise AIError(f"接口返回错误：{message}") from exc
        except urllib.error.URLError as exc:
            raise AIError(f"连不上接口：{exc.reason}") from exc
        except TimeoutError as exc:
            raise AIError("接口超时，请稍后再试") from exc
        try:
            data = json.loads(body)
            content = data["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise AIError("接口返回格式不认识，确认地址是 OpenAI 兼容接口") from exc
        text = clean_output(content, kind)
        if not text:
            raise AIError("模型没有返回内容，换个主题再试")
        return text


def _extract_error(body: str) -> str:
    try:
        data = json.loads(body)
        error = data.get("error")
        if isinstance(error, dict):
            return str(error.get("message") or "")
        if isinstance(error, str):
            return error
    except ValueError:
        pass
    return body.strip()
