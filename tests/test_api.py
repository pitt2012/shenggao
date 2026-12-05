import json
import wave
from pathlib import Path

import httpx
import numpy as np
from fastapi.testclient import TestClient

from shenggao.api import create_app
from shenggao.dialogs import pick_folder


def _app(tmp_path: Path, factory=None):
    return create_app(home=tmp_path / "home", engine_factory=factory)


def test_settings_persist_without_leaking_the_api_key(tmp_path: Path):
    secret = "sk-test-secret-value"
    vault = tmp_path / "vault"
    vault.mkdir()
    with TestClient(_app(tmp_path)) as client:
        saved = client.put(
            "/api/settings",
            json={"vault_path": str(vault), "llm_api_key": secret, "llm_model": "demo"},
        )
        assert saved.status_code == 200
        assert secret not in saved.text
        assert saved.json()["llm_api_key_set"] is True
        assert saved.json()["llm_api_key_hint"].endswith(secret[-4:])

        again = client.get("/api/settings")
        assert secret not in again.text
        client.put("/api/settings", json={"llm_api_key": "", "vault_subdir": "录音"})
        client.put("/api/settings", json={"clear_llm_api_key": True})
        cleared = client.get("/api/settings")
        assert cleared.json()["llm_api_key_set"] is False
        assert cleared.json()["vault_subdir"] == "录音"

    stored = json.loads((tmp_path / "home" / "settings.json").read_text(encoding="utf-8"))
    assert stored["llm_api_key"] == ""
    assert (tmp_path / "home" / "settings.json").stat().st_mode & 0o777 == 0o600


def test_blank_key_does_not_erase_a_saved_key(tmp_path: Path):
    with TestClient(_app(tmp_path)) as client:
        client.put("/api/settings", json={"llm_api_key": "sk-keep-this-key"})
        client.put("/api/settings", json={"llm_api_key": ""})
    stored = json.loads((tmp_path / "home" / "settings.json").read_text(encoding="utf-8"))
    assert stored["llm_api_key"] == "sk-keep-this-key"


def test_compose_locally_and_save_without_a_cloud_key(tmp_path: Path):
    vault = tmp_path / "vault"
    vault.mkdir()
    (vault / ".obsidian").mkdir()
    with TestClient(_app(tmp_path)) as client:
        client.put(
            "/api/settings",
            json={"vault_path": str(vault), "vault_subdir": "语音笔记", "include_transcript": True},
        )
        composed = client.post(
            "/api/compose",
            json={"draft": "嗯，今天想说一下项目进度。\n就是，录音已经能用。", "mode": "auto"},
        )
        assert composed.status_code == 200
        body = composed.json()
        assert body["mode"] == "local"
        assert "没有配置" in body["notice"]
        assert body["title"] == "项目进度"
        assert "录音已经能用。" in body["article"]

        saved = client.post(
            "/api/notes",
            json={
                "title": body["title"],
                "article": body["article"],
                "draft": "嗯，今天想说一下项目进度。",
                "segments": [{"start": 0.2, "end": 3.4, "text": "项目进度。", "kept": True}],
            },
        )
        assert saved.status_code == 200
        path = Path(saved.json()["path"])
        assert path.is_file()
        assert path.parent == vault / "语音笔记"
        text = path.read_text(encoding="utf-8")
        assert "# 项目进度" in text
        assert "录音已经能用。" in text
        assert "## 口述稿" in text
        second = client.post(
            "/api/notes",
            json={"title": body["title"], "article": body["article"], "draft": "另一条"},
        )
        other = Path(second.json()["path"])
        assert other != path
        assert path.read_text(encoding="utf-8") == text


