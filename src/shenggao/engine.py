from __future__ import annotations

import logging
import os
import platform
import re
import threading
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np

logger = logging.getLogger("shenggao.engine")

MLX_DEFAULT_MODEL = "mlx-community/whisper-large-v3-turbo-q4"
CPU_DEFAULT_MODEL = "small"
INITIAL_PROMPT = "普通话口述，可夹杂英文术语。"


class EngineUnavailable(RuntimeError):
    pass


@dataclass
class Transcript:
    text: str
    avg_logprob: float | None
    no_speech_prob: float | None
    language: str | None


def default_model(backend: str) -> str:
    if backend == "mlx":
        return MLX_DEFAULT_MODEL
    return CPU_DEFAULT_MODEL


@lru_cache(maxsize=1)
def mlx_available() -> bool:
    try:
        import mlx_whisper  # noqa: F401
    except Exception:
        return False
    return True


@lru_cache(maxsize=1)
def faster_available() -> bool:
    try:
        import faster_whisper  # noqa: F401
    except Exception:
        return False
    return True


def apple_silicon() -> bool:
    machine = platform.machine().lower()
    return platform.system() == "Darwin" and machine in {"arm64", "aarch64"}


def resolve_backend(
    preference: str,
    *,
    mlx_ok: bool | None = None,
    faster_ok: bool | None = None,
) -> str:
    mlx_ok = mlx_available() if mlx_ok is None else mlx_ok
    faster_ok = faster_available() if faster_ok is None else faster_ok
    choice = preference or "auto"
    if choice == "mlx":
        if not mlx_ok:
            raise EngineUnavailable(
                "当前选择了 Apple MLX，但这台电脑没有可用的 mlx-whisper。"
                "请在 Apple Silicon 的 Mac 上运行 ./start.sh，或把引擎改成 faster-whisper。"
            )
        return "mlx"
    if choice == "faster-whisper":
        if not faster_ok:
            raise EngineUnavailable("没有安装 faster-whisper。请运行 ./start.sh 安装依赖。")
        return "faster-whisper"
    if apple_silicon() and mlx_ok:
        return "mlx"
    if faster_ok:
        return "faster-whisper"
    if mlx_ok:
        return "mlx"
    raise EngineUnavailable(
        "没有可用的本地转写引擎。请运行 ./start.sh 。"
        "Apple Silicon 会安装 mlx-whisper，其他 Mac 会安装 faster-whisper。"
    )


def model_is_cached(backend: str, model_id: str) -> bool:
    repo = model_id
    if backend == "faster-whisper" and "/" not in model_id:
        repo = f"Systran/faster-whisper-{model_id}"
    root = Path(os.environ.get("HF_HOME", Path.home() / ".cache" / "huggingface"))
    folder = root / "hub" / ("models--" + repo.replace("/", "--"))
    return folder.exists()


def prepare_audio(audio: np.ndarray) -> np.ndarray | None:
    samples = np.asarray(audio, dtype=np.float32).reshape(-1)
    if samples.size < 16000 * 0.2:
        return None
    peak = float(np.max(np.abs(samples))) if samples.size else 0.0
    if peak < 0.008:
        return None
    if peak < 0.2:
        samples = samples * min(0.5 / max(peak, 1e-6), 8.0)
    return np.clip(samples, -1.0, 1.0).astype(np.float32)


def humanize_error(exc: BaseException) -> str:
    if isinstance(exc, EngineUnavailable):
        return str(exc)
    text = str(exc)
    lowered = text.lower()
    if isinstance(exc, MemoryError) or "out of memory" in lowered or "oom" in lowered:
        return (
            "内存不够，模型没有加载起来。可在设置里把模型改小，"
            "例如 mlx-community/whisper-small-mlx，或 faster-whisper 的 small，然后重试。"
        )
    network_markers = (
        "timed out",
        "connection",
        "network",
        "huggingface",
        "name or service not known",
        "temporary failure",
        "certificate",
    )
    if any(marker in lowered for marker in network_markers):
        return (
            "语音模型下载失败。请检查网络后重试。若访问 Hugging Face 不稳定，"
            "可在终端执行 export HF_ENDPOINT=https://hf-mirror.com ，然后重新运行 ./start.sh。"
        )
    if "no module named" in lowered and "mlx" in lowered:
        return "没有安装 mlx-whisper。请在 Apple Silicon 的 Mac 上运行 ./start.sh。"
    if "no module named" in lowered and "faster_whisper" in lowered:
        return "没有安装 faster-whisper。请运行 ./start.sh。"
    short = text.strip().splitlines()[-1] if text.strip() else exc.__class__.__name__
    return "转写失败：" + short[:240]


