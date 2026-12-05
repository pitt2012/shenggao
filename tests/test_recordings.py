import numpy as np

from shenggao.notes import SavedSegment
from shenggao.recordings import mix_kept


def test_mix_drops_discarded_ranges_and_keeps_order():
    sample_rate = 16000
    audio = np.zeros(sample_rate, dtype=np.float32)
    audio[:4000] = 0.2
    audio[8000:12000] = -0.9
    mixed = mix_kept(
        audio,
        [
            SavedSegment(0.5, 0.75, "丢掉", False),
            SavedSegment(0.0, 0.25, "先留", True),
        ],
        sample_rate,
    )
    assert mixed.size == 4000
    assert np.allclose(mixed, 0.2)


def test_mix_is_empty_when_every_segment_is_discarded():
    audio = np.ones(16000, dtype=np.float32)
    mixed = mix_kept(audio, [SavedSegment(0.0, 1.0, "不要", False)])
    assert mixed.size == 0
