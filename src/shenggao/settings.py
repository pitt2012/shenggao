from __future__ import annotations

import json
import logging
import os
from pathlib import Path

from pydantic import BaseModel, ConfigDict

logger = logging.getLogger("shenggao.settings")


class Settings(BaseModel):
    model_config = ConfigDict(extra="ignore")

    vault_path: str = ""
    vault_subdir: str = "语音笔记"
    include_transcript: bool = True
    include_segments: bool = False
    stt_backend: str = "auto"
    stt_model: str = ""
    stt_language: str = "zh"
    llm_base_url: str = "https://api.openai.com/v1"
    llm_model: str = "gpt-4o-mini"
    llm_api_key: str = ""


def default_home() -> Path:
    raw = os.environ.get("SHENGGAO_HOME", str(Path.home() / ".shenggao"))
    return Path(raw).expanduser()


def key_hint(key: str) -> str:
    if not key:
        return ""
    tail = key[-4:] if len(key) >= 4 else key
    return f"已保存 ····{tail}"


def public_dict(
    settings: Settings,
    *,
    resolved_backend: str,
    resolved_model: str,
    mlx_available: bool,
    faster_available: bool,
    engine_error: str,
) -> dict:
    return {
        "vault_path": settings.vault_path,
        "vault_subdir": settings.vault_subdir,
        "include_transcript": settings.include_transcript,
        "include_segments": settings.include_segments,
        "stt_backend": settings.stt_backend,
        "stt_model": settings.stt_model,
        "stt_language": settings.stt_language,
        "llm_base_url": settings.llm_base_url,
        "llm_model": settings.llm_model,
        "llm_api_key_set": bool(settings.llm_api_key.strip()),
        "llm_api_key_hint": key_hint(settings.llm_api_key.strip()),
        "resolved_backend": resolved_backend,
        "resolved_model": resolved_model,
        "mlx_available": mlx_available,
        "faster_available": faster_available,
        "engine_error": engine_error,
    }


class SettingsStore:
    def __init__(self, home: Path):
        self.home = home
        self.path = home / "settings.json"

    def load(self) -> Settings:
        if not self.path.is_file():
            return Settings()
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            return Settings.model_validate(raw)
        except Exception:
            logger.exception("设置文件无法读取，已忽略：%s", self.path)
            backup = self.path.with_suffix(".json.bak")
            try:
                self.path.replace(backup)
            except OSError:
                pass
            return Settings()

    def save(self, settings: Settings) -> None:
        self.home.mkdir(parents=True, exist_ok=True)
        try:
            os.chmod(self.home, 0o700)
        except OSError:
            pass
        payload = settings.model_dump()
        temporary = self.path.with_suffix(".json.tmp")
        temporary.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        os.chmod(temporary, 0o600)
        temporary.replace(self.path)
        try:
            os.chmod(self.path, 0o600)
        except OSError:
            pass


ALLOWED_BACKENDS = {"auto", "mlx", "faster-whisper"}
ALLOWED_LANGUAGES = {"zh", "en", "auto"}


def normalize_update(body: dict, current: Settings) -> Settings:
    """Apply a partial update. Blank API key keeps the saved key."""
    data = current.model_dump()
    mapping = {
        "vault_path": "vault_path",
        "vault_subdir": "vault_subdir",
        "include_transcript": "include_transcript",
        "include_segments": "include_segments",
        "stt_backend": "stt_backend",
        "stt_model": "stt_model",
        "stt_language": "stt_language",
        "llm_base_url": "llm_base_url",
        "llm_model": "llm_model",
    }
    for source, target in mapping.items():
        if source in body and body[source] is not None:
            data[target] = body[source]

    if body.get("clear_llm_api_key"):
        data["llm_api_key"] = ""
    elif "llm_api_key" in body and body["llm_api_key"] is not None:
        incoming = str(body["llm_api_key"]).strip()
        if incoming and not incoming.startswith("•") and not incoming.startswith("已保存"):
            data["llm_api_key"] = incoming

    if data["stt_backend"] not in ALLOWED_BACKENDS:
        raise ValueError("语音引擎只能是 auto、mlx 或 faster-whisper。")
    if data["stt_language"] not in ALLOWED_LANGUAGES:
        raise ValueError("语言只能是 zh、en 或 auto。")
    data["llm_base_url"] = _validate_base_url(str(data["llm_base_url"]))
    data["vault_path"] = str(data["vault_path"]).strip()
    data["vault_subdir"] = str(data["vault_subdir"]).strip() or "语音笔记"
    data["stt_model"] = str(data["stt_model"]).strip()
    data["llm_model"] = str(data["llm_model"]).strip() or "gpt-4o-mini"
    return Settings.model_validate(data)


def _validate_base_url(url: str) -> str:
    from urllib.parse import urlparse

    cleaned = url.strip().rstrip("/")
    if not cleaned:
        return "https://api.openai.com/v1"
    parsed = urlparse(cleaned)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("接口地址需要以 http:// 或 https:// 开头。")
    return cleaned
