from __future__ import annotations

import logging
import re

import httpx

from shenggao.polish import polish_locally, title_from_sentence
from shenggao.settings import Settings

logger = logging.getLogger("shenggao.llm")

SYSTEM_PROMPT = """你是一位严谨的中文编辑。用户会给你一段口述整理稿。请把它写成一篇完整、连贯、可以直接放进笔记的文章。

规则：
1. 只依据口述内容，不补充用户没说过的事实、数字、人名或结论。
2. 去掉口头禅、重复和来回改口，保留最终意图。如果用户自我纠正，采用纠正后的说法。
3. 用书面中文，保留必要的英文专有名词。
4. 分成自然段；内容确实有层次时再使用少量小标题。
5. 第一行只写标题，不超过 24 个字，不要加书名号或引号。
6. 标题后空一行，再写正文。不要写前言，不要解释你做了什么。"""


class LLMError(RuntimeError):
    pass


def compose(draft: str, settings: Settings, mode: str) -> dict:
    cleaned = (draft or "").strip()
    if not cleaned:
        raise ValueError("没有可整理的内容。请先保留一些分段。")
    if len(cleaned) > 30000:
        raise ValueError("这篇口述太长了。请先删掉一些分段，再生成成文。")
    if mode not in {"auto", "local"}:
        raise ValueError("未知的生成方式。")

    local_title, local_article = polish_locally(cleaned)
    if not local_article:
        raise ValueError("整理后没有可用的内容。请在上一步保留一些分段。")

    use_llm = mode == "auto" and bool(settings.llm_api_key.strip())
    if not use_llm:
        if mode == "local":
            notice = "这是本机规则整理的结果，没有把内容送到云端，也没有新增事实。"
        else:
            notice = (
                "还没有配置语言模型，下面是在这台电脑上做的书面整理，不会新增事实。"
                "若要写成更完整的文章，请在设置里填写兼容 OpenAI 的接口，例如本机的 Ollama。"
            )
        return {"title": local_title, "article": local_article, "mode": "local", "notice": notice}

    try:
        raw = _complete(cleaned, settings)
        title, article = _parse_model_text(raw, local_title)
        if not article.strip():
            raise LLMError("模型没有返回正文。")
        return {
            "title": title,
            "article": article.strip(),
            "mode": "llm",
            "notice": "已用设置中的语言模型生成。请通读一遍，确认没有被改掉原意。",
        }
    except LLMError as exc:
        logger.warning("llm compose failed: %s", exc)
        return {
            "title": local_title,
            "article": local_article,
            "mode": "local",
            "notice": f"{exc} 已改用本机整理，你仍然可以编辑后保存。",
        }


def _endpoint(base_url: str) -> str:
    base = base_url.strip().rstrip("/")
    if base.endswith("/chat/completions"):
        return base
    if base.endswith("/v1"):
        return base + "/chat/completions"
    return base + "/v1/chat/completions"


def _complete(draft: str, settings: Settings) -> str:
    url = _endpoint(settings.llm_base_url)
    headers = {
        "Authorization": f"Bearer {settings.llm_api_key.strip()}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": settings.llm_model.strip() or "gpt-4o-mini",
        "temperature": 0.3,
        "max_tokens": 4096,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": draft},
        ],
    }
    try:
        with httpx.Client(timeout=120.0) as client:
            response = client.post(url, headers=headers, json=payload)
            response.raise_for_status()
            data = response.json()
        return str(data["choices"][0]["message"]["content"])
    except LLMError:
        raise
    except httpx.HTTPStatusError as exc:
        raise LLMError(_status_message(exc.response.status_code)) from exc
    except httpx.TimeoutException as exc:
        raise LLMError("语言模型超时了。") from exc
    except httpx.ConnectError as exc:
        raise LLMError("连不上语言模型接口。如果用的是本机 Ollama，请先确认它已启动。") from exc
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise LLMError("语言模型的返回格式无法识别。") from exc


def _status_message(code: int) -> str:
    if code in {401, 403}:
        return "语言模型拒绝了密钥。请检查设置里的 API Key。"
    if code == 404:
        return "接口地址或模型名不对。若用 Ollama，地址一般是 http://127.0.0.1:11434/v1 。"
    return f"语言模型返回了错误（{code}）。"


def _parse_model_text(content: str, fallback_title: str) -> tuple[str, str]:
    text = content.strip()
    text = re.sub(r"^```(?:markdown|md)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text).strip()
    lines = text.splitlines()
    if not lines:
        return fallback_title, ""
    first = re.sub(r"^#+\s*", "", lines[0].strip())
    first = first.strip("《》\"'「」 ")
    rest = "\n".join(lines[1:]).strip()
    if first and len(first) <= 30 and rest:
        return first, rest
    if len(first) > 30:
        return fallback_title or title_from_sentence(first), text
    return fallback_title, rest or text
