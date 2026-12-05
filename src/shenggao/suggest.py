from __future__ import annotations

import re
from dataclasses import dataclass

_PUNCT = re.compile(r"[\s，。、！？!?.,;；：:\"'“”‘’（）()\[\]…·\-—~～]+")

# Longer phrases first so "就是说" is peeled before "就是".
FILLERS = (
    "就是说",
    "对对对",
    "好好好",
    "嗯嗯",
    "啊啊",
    "呃呃",
    "那个",
    "这个",
    "就是",
    "然后",
    "嗯",
    "啊",
    "呃",
    "额",
    "哦",
    "噢",
    "唉",
)

_HALLUCINATIONS = {
    "谢谢观看",
    "感谢观看",
    "感谢您的观看",
    "谢谢您的观看",
    "请不吝点赞订阅",
    "请不吝点赞",
    "明镜与点点栏目",
    "thanksforwatching",
    "thankyouforwatching",
    "subtitlesby",
    "由amaraorg社区提供",
    "以下是普通话口述可能夹杂英文单词",
    "普通话口述可夹杂英文术语",
    "此下是普通话口述可能夹杂英文单词",
}


def compact(text: str) -> str:
    return _PUNCT.sub("", text).strip().lower()


def _peel_fillers(text: str) -> str:
    remaining = text
    guard = 0
    while remaining and guard < 30:
        guard += 1
        matched = False
        for filler in FILLERS:
            if remaining.startswith(filler):
                remaining = remaining[len(filler) :]
                matched = True
                break
        if not matched:
            break
    return remaining


def _is_hallucination(text: str) -> bool:
    folded = compact(text)
    if not folded:
        return False
    if folded in _HALLUCINATIONS:
        return True
    if "amara.org" in text.lower() or "amaraorg" in folded:
        return True
    if "点赞" in folded and "订阅" in folded and len(folded) <= 24:
        return True
    return False


@dataclass
class Interpreted:
    text: str
    suggest_drop: bool
    reason: str
    skip: bool


def _looks_like_loop(text: str) -> bool:
    folded = compact(text)
    if len(folded) < 16:
        return False
    if re.search(r"(.{1,12})\1{4,}", folded):
        return True
    top = max(folded.count(character) for character in set(folded))
    return top / len(folded) >= 0.55


def interpret(
    text: str,
    avg_logprob: float | None,
    no_speech_prob: float | None,
    duration: float,
) -> Interpreted:
    cleaned = re.sub(r"[ \t]{2,}", " ", (text or "")).strip()
    cleaned = re.sub(
        r"^.{0,4}(?:是)?普通话口述[，,]?\s*(?:可能夹杂英文单词|可夹杂英文术语)[。.]?\s*",
        "",
        cleaned,
    ).strip()
    folded = compact(cleaned)
    if not cleaned or not folded:
        return Interpreted("", False, "", True)
    if _is_hallucination(cleaned) or _looks_like_loop(cleaned):
        return Interpreted(cleaned, True, "疑似空白误识别", False)
    if not _peel_fillers(folded):
        return Interpreted(cleaned, True, "口头禅", False)
    if duration > 0 and duration < 0.45 and len(folded) <= 2:
        return Interpreted(cleaned, True, "过短", False)
    if len(folded) <= 1:
        return Interpreted(cleaned, True, "内容很少", False)
    if no_speech_prob is not None and no_speech_prob >= 0.75 and len(folded) <= 12:
        return Interpreted(cleaned, True, "听不清", False)
    if avg_logprob is not None and avg_logprob < -1.15 and len(folded) <= 6:
        return Interpreted(cleaned, True, "听不清", False)
    return Interpreted(cleaned, False, "", False)
