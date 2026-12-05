import pytest

from shenggao.engine import EngineUnavailable, default_model, resolve_backend


def test_auto_backend_follows_the_machine(monkeypatch):
    monkeypatch.setattr("shenggao.engine.apple_silicon", lambda: True)
    assert resolve_backend("auto", mlx_ok=True, faster_ok=True) == "mlx"
    monkeypatch.setattr("shenggao.engine.apple_silicon", lambda: False)
    assert resolve_backend("auto", mlx_ok=True, faster_ok=True) == "faster-whisper"
    assert resolve_backend("auto", mlx_ok=False, faster_ok=True) == "faster-whisper"


def test_explicit_backend_fails_clearly_when_missing():
    with pytest.raises(EngineUnavailable, match="mlx-whisper"):
        resolve_backend("mlx", mlx_ok=False, faster_ok=True)
    with pytest.raises(EngineUnavailable, match="faster-whisper"):
        resolve_backend("faster-whisper", mlx_ok=False, faster_ok=False)


def test_default_models():
    assert default_model("mlx") == "mlx-community/whisper-large-v3-turbo-q4"
    assert default_model("faster-whisper") == "small"
