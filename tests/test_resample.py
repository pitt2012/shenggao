from __future__ import annotations

import numpy as np

from shenggao.resample import Resampler, pcm16_to_float


def test_identity_resample_keeps_samples():
    audio = np.linspace(-0.5, 0.5, 1200, dtype=np.float32)
    assert np.array_equal(Resampler(16000, 16000).push(audio), audio)


def test_downsample_48k_to_16k_matches_across_chunks():
    source = np.ones(48_000, dtype=np.float32)
    once = Resampler(48000, 16000).push(source)
    assert abs(once.size - 16_000) <= 2
    assert abs(float(once.mean()) - 1.0) < 1e-3

    chunked = Resampler(48000, 16000)
    parts = [chunked.push(source[index : index + 1000]) for index in range(0, source.size, 1000)]
    merged = np.concatenate(parts) if parts else np.zeros(0)
    assert abs(merged.size - once.size) <= 2
    shared = min(merged.size, once.size)
    assert np.allclose(merged[:shared], once[:shared], atol=1e-4)


def test_pcm16_little_endian_and_odd_byte():
    assert pcm16_to_float(b"\x00").size == 0
    audio = pcm16_to_float(np.array([16384, -16384], dtype="<i2").tobytes())
    assert audio[0] == np.float32(0.5)
    assert audio[1] == np.float32(-0.5)