def test_save_keeps_only_the_audio_the_user_kept(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("SHENGGAO_AUDIO_FORMAT", "wav")
    vault = tmp_path / "vault"
    vault.mkdir()
    (vault / ".obsidian").mkdir()
    app = _app(tmp_path)
    sample_rate = 16000
    recording = np.zeros(sample_rate * 2, dtype=np.float32)
    recording[: sample_rate] = 0.25
    recording[sample_rate:] = -0.8
    app.state.recordings.put("session-kept", recording)
    with TestClient(app) as client:
        client.put(
            "/api/settings",
            json={"vault_path": str(vault), "vault_subdir": "语音笔记", "include_transcript": True},
        )
        saved = client.post(
            "/api/notes",
            json={
                "title": "留下的录音",
                "article": "这是成稿。",
                "draft": "留下的一句。",
                "session_id": "session-kept",
                "segments": [
                    {"start": 0.0, "end": 0.5, "text": "留下的一句。", "kept": True},
                    {"start": 1.2, "end": 1.8, "text": "这句删掉。", "kept": False},
                ],
            },
        )
        assert saved.status_code == 200
        note = Path(saved.json()["path"])
        audio = note.parent / saved.json()["audio_filename"]
        text = note.read_text(encoding="utf-8")
        assert audio.is_file()
        assert audio.suffix == ".wav"
        assert f"![[{audio.name}]]" in text
        assert text.index(f"![[{audio.name}]]") < text.index("这是成稿。")
        assert text.index("这是成稿。") < text.index("## 口述稿")
        with wave.open(str(audio)) as handle:
            assert handle.getnchannels() == 1
            assert handle.getframerate() == sample_rate
            duration = handle.getnframes() / handle.getframerate()
        assert 0.45 < duration < 0.7


def test_vault_escape_and_missing_path_are_rejected(tmp_path: Path):
    vault = tmp_path / "vault"
    vault.mkdir()
    with TestClient(_app(tmp_path)) as client:
        client.put("/api/settings", json={"vault_path": str(vault)})
        escaped = client.post("/api/vault/check", json={"path": str(vault), "subdir": "../outside"})
        assert escaped.status_code == 400
        client.put("/api/settings", json={"vault_path": ""})
        missing = client.post("/api/notes", json={"title": "x", "article": "有内容"})
        assert missing.status_code == 400
        assert "库路径" in missing.json()["detail"]


def test_llm_success_and_connection_failure_fallback(tmp_path: Path, monkeypatch):
    calls = {"count": 0}

    class DummyResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {"choices": [{"message": {"content": "导出功能\n\n录音功能已经做完，还没有测保存。"}}]}

    class DummyClient:
        def __init__(self, timeout=0):
            self.timeout = timeout

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, url, headers, json):
            calls["count"] += 1
            assert headers["Authorization"] == "Bearer sk-test-secret-value"
            assert url.endswith("/chat/completions")
            if calls["count"] == 1:
                return DummyResponse()
            raise httpx.ConnectError("offline")

    monkeypatch.setattr("shenggao.llm.httpx.Client", DummyClient)
    with TestClient(_app(tmp_path)) as client:
        client.put(
            "/api/settings",
            json={
                "llm_api_key": "sk-test-secret-value",
                "llm_base_url": "http://127.0.0.1:11434/v1",
                "llm_model": "qwen2.5:7b",
            },
        )
        first = client.post("/api/compose", json={"draft": "录音功能做完了，保存还没测。", "mode": "auto"})
        assert first.status_code == 200
        assert first.json()["mode"] == "llm"
        assert first.json()["title"] == "导出功能"
        assert "保存" in first.json()["article"]

        second = client.post("/api/compose", json={"draft": "录音功能做完了，保存还没测。", "mode": "auto"})
        assert second.json()["mode"] == "local"
        assert "连不上" in second.json()["notice"]
        assert second.json()["article"]

        local = client.post("/api/compose", json={"draft": "录音功能做完了。", "mode": "local"})
        assert local.json()["mode"] == "local"
        assert calls["count"] == 2


def test_folder_picker_cancel(monkeypatch):
    monkeypatch.setattr("shenggao.dialogs.platform.system", lambda: "Darwin")

    class Result:
        returncode = 1
        stdout = ""
        stderr = "User canceled. (-128)"

    monkeypatch.setattr("shenggao.dialogs.subprocess.run", lambda *args, **kwargs: Result())
    assert pick_folder() is None


def test_health_reports_engine_availability(tmp_path: Path):
    with TestClient(_app(tmp_path)) as client:
        health = client.get("/api/health")
        assert health.status_code == 200
        assert "faster_available" in health.json()
        assert client.get("/").status_code == 200
