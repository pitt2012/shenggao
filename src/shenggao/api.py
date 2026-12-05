from __future__ import annotations

import asyncio
import logging
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel, ConfigDict, Field

from shenggao.dialogs import PickerUnavailable, pick_folder, reveal_path
from shenggao.engine import (
    EngineManager,
    EngineUnavailable,
    faster_available,
    humanize_error,
    mlx_available,
    model_is_cached,
)
from shenggao.llm import compose
from shenggao.notes import SavedSegment, inspect_vault, note_directory, publish_note
from shenggao.recordings import RecordingStore, encode_voice, mix_kept
from shenggao.session import LiveSession
from shenggao.settings import SettingsStore, default_home, normalize_update, public_dict

logger = logging.getLogger("shenggao.api")

FALLBACK_HTML = """<!doctype html>
<html lang="zh-CN">
<meta charset="utf-8">
<title>声稿</title>
<body style="font-family: sans-serif; padding: 2.5rem; line-height: 1.6;">
<p>界面还没有构建。在项目目录运行 <code>./start.sh</code>，然后打开 http://127.0.0.1:8741 。</p>
</body>
</html>"""


class SettingsBody(BaseModel):
    model_config = ConfigDict(extra="ignore")

    vault_path: str | None = None
    vault_subdir: str | None = None
    include_transcript: bool | None = None
    include_segments: bool | None = None
    stt_backend: str | None = None
    stt_model: str | None = None
    stt_language: str | None = None
    llm_base_url: str | None = None
    llm_model: str | None = None
    llm_api_key: str | None = None
    clear_llm_api_key: bool = False


class VaultBody(BaseModel):
    path: str = ""
    subdir: str = ""


class ComposeBody(BaseModel):
    draft: str = ""
    mode: str = "auto"


class SegmentBody(BaseModel):
    start: float = 0
    end: float = 0
    text: str = ""
    kept: bool = True


class NoteBody(BaseModel):
    title: str = ""
    article: str = ""
    draft: str = ""
    session_id: str = ""
    segments: list[SegmentBody] = Field(default_factory=list)


class RevealBody(BaseModel):
    path: str


