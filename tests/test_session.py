import asyncio
import json
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from shenggao.session import LiveSession


class FakeSocket:
    def __init__(self):
        self.sent: list[dict] = []
        self.incoming: asyncio.Queue = asyncio.Queue()

    async def send_json(self, payload: dict) -> None:
        self.sent.append(payload)

    async def receive(self):
        return await self.incoming.get()

    async def close(self) -> None:
        return None


class FakeEngine:
    backend = "faster-whisper"
    model_id = "fake-model"

    def __init__(self):
        self.ready = False
        self.calls: list[tuple[int, bool]] = []

    def ensure_ready(self) -> None:
        self.ready = True

    def transcribe(self, audio: np.ndarray, *, fast: bool = False):
        from shenggao.engine import Transcript

        self.calls.append((int(audio.size), fast))
        return Transcript("今天把导出功能做完。", -0.2, 0.05, "zh")


def _tone(seconds: float) -> np.ndarray:
    count = int(seconds * 16000)
    time = np.arange(count, dtype=np.float32) / 16000
    return (0.2 * np.sin(2 * np.pi * 220 * time)).astype(np.float32)


def _pcm(audio: np.ndarray) -> bytes:
    return (np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes()


async def _wait_for(socket: FakeSocket, kind: str):
    for _ in range(400):
        if any(item["type"] == kind for item in socket.sent):
            return
        await asyncio.sleep(0.01)
    raise AssertionError(socket.sent)


def test_live_session_turns_microphone_audio_into_a_segment():
    asyncio.run(_scenario())


async def _scenario():
    socket = FakeSocket()
    engine = FakeEngine()
    executor = ThreadPoolExecutor(max_workers=1)
    session = LiveSession(socket, engine, executor)
    task = asyncio.create_task(session.run())
    try:
        await socket.incoming.put(
            {
                "type": "websocket.receive",
                "text": json.dumps({"type": "start", "sample_rate": 16000}),
                "bytes": None,
            }
        )
        await _wait_for(socket, "status")
        audio = np.concatenate([_tone(0.8), np.zeros(16_000, dtype=np.float32)])
        payload = _pcm(audio)
        for index in range(0, len(payload), 6400):
            await socket.incoming.put(
                {"type": "websocket.receive", "text": None, "bytes": payload[index : index + 6400]}
            )
        await socket.incoming.put(
            {"type": "websocket.receive", "text": json.dumps({"type": "stop"}), "bytes": None}
        )
        await _wait_for(socket, "stopped")
        await socket.incoming.put({"type": "websocket.disconnect"})
        await asyncio.wait_for(task, timeout=3)
    finally:
        executor.shutdown(wait=False, cancel_futures=True)

    assert engine.ready is True
    segments = [item for item in socket.sent if item["type"] == "segment"]
    assert len(segments) == 1
    assert segments[0]["segment"]["text"] == "今天把导出功能做完。"
    assert segments[0]["segment"]["suggest_drop"] is False
    assert engine.calls
