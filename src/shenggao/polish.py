from __future__ import annotations

import re

_LEADING_SOUND = re.compile(r"^(?:嗯+|啊+|呃+|额+|哦+|噢+)[，,、\s]*")
_LEADING_WORD = re.compile(r"^(?:那个|就是说|就是|然后|这个)[，,、]\s*")
_MID_FILLER = re.compile(r"[，,、]\s*(?:嗯+|啊+|呃+|额+|哦+|那个|就是说|就是|然后|这个)\s*(?=[，,、]|$)")
_REPEAT_SOUND = re.compile(r"([嗯啊呃哦额])\1+")
_SPACES = re.compile(r"[ \t]{2,}")

_PREFIXES = (
    "今天我想跟你说一下",
    "今天我想说一下",
    "今天想说一下",
    "我想跟你说一下",
    "我想说一下",
    "我想讲一下",
    "我来讲一下",
    "我来说一下",
    "说一下",
    "讲一下",
    "聊一下",
    "关于",
)

_BREAKS = ("另外", "最后", "其次", "还有", "第一", "第二", "第三", "第四", "总结")


def _clean_sentence(text: str) -> str:
    sentence = text.strip()
    sentence = _REPEAT_SOUND.sub(r"\1", sentence)
    changed = True
    while changed and sentence:
        changed = False
        updated = _LEADING_SOUND.sub("", sentence)
        updated = _LEADING_WORD.sub("", updated)
        if updated != sentence:
            sentence = updated.strip()
            changed = True
    sentence = _MID_FILLER.sub("，", sentence)
    sentence = re.sub(r"[，,]{2,}", "，", sentence)
    sentence = re.sub(r"^[，,、\s]+", "", sentence)
    sentence = re.sub(r"[，,、\s]+$", "", sentence)
    sentence = _SPACES.sub(" ", sentence)
    return sentence.strip()


def _ensure_end(sentence: str) -> str:
    if not sentence:
        return ""
    if sentence[-1] in "。！？!?…":
        return sentence
    return sentence + "。"


def sentences_from_draft(draft: str) -> list[str]:
    pieces: list[str] = []
    for raw in re.split(r"[\n\r]+|(?<=[。！？!?])", draft):
        cleaned = _clean_sentence(raw)
        if not cleaned:
            continue
        finished = _ensure_end(cleaned)
        if pieces and pieces[-1] == finished:
            continue
        pieces.append(finished)
    return pieces


def title_from_sentence(sentence: str) -> str:
    title = sentence.strip().strip("。！？!?… ")
    for prefix in _PREFIXES:
        if title.startswith(prefix):
            title = title[len(prefix) :].lstrip("，, ：: ")
            break
    title = re.split(r"[，,]", title, maxsplit=1)[0].strip()
    if len(title) > 22:
        title = title[:22].rstrip("，,、 ")
    if len(title) < 2:
        return "语音笔记"
    return title


def _group(sentences: list[str]) -> list[str]:
    paragraphs: list[list[str]] = []
    bucket: list[str] = []
    for sentence in sentences:
        if bucket and (sentence.startswith(_BREAKS) or len(bucket) >= 3):
            paragraphs.append(bucket)
            bucket = []
        bucket.append(sentence)
    if bucket:
        paragraphs.append(bucket)
    return ["".join(part) for part in paragraphs]


def polish_locally(draft: str) -> tuple[str, str]:
    """Turn a spoken draft into a readable note without adding facts."""
    sentences = sentences_from_draft(draft)
    if not sentences:
        return "语音笔记", ""
    title = title_from_sentence(sentences[0])
    article = "\n\n".join(_group(sentences)).strip()
    return title, article
