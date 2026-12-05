from __future__ import annotations

import asyncio
import json
import logging
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

import numpy as np

from shenggao.engine import Transcript, humanize_error, model_is_cached
from shenggao.resample import Resampler, pcm16_to_float
from shenggao.suggest import interpret
from shenggao.vad import EnergyVAD

logger = logging.getLogger("shenggao.session")


@dataclass
class Job:
    kind: str
    audio: np.ndarray | None = None
    start: float = 0.0
    end: float = 0.0


class LiveSession:
    def __init__(self, websocket, engine, executor: ThreadPoolExecutor, recordings=None):
        self.ws = websocket
        self.engine = engine
        self.executor = executor
        self.recordings = recordings
        self.session_id = uuid.uuid4().hex
        self.queue: asyncio.Queue[Job] = asyncio.Queue()
        self.send_lock = asyncio.Lock()
        self.resampler: Resampler | None = None
        self.vad: EnergyVAD | None = None
        self._chunks: list[np.ndarray] = []
        self._published = False
        self.started = False
        self.stopped = False
        self.stop_queued = False
        self.broken = False
        self.seq = 0
        self.worker_task: asyncio.Task | None = None

    async def run(self) -> None:
        self.worker_task = asyncio.create_task(self._worker())
        try:
            while True:
                message = await self.ws.receive()
                if message["type"] == "websocket.disconnect":
                    break
                text = message.get("text")
                data = message.get("bytes")
                if text:
                    await self._on_text(text)
                elif data:
                    self._on_bytes(data)
        except Exception as exc:
            if exc.__class__.__name__ != "WebSocketDisconnect":
                logger.debug("websocket ended: %s", exc)
        finally:
            self.stopped = True
            self._publish()
            if self.worker_task and not self.worker_task.done():
                await self.queue.put(Job("shutdown"))
                await self.worker_task

    def _publish(self) -> None:
        if self._published or self.recordings is None or not self._chunks:
            self._published = True
            return
        audio = np.concatenate(self._chunks)
        self._chunks = []
        self._published = True
        self.recordings.put(self.session_id, audio)

    async def emit(self, payload: dict) -> None:
        try:
            async with self.send_lock:
                await self.ws.send_json(payload)
        except Exception:
            logger.debug("failed to send websocket event", exc_info=True)

    async def _on_text(self, text: str) -> None:
        try:
            message = json.loads(text)
        except json.JSONDecodeError:
            await self.emit({"type": "error", "message": "无法识别的控制消息。"})
            return
        kind = message.get("type")
        if kind == "start":
            raw_rate = message.get("sample_rate", message.get("sampleRate", 0))
            try:
                sample_rate = int(raw_rate)
            except (TypeError, ValueError):
                sample_rate = 0
            await self._start(sample_rate)
        elif kind == "stop":
            await self._stop()

    async def _start(self, sample_rate: int) -> None:
        if self.started:
            return
        if sample_rate < 8000 or sample_rate > 192000:
            await self.emit({"type": "error", "message": "音频采样率不正常，请重试录音。"})
            return
        self.started = True
        self.resampler = Resampler(sample_rate, 16000)
        self.vad = EnergyVAD()
        await self.emit({"type": "session", "id": self.session_id})
        await self.queue.put(Job("warmup"))

    async def _stop(self) -> None:
        if self.stop_queued:
            return
        self.stop_queued = True
        self.stopped = True
        self._publish()
        if self.vad is not None:
            for event in self.vad.flush():
                if event.audio.size == 0:
                    continue
                await self.queue.put(Job(event.kind, event.audio, event.start, event.end))
        await self.queue.put(Job("stop"))

    def _on_bytes(self, data: bytes) -> None:
        if not self.started or self.stopped or self.resampler is None or self.vad is None:
            return
        audio = self.resampler.push(pcm16_to_float(data))
        if audio.size:
            self._chunks.append(np.clip(audio, -1.0, 1.0).astype(np.float32, copy=False))
        for event in self.vad.feed(audio):
            if event.kind != "partial" and event.audio.size == 0:
                continue
            self.queue.put_nowait(Job(event.kind, event.audio, event.start, event.end))

    def _coalesce(self, job: Job) -> Job:
        if job.kind != "partial":
            return job
        latest = job
        while True:
            try:
                nxt = self.queue.get_nowait()
            except asyncio.QueueEmpty:
                return latest
            if nxt.kind == "partial":
                latest = nxt
                continue
            return nxt

    async def _worker(self) -> None:
        while True:
            job = self._coalesce(await self.queue.get())
            if job.kind == "shutdown":
                return
            if job.kind == "stop":
                self._publish()
                await self.emit({"type": "stopped"})
                continue
            try:
                if job.kind == "warmup":
                    await self._warmup()
                elif job.kind in {"partial", "final"}:
                    await self._transcribe(job)
            except Exception as exc:
                logger.exception("transcription job failed")
                self.broken = True
                await self.emit({"type": "error", "message": humanize_error(exc)})

    async def _warmup(self) -> None:
        cached = model_is_cached(self.engine.backend, self.engine.model_id)
        if cached:
            message = "正在加载语音模型…"
        else:
            message = "首次使用，正在下载语音模型。可以先说着，文字会在模型就绪后出现。终端窗口里能看到下载进度。"
        await self.emit(
            {
                "type": "status",
                "phase": "loading_model",
                "message": message,
                "backend": self.engine.backend,
                "model": self.engine.model_id,
            }
        )
        if self.broken:
            return
        loop = asyncio.get_running_loop()
        try:
            await loop.run_in_executor(self.executor, self.engine.ensure_ready)
        except Exception as exc:
            logger.exception("model warmup failed")
            self.broken = True
            await self.emit({"type": "error", "message": humanize_error(exc)})
            return
        await self.emit(
            {
                "type": "status",
                "phase": "listening",
                "message": "正在听…",
                "backend": self.engine.backend,
                "model": self.engine.model_id,
            }
        )

    async def _transcribe(self, job: Job) -> None:
        if self.broken or job.audio is None or job.audio.size == 0:
            if job.kind == "final":
                await self.emit({"type": "partial", "text": ""})
            return
        loop = asyncio.get_running_loop()
        await self.emit({"type": "status", "phase": "transcribing", "message": "正在转写…"})
        try:
            result: Transcript = await loop.run_in_executor(
                self.executor,
                lambda: self.engine.transcribe(job.audio, fast=job.kind == "partial"),
            )
        except Exception as exc:
            logger.exception("transcribe failed")
            self.broken = True
            await self.emit({"type": "error", "message": humanize_error(exc)})
            return
        if job.kind == "partial":
            await self.emit({"type": "partial", "text": result.text.strip()})
            await self.emit({"type": "status", "phase": "listening", "message": "正在听…"})
            return
        interpreted = interpret(
            result.text,
            result.avg_logprob,
            result.no_speech_prob,
            max(0.0, job.end - job.start),
        )
        if interpreted.skip:
            await self.emit({"type": "partial", "text": ""})
            await self.emit({"type": "status", "phase": "listening", "message": "正在听…"})
            return
        self.seq += 1
        await self.emit(
            {
                "type": "segment",
                "segment": {
                    "id": f"s{self.seq}",
                    "start": round(job.start, 2),
                    "end": round(job.end, 2),
                    "text": interpreted.text,
                    "suggest_drop": interpreted.suggest_drop,
                    "reason": interpreted.reason,
                },
            }
        )
        await self.emit({"type": "partial", "text": ""})
        await self.emit({"type": "status", "phase": "listening", "message": "正在听…"})
