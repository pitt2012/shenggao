from __future__ import annotations

import numpy as np

from shenggao.vad import EnergyVAD


def tone(seconds: float, amplitude: float = 0.2, frequency: float = 220.0) -> np.ndarray:
    count = int(seconds * 16000)
    time = np.arange(count, dtype=np.float32) / 16000
    return (amplitude * np.sin(2 * np.pi * frequency * time)).astype(np.float32)


def test_silence_never_opens_a_segment():
    vad = EnergyVAD()
    assert vad.feed(np.zeros(16_000, dtype=np.float32)) == []
    assert vad.flush() == []


def test_speech_followed_by_silence_is_one_segment():
    vad = EnergyVAD()
    audio = np.concatenate([tone(0.7), np.zeros(16_000, dtype=np.float32)])
    events = [event for event in vad.feed(audio) if event.kind == "final" and event.audio.size]
    events.extend(event for event in vad.flush() if event.kind == "final" and event.audio.size)
    assert len(events) == 1
    assert events[0].end - events[0].start > 0.4


def test_long_speech_emits_a_partial_before_the_pause():
    vad = EnergyVAD()
    events = vad.feed(tone(3.0))
    assert any(event.kind == "partial" and event.audio.size > 16_000 for event in events)
    finals = [event for event in vad.flush() if event.kind == "final" and event.audio.size]
    assert len(finals) == 1
    assert finals[0].audio.size > 2 * 16_000
