from __future__ import annotations

import os
import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path


def _quote(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace('"', '\\"')
    escaped = escaped.replace("\n", " ").replace("\r", " ")
    return f'"{escaped}"'


def safe_title(title: str) -> str:
    cleaned = unicodedata.normalize("NFC", title or "")
    cleaned = re.sub(r'[\\/:*?"<>|\n\r\t]', " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" .")
    cleaned = cleaned[:40].strip(" .")
    return cleaned or "未命名"


def chinese_stamp(moment: datetime) -> str:
    local = moment.astimezone()
    return f"{local.year}年{local.month}月{local.day}日 {local.hour:02d}:{local.minute:02d}"


def format_clock(seconds: float) -> str:
    whole = max(0, int(round(seconds)))
    minutes, secs = divmod(whole, 60)
    hours, minutes = divmod(minutes, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


@dataclass
class SavedSegment:
    start: float
    end: float
    text: str
    kept: bool = True


def render_note(
    *,
    title: str,
    article: str,
    draft: str,
    segments: list[SavedSegment],
    include_transcript: bool,
    include_segments: bool,
    moment: datetime | None = None,
    audio_name: str = "",
) -> str:
    moment = moment or datetime.now().astimezone()
    heading = re.sub(r"\s+", " ", (title or "").strip()) or "未命名笔记"
    created = moment.isoformat(timespec="seconds")
    lines = [
        "---",
        f"title: {_quote(heading)}",
        f"created: {_quote(created)}",
        "tags:",
        "  - 语音笔记",
        "source: 声稿",
        "---",
        "",
        f"# {heading}",
        "",
        f"*{chinese_stamp(moment)}*",
        "",
    ]
    if audio_name.strip():
        lines.extend([f"![[{audio_name.strip()}]]", ""])
    lines.extend(
        [
        article.strip(),
        "",
        ]
    )
    if include_transcript and draft.strip():
        lines.extend(["---", "", "## 口述稿", "", draft.strip(), ""])
    if include_segments:
        kept = [segment for segment in segments if segment.kept and segment.text.strip()]
        if kept:
            lines.extend(["## 分段", ""])
            for segment in kept:
                span = f"{format_clock(segment.start)}–{format_clock(segment.end)}"
                lines.append(f"- {span} {segment.text.strip()}")
            lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def inspect_vault(path: str, subdir: str) -> dict:
    message, warning, dest = _describe_destination(path, subdir, create=False)
    return {"ok": True, "message": message, "warning": warning, "path": str(dest)}


def note_directory(path: str, subdir: str) -> Path:
    _message, _warning, dest = _describe_destination(path, subdir, create=True)
    dest.mkdir(parents=True, exist_ok=True)
    resolved = dest.resolve()
    vault = Path(path).expanduser().resolve()
    if vault != resolved and vault not in resolved.parents:
        raise ValueError("子文件夹必须位于库内部。")
    if not os.access(resolved, os.W_OK):
        raise ValueError("这个文件夹没有写入权限。")
    return resolved


def _describe_destination(path: str, subdir: str, *, create: bool) -> tuple[str, str, Path]:
    raw = (path or "").strip()
    if not raw:
        raise ValueError("还没有设置 Obsidian 库路径。")
    vault = Path(raw).expanduser()
    if not vault.exists():
        raise ValueError("这个路径不存在。请选中 Obsidian 库的根目录（里面有 .obsidian 文件夹）。")
    if not vault.is_dir():
        raise ValueError("库路径需要是一个文件夹。")
    if not os.access(vault, os.W_OK):
        raise ValueError("这个文件夹没有写入权限。")
    relative = _safe_relative(subdir)
    dest = vault if not relative else vault.joinpath(*relative)
    warning = ""
    if not (vault / ".obsidian").is_dir():
        warning = "这个文件夹里没有 .obsidian，可能不是库的根目录。文件仍会保存，但 Obsidian 可能不会显示它。"
    if relative and not dest.exists():
        message = f"可以写入。保存时会创建子文件夹「{'/'.join(relative)}」。"
    elif relative and not dest.is_dir():
        raise ValueError("子文件夹的位置被一个同名文件占住了。")
    else:
        message = "可以写入这个库。"
    if create and relative:
        dest.mkdir(parents=True, exist_ok=True)
    return message, warning, dest


def _safe_relative(subdir: str) -> list[str]:
    raw = (subdir or "").strip().replace("\\", "/").strip("/")
    if not raw:
        return []
    parts = [part for part in raw.split("/") if part not in {"", "."}]
    if any(part == ".." for part in parts):
        raise ValueError("子文件夹不能包含 .. 。")
    return parts


_AUDIO_EXTENSIONS = (".m4a", ".wav", ".mp3", ".aac")


def note_stem(title: str, moment: datetime | None = None) -> str:
    moment = moment or datetime.now().astimezone()
    return f"{moment.strftime('%Y-%m-%d %H%M')} {safe_title(title)}"


def stem_is_free(directory: Path, stem: str) -> bool:
    if (directory / f"{stem}.md").exists():
        return False
    return all(not (directory / f"{stem}{ext}").exists() for ext in _AUDIO_EXTENSIONS)


def write_note(directory: Path, title: str, body: str, moment: datetime | None = None) -> Path:
    moment = moment or datetime.now().astimezone()
    base = note_stem(title, moment)
    number = 1
    while number <= 500:
        stem = base if number == 1 else f"{base} {number}"
        number += 1
        candidate = directory / f"{stem}.md"
        try:
            with candidate.open("x", encoding="utf-8") as handle:
                handle.write(body)
            return candidate
        except FileExistsError:
            continue
    raise RuntimeError("同一分钟里的同名笔记太多，请改个标题再保存。")


def publish_note(
    directory: Path,
    title: str,
    *,
    article: str,
    draft: str,
    segments: list[SavedSegment],
    include_transcript: bool,
    include_segments: bool,
    audio: bytes | None,
    audio_ext: str,
    moment: datetime | None = None,
) -> tuple[Path, Path | None]:
    """Write a new Markdown note and, when audio is present, a sibling audio file.

    Neither file is overwritten. The embed name matches the audio file that was written.
    """
    moment = moment or datetime.now().astimezone()
    base = note_stem(title, moment)
    extension = audio_ext if audio_ext.startswith(".") else f".{audio_ext}"
    number = 1
    while number <= 500:
        stem = base if number == 1 else f"{base} {number}"
        number += 1
        if not stem_is_free(directory, stem):
            continue
        audio_path: Path | None = None
        audio_name = ""
        if audio:
            audio_path = directory / f"{stem}{extension}"
            try:
                fd = os.open(audio_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
            except FileExistsError:
                continue
            with os.fdopen(fd, "wb") as handle:
                handle.write(audio)
            audio_name = audio_path.name
        body = render_note(
            title=title,
            article=article,
            draft=draft,
            segments=segments,
            include_transcript=include_transcript,
            include_segments=include_segments,
            moment=moment,
            audio_name=audio_name,
        )
        markdown_path = directory / f"{stem}.md"
        try:
            with markdown_path.open("x", encoding="utf-8") as handle:
                handle.write(body)
        except FileExistsError:
            continue
        return markdown_path, audio_path
    raise RuntimeError("同一分钟里的同名笔记太多，请改个标题再保存。")