def create_app(*, home: Path | None = None, engine_factory=None) -> FastAPI:
    home_path = Path(home) if home is not None else default_home()
    store = SettingsStore(home_path)
    engines = EngineManager(factory=engine_factory)
    recordings = RecordingStore()
    executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="stt")

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        yield
        executor.shutdown(wait=False, cancel_futures=True)

    app = FastAPI(title="声稿", lifespan=lifespan)
    app.state.store = store
    app.state.engines = engines
    app.state.recordings = recordings
    app.state.executor = executor
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://127.0.0.1:8742", "http://localhost:8742"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/api/health")
    def health():
        settings = store.load()
        backend, model, error = engines.describe(settings)
        return {
            "ok": True,
            "mlx_available": mlx_available(),
            "faster_available": faster_available(),
            "backend": backend,
            "model": model,
            "engine_error": error,
        }

    @app.get("/api/settings")
    def get_settings():
        settings = store.load()
        backend, model, error = engines.describe(settings)
        return public_dict(
            settings,
            resolved_backend=backend,
            resolved_model=model,
            mlx_available=mlx_available(),
            faster_available=faster_available(),
            engine_error=error,
        )

    @app.put("/api/settings")
    def put_settings(body: SettingsBody):
        current = store.load()
        try:
            updated = normalize_update(body.model_dump(exclude_unset=True), current)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        store.save(updated)
        backend, model, error = engines.describe(updated)
        return public_dict(
            updated,
            resolved_backend=backend,
            resolved_model=model,
            mlx_available=mlx_available(),
            faster_available=faster_available(),
            engine_error=error,
        )

    @app.post("/api/vault/check")
    def check_vault(body: VaultBody):
        settings = store.load()
        path = body.path.strip() or settings.vault_path
        subdir = body.subdir.strip() or settings.vault_subdir
        try:
            return inspect_vault(path, subdir)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc

    @app.post("/api/vault/pick")
    async def pick_vault():
        try:
            chosen = await asyncio.get_running_loop().run_in_executor(None, pick_folder)
        except PickerUnavailable as exc:
            raise HTTPException(501, str(exc)) from exc
        return {"path": chosen or "", "cancelled": chosen is None}

    @app.post("/api/models/warmup")
    async def warmup():
        settings = store.load()
        try:
            engine = engines.get(settings)
        except EngineUnavailable as exc:
            raise HTTPException(400, str(exc)) from exc
        try:
            await asyncio.get_running_loop().run_in_executor(executor, engine.ensure_ready)
        except Exception as exc:
            logger.exception("warmup failed")
            raise HTTPException(500, humanize_error(exc)) from exc
        return {
            "ok": True,
            "backend": engine.backend,
            "model": engine.model_id,
            "cached": model_is_cached(engine.backend, engine.model_id),
        }

    @app.post("/api/compose")
    def compose_note(body: ComposeBody):
        settings = store.load()
        try:
            return compose(body.draft, settings, body.mode or "auto")
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc

    @app.post("/api/notes")
    def save_note(body: NoteBody):
        article = body.article.strip()
        if not article:
            raise HTTPException(400, "成文是空的，还不能保存。")
        settings = store.load()
        try:
            directory = note_directory(settings.vault_path, settings.vault_subdir)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        except OSError as exc:
            raise HTTPException(400, f"无法创建笔记文件夹：{exc.strerror or exc}") from exc
        segments = [
            SavedSegment(start=item.start, end=item.end, text=item.text, kept=item.kept)
            for item in body.segments
        ]
        title = body.title.strip() or "未命名笔记"
        audio_bytes: bytes | None = None
        audio_ext = ".wav"
        recorded = recordings.get(body.session_id) if body.session_id else None
        if recorded is not None:
            mixed = mix_kept(recorded, segments)
            if mixed.size:
                try:
                    audio_bytes, audio_ext = encode_voice(mixed)
                except Exception:
                    logger.exception("could not encode the recording")
                    audio_bytes = None
        try:
            path, audio_path = publish_note(
                directory,
                title,
                article=article,
                draft=body.draft,
                segments=segments,
                include_transcript=settings.include_transcript,
                include_segments=settings.include_segments,
                audio=audio_bytes,
                audio_ext=audio_ext,
            )
        except OSError as exc:
            raise HTTPException(400, f"无法写入笔记：{exc.strerror or exc}") from exc
        logger.info("saved note %s", path)
        return {
            "path": str(path),
            "filename": path.name,
            "audio_path": "" if audio_path is None else str(audio_path),
            "audio_filename": "" if audio_path is None else audio_path.name,
        }

    @app.post("/api/notes/reveal")
    async def reveal_note(body: RevealBody):
        settings = store.load()
        try:
            directory = note_directory(settings.vault_path, settings.vault_subdir)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        target = Path(body.path).expanduser().resolve()
        if not target.is_file():
            raise HTTPException(404, "找不到这个笔记文件。")
        if directory != target.parent and directory not in target.parents:
            raise HTTPException(400, "只能打开当前库里的笔记。")
        try:
            await asyncio.get_running_loop().run_in_executor(None, reveal_path, str(target))
        except PickerUnavailable as exc:
            raise HTTPException(501, str(exc)) from exc
        return {"ok": True}

    @app.websocket("/ws/transcribe")
    async def transcribe(websocket: WebSocket):
        await websocket.accept()
        try:
            settings = store.load()
            engine = engines.get(settings)
        except EngineUnavailable as exc:
            await websocket.send_json({"type": "error", "message": str(exc)})
            await websocket.close()
            return
        session = LiveSession(websocket, engine, executor, recordings)
        try:
            await session.run()
        except WebSocketDisconnect:
            return

    _mount_frontend(app)
    return app


def _mount_frontend(app: FastAPI) -> None:
    dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
    index = dist / "index.html"
    if not index.is_file():

        @app.get("/")
        def missing_frontend():
            return HTMLResponse(FALLBACK_HTML)

        return

    @app.get("/")
    def frontend_index():
        return FileResponse(index, headers={"Cache-Control": "no-cache"})

    @app.get("/{full_path:path}")
    def frontend_asset(full_path: str):
        if full_path.startswith("api") or full_path.startswith("ws"):
            raise HTTPException(404)
        root = dist.resolve()
        candidate = (dist / full_path).resolve()
        try:
            candidate.relative_to(root)
        except ValueError as exc:
            raise HTTPException(404) from exc
        if candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(index, headers={"Cache-Control": "no-cache"})
