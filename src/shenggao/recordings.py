"""Keep a recording in memory until the note is saved, then write it locally.

The bytes never leave this process except as a file in the user's vault.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import threading
import time
import wave
from io import BytesIO

import numpy as np

from shenggao.notes import SavedSegment

SAMPLE_RATE = 16000
_GAP_SECONDS = 0.12
_MAX_SESSIONS = 4
_MAX_AGE_SECONDS = 6 * 60 * 60


class RecordingStore:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._items: dict[str, tuple[float, np.ndarray]] = {}

    def put(self, session_id: str, audio: np.ndarray) -> None:
        if not session_id or audio.size == 0:
            return
        stored = np.asarray(audio, dtype=np.float32).reshape(-1).copy()
        with self._lock:
            self._prune()
            self._items[session_id] = (time.monotonic(), stored)

    def get(self, session_id: str) -> np.ndarray | None:
        if not session_id:
            return None
        with self._lock:
            self._prune()
            item = self._items.get(session_id)
            return None if item is None else item[1]

    def _prune(self) -> None:
        now = time.monotonic()
        expired = [key for key, (stamp, _) in self._items.items() if now - stamp > _MAX_AGE_SECONDS]
        for key in expired:
            self._items.pop(key, None)
        if len(self._items) <= _MAX_SESSIONS:
            return
        oldest = sorted(self._items.items(), key=lambda item: item[1][0])
        for key, _value in oldest[: len(self._items) - _MAX_SESSIONS]:
            self._items.pop(key, None)


def mix_kept(audio: np.ndarray, segments: list[SavedSegment], sample_rate: int = SAMPLE_RATE) -> np.ndarray:
    """Concatenate the time ranges the user kept. Discarded ranges are left out.

    When the note has segment timings but every one is discarded, the result is
    empty. When there are no timings at all, the whole recording is returned.
    """
    samples = np.asarray(audio, dtype=np.float32).reshape(-1)
    if samples.size == 0:
        return samples
    if not segments:
        return samples
    kept = [segment for segment in segments if segment.kept and segment.end > segment.start]
    if not kept:
        return np.zeros(0, dtype=np.float32)
    kept.sort(key=lambda segment: segment.start)
    gap = np.zeros(int(_GAP_SECONDS * sample_rate), dtype=np.float32)
    pieces: list[np.ndarray] = []
    for segment in kept:
        start = max(0, int(round(segment.start * sample_rate)))
        end = min(samples.size, int(round(segment.end * sample_rate)))
        if end <= start:
            continue
        if pieces and gap.size:
            pieces.append(gap)
        pieces.append(samples[start:end])
    if not pieces:
        return np.zeros(0, dtype=np.float32)
    return np.concatenate(pieces)


def encode_voice(audio: np.ndarray, sample_rate: int = SAMPLE_RATE) -> tuple[bytes, str]:
    """Return (file bytes, extension). Prefer m4a; fall back to wav."""
    wav = _wav_bytes(audio, sample_rate)
    if os.environ.get("SHENGGAO_AUDIO_FORMAT", "").lower() == "wav":
        return wav, ".wav"
    m4a = _transcode_m4a(wav)
    if m4a:
        return m4a, ".m4a"
    return wav, ".wav"


def _wav_bytes(audio: np.ndarray, sample_rate: int) -> bytes:
    clipped = np.clip(np.asarray(audio, dtype=np.float32), -1.0, 1.0)
    pcm = (clipped * 32767.0).astype("<i2")
    buffer = BytesIO()
    with wave.open(buffer, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(sample_rate)
        handle.writeframes(pcm.tobytes())
    return buffer.getvalue()


def _transcode_m4a(wav: bytes) -> bytes | None:
    if shutil.which("afconvert"):
        return _run_afconvert(wav)
    if shutil.which("ffmpeg"):
        return _run_ffmpeg(wav)
    return None


def _run_ffmpeg(wav: bytes) -> bytes | None:
    try:
        with tempfile.TemporaryDirectory(prefix="shenggao-audio-") as folder:
            source = os.path.join(folder, "in.wav")
            target = os.path.join(folder, "out.m4a")
            with open(source, "wb") as handle:
                handle.write(wav)
            completed = subprocess.run(
                [
                    "ffmpeg",
                    "-loglevel",
                    "error",
                    "-y",
                    "-i",
                    source,
                    "-c:a",
                    "aac",
                    "-b:a",
                    "96k",
                    "-movflags",
                    "+faststart",
                    target,
                ],
                capture_output=True,
                check=False,
                timeout=120,
            )
            if completed.returncode != 0 or not os.path.isfile(target):
                return None
            with open(target, "rb") as handle:
                data = handle.read()
    except (OSError, subprocess.TimeoutExpired):
        return None
    if len(data) < 64:
        return None
    return data


def _run_afconvert(wav: bytes) -> bytes | None:
    try:
        with tempfile.TemporaryDirectory(prefix="shenggao-audio-") as folder:
            source = os.path.join(folder, "in.wav")
            target = os.path.join(folder, "out.m4a")
            with open(source, "wb") as handle:
                handle.write(wav)
            completed = subprocess.run(
                ["afconvert", "-f", "m4af", "-d", "aac", "-b", "96000", source, target],
                capture_output=True,
                check=False,
                timeout=120,
            )
            if completed.returncode != 0 or not os.path.isfile(target):
                return None
            with open(target, "rb") as handle:
                data = handle.read()
    except (OSError, subprocess.TimeoutExpired):
        return None
    if len(data) < 64:
        return None
    return data
