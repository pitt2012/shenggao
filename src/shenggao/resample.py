from __future__ import annotations

import numpy as np


def pcm16_to_float(data: bytes) -> np.ndarray:
    if len(data) % 2:
        data = data[:-1]
    if not data:
        return np.zeros(0, dtype=np.float32)
    samples = np.frombuffer(data, dtype="<i2").astype(np.float32)
    return samples / 32768.0


class Resampler:
    """Linear resampler that keeps its fractional position across chunks."""

    def __init__(self, src_rate: int, dst_rate: int = 16000):
        if src_rate <= 0 or dst_rate <= 0:
            raise ValueError("sample rate must be positive")
        self.src_rate = int(src_rate)
        self.dst_rate = int(dst_rate)
        self._buffer = np.zeros(0, dtype=np.float32)
        self._origin = 0.0
        self._cursor = 0.0

    def push(self, chunk: np.ndarray) -> np.ndarray:
        chunk = np.asarray(chunk, dtype=np.float32).reshape(-1)
        if chunk.size == 0:
            return np.zeros(0, dtype=np.float32)
        if self.src_rate == self.dst_rate:
            return chunk

        self._buffer = np.concatenate([self._buffer, chunk]) if self._buffer.size else chunk
        step = self.src_rate / self.dst_rate
        produced: list[float] = []
        last_index = self._origin + self._buffer.size - 1
        while self._cursor + 1 <= last_index + 1e-8:
            relative = self._cursor - self._origin
            index = int(np.floor(relative))
            if index + 1 >= self._buffer.size:
                break
            fraction = float(relative - index)
            left = float(self._buffer[index])
            right = float(self._buffer[index + 1])
            produced.append(left * (1.0 - fraction) + right * fraction)
            self._cursor += step

        drop = int(np.floor(self._cursor - self._origin)) - 1
        if drop > 0:
            self._buffer = self._buffer[drop:]
            self._origin += drop
        if not produced:
            return np.zeros(0, dtype=np.float32)
        return np.asarray(produced, dtype=np.float32)
