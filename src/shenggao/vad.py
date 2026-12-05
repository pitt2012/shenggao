from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass
class VadEvent:
    kind: str  # "partial" or "final"
    audio: np.ndarray
    start: float
    end: float


class EnergyVAD:
    """Energy gate with a short hangover so pauses become separate segments.

    Frames stay in lists and are concatenated only when a segment is emitted,
    so the audio callback does not copy a growing buffer every 20 ms.
    A little audio before speech onset is kept, and a short tail is kept after
    the voice falls, so the first and last syllables are not clipped.
    """

    def __init__(self, sample_rate: int = 16000):
        self.sr = sample_rate
        self.frame = 320  # 20 ms
        self.pending = np.zeros(0, dtype=np.float32)
        self.preroll: list[np.ndarray] = []
        self.preroll_samples = 0
        self.preroll_max = int(0.2 * sample_rate)
        self.utterance: list[np.ndarray] = []
        self.utt_samples = 0
        self.in_speech = False
        self.speech_run_samples = 0
        self.silence_samples = 0
        self.noise = 0.005
        self.samples_seen = 0
        self.utt_start_sample = 0
        self.last_partial_samples = 0
        self.start_samples = int(0.06 * sample_rate)
        self.end_samples = int(0.70 * sample_rate)
        self.tail_samples = int(0.15 * sample_rate)
        self.min_utt = int(0.25 * sample_rate)
        self.partial_every = int(2.0 * sample_rate)
        self.max_utt = int(22 * sample_rate)

    def feed(self, audio: np.ndarray) -> list[VadEvent]:
        if audio.size == 0:
            return []
        self.pending = np.concatenate([self.pending, np.asarray(audio, dtype=np.float32)])
        events: list[VadEvent] = []
        while self.pending.size >= self.frame:
            frame = self.pending[: self.frame].copy()
            self.pending = self.pending[self.frame :]
            events.extend(self._consume(frame))
        return events

    def flush(self) -> list[VadEvent]:
        events: list[VadEvent] = []
        if self.pending.size:
            events.extend(self._consume(self.pending.copy()))
            self.pending = np.zeros(0, dtype=np.float32)
        if self.in_speech and self.utt_samples >= self.min_utt:
            events.append(self._emit_final())
        else:
            self._reset_utterance()
        return events

    def _consume(self, frame: np.ndarray) -> list[VadEvent]:
        self.samples_seen += int(frame.size)
        rms = float(np.sqrt(np.mean(frame * frame) + 1e-12))
        threshold = max(0.012, self.noise * 3.5)
        voiced = rms >= threshold
        if not self.in_speech:
            self._push_preroll(frame)
            if voiced:
                self.speech_run_samples += int(frame.size)
                if self.speech_run_samples >= self.start_samples:
                    self._begin_utterance()
            else:
                self.noise = 0.95 * self.noise + 0.05 * rms
                self.speech_run_samples = 0
            return []

        self.utterance.append(frame)
        self.utt_samples += int(frame.size)
        if voiced:
            self.silence_samples = 0
        else:
            self.silence_samples += int(frame.size)

        if self.silence_samples >= self.end_samples or self.utt_samples >= self.max_utt:
            return [self._emit_final()]
        if (
            self.utt_samples >= self.partial_every
            and self.utt_samples - self.last_partial_samples >= self.partial_every
        ):
            self.last_partial_samples = self.utt_samples
            audio = self._audio()
            return [
                VadEvent(
                    "partial",
                    audio,
                    self.utt_start_sample / self.sr,
                    (self.utt_start_sample + audio.size) / self.sr,
                )
            ]
        return []

    def _push_preroll(self, frame: np.ndarray) -> None:
        self.preroll.append(frame)
        self.preroll_samples += int(frame.size)
        while self.preroll_samples > self.preroll_max and self.preroll:
            dropped = self.preroll.pop(0)
            self.preroll_samples -= int(dropped.size)

    def _begin_utterance(self) -> None:
        self.in_speech = True
        self.silence_samples = 0
        self.utterance = list(self.preroll)
        self.utt_samples = self.preroll_samples
        self.utt_start_sample = self.samples_seen - self.utt_samples
        self.last_partial_samples = 0
        self.preroll = []
        self.preroll_samples = 0
        self.speech_run_samples = 0

    def _audio(self) -> np.ndarray:
        if not self.utterance:
            return np.zeros(0, dtype=np.float32)
        return np.concatenate(self.utterance)

    def _emit_final(self) -> VadEvent:
        audio = self._audio()
        trim = self.silence_samples - self.tail_samples
        if trim > 0 and audio.size > trim:
            audio = audio[:-trim]
        start = self.utt_start_sample / self.sr
        end = start + (audio.size / self.sr)
        self._reset_utterance()
        if audio.size < self.min_utt:
            return VadEvent("final", np.zeros(0, dtype=np.float32), start, end)
        return VadEvent("final", audio, start, end)

    def _reset_utterance(self) -> None:
        self.in_speech = False
        self.speech_run_samples = 0
        self.silence_samples = 0
        self.utterance = []
        self.utt_samples = 0
        self.last_partial_samples = 0
        self.preroll = []
        self.preroll_samples = 0