def _language_kwargs(language: str) -> dict:
    if not language or language == "auto":
        return {}
    return {"language": language}


def _summarize_segments(segments: list[dict], fallback: str, language: str | None) -> Transcript:
    parts = [str(segment.get("text") or "") for segment in segments]
    text = "".join(parts).strip() or (fallback or "").strip()
    text = re.sub(r"\s+", " ", text).strip()
    logprobs = [float(segment["avg_logprob"]) for segment in segments if "avg_logprob" in segment]
    pauses = [float(segment["no_speech_prob"]) for segment in segments if "no_speech_prob" in segment]
    avg = sum(logprobs) / len(logprobs) if logprobs else None
    no_speech = max(pauses) if pauses else None
    return Transcript(text=text, avg_logprob=avg, no_speech_prob=no_speech, language=language)


class MlxEngine:
    def __init__(self, model_id: str, language: str):
        self.backend = "mlx"
        self.model_id = model_id
        self.language = language
        self._ready = False

    def ensure_ready(self) -> None:
        if self._ready:
            return
        import mlx_whisper

        mlx_whisper.transcribe(
            np.zeros(16_000, dtype=np.float32),
            path_or_hf_repo=self.model_id,
            verbose=None,
            temperature=0.0,
            condition_on_previous_text=False,
            **_language_kwargs(self.language),
        )
        self._ready = True

    def transcribe(self, audio: np.ndarray, *, fast: bool = False) -> Transcript:
        del fast  # MLX decode is already a single temperature pass.
        prepared = prepare_audio(audio)
        if prepared is None:
            return Transcript("", None, 1.0, self.language)
        import mlx_whisper

        result = mlx_whisper.transcribe(
            prepared,
            path_or_hf_repo=self.model_id,
            verbose=None,
            temperature=0.0,
            condition_on_previous_text=False,
            initial_prompt=INITIAL_PROMPT,
            **_language_kwargs(self.language),
        )
        self._ready = True
        segments = list(result.get("segments") or [])
        return _summarize_segments(segments, str(result.get("text") or ""), result.get("language"))


class FasterWhisperEngine:
    def __init__(self, model_id: str, language: str):
        self.backend = "faster-whisper"
        self.model_id = model_id
        self.language = language
        self._model = None

    def ensure_ready(self) -> None:
        self._load()

    def _load(self):
        if self._model is None:
            from faster_whisper import WhisperModel

            logger.info("loading faster-whisper model %s", self.model_id)
            try:
                self._model = WhisperModel(self.model_id, device="cpu", compute_type="int8")
            except ValueError as exc:
                logger.warning("int8 不可用（%s），改用 float32", exc)
                self._model = WhisperModel(self.model_id, device="cpu", compute_type="float32")
        return self._model

    def transcribe(self, audio: np.ndarray, *, fast: bool = False) -> Transcript:
        prepared = prepare_audio(audio)
        if prepared is None:
            return Transcript("", None, 1.0, self.language)
        model = self._load()
        kwargs = {
            "beam_size": 1 if fast else 5,
            "vad_filter": False,
            "condition_on_previous_text": False,
            "temperature": 0.0,
            "initial_prompt": INITIAL_PROMPT,
        }
        kwargs.update(_language_kwargs(self.language))
        segments, info = model.transcribe(prepared, **kwargs)
        collected = []
        for segment in segments:
            collected.append(
                {
                    "text": segment.text,
                    "avg_logprob": segment.avg_logprob,
                    "no_speech_prob": segment.no_speech_prob,
                }
            )
        language = getattr(info, "language", None)
        return _summarize_segments(collected, "", language)


def build_engine(backend: str, model_id: str, language: str):
    if backend == "mlx":
        return MlxEngine(model_id, language)
    return FasterWhisperEngine(model_id, language)


class EngineManager:
    def __init__(self, factory=None):
        self._factory = factory or build_engine
        self._lock = threading.Lock()
        self._engine = None
        self._signature: tuple | None = None

    def get(self, settings) -> object:
        backend = resolve_backend(settings.stt_backend)
        model = settings.stt_model.strip() or default_model(backend)
        signature = (backend, model, settings.stt_language)
        with self._lock:
            if self._engine is None or self._signature != signature:
                self._engine = self._factory(backend, model, settings.stt_language)
                self._signature = signature
            return self._engine

    def describe(self, settings) -> tuple[str, str, str]:
        try:
            backend = resolve_backend(settings.stt_backend)
        except EngineUnavailable as exc:
            return "", "", str(exc)
        model = settings.stt_model.strip() or default_model(backend)
        return backend, model, ""
