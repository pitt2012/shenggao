from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from shenggao.notes import (
    SavedSegment,
    chinese_stamp,
    format_clock,
    inspect_vault,
    note_directory,
    publish_note,
    render_note,
    safe_title,
    write_note,
)


def test_filename_is_safe_and_unique(tmp_path: Path):
    moment = datetime(2026, 12, 1, 19, 41, tzinfo=ZoneInfo("Asia/Shanghai"))
    body = "# 他说你好\n"
    first = write_note(tmp_path, '他说"你好"/今天', body, moment)
    second = write_note(tmp_path, '他说"你好"/今天', body + "again\n", moment)
    assert first.name == "2026-12-01 1941 他说 你好 今天.md"
    assert second.name == "2026-12-01 1941 他说 你好 今天 2.md"
    assert first.read_text(encoding="utf-8") == body
    assert "again" in second.read_text(encoding="utf-8")
    assert "/" not in safe_title('a/b:c')


def test_note_contains_article_transcript_and_escaped_title():
    moment = datetime(2026, 12, 1, 19, 41, tzinfo=ZoneInfo("Asia/Shanghai"))
    text = render_note(
        title='他说"你好"',
        article="正文在这里。",
        draft="嗯，原始口述。",
        segments=[SavedSegment(1.2, 4.8, "原始口述。", True), SavedSegment(5, 6, "丢掉", False)],
        include_transcript=True,
        include_segments=True,
        moment=moment,
    )
    assert 'title: "他说\\"你好\\""' in text
    assert "# 他说\"你好\"" in text
    assert chinese_stamp(moment) in text
    assert "正文在这里。" in text
    assert "## 口述稿" in text
    assert "嗯，原始口述。" in text
    assert f"{format_clock(1.2)}–{format_clock(4.8)} 原始口述。" in text
    assert "丢掉" not in text


def test_finished_note_embeds_audio_before_the_transcript():
    text = render_note(
        title="项目进度",
        article="正文在这里。",
        draft="口述还在。",
        segments=[SavedSegment(0.0, 1.0, "口述还在。", True)],
        include_transcript=True,
        include_segments=False,
        audio_name="2026-12-01 1941 项目进度.m4a",
    )
    embed = "![[2026-12-01 1941 项目进度.m4a]]"
    assert embed in text
    assert text.index(embed) < text.index("正文在这里。")
    assert text.index("正文在这里。") < text.index("## 口述稿")


def test_publish_writes_audio_beside_the_note_without_overwriting(tmp_path: Path):
    moment = datetime(2026, 12, 1, 19, 41, tzinfo=ZoneInfo("Asia/Shanghai"))
    kwargs = dict(
        article="正文。",
        draft="口述。",
        segments=[SavedSegment(0.0, 1.0, "口述。", True)],
        include_transcript=True,
        include_segments=False,
        audio=b"RIFFaudio",
        audio_ext=".wav",
        moment=moment,
    )
    first_md, first_audio = publish_note(tmp_path, "项目进度", **kwargs)
    second_md, second_audio = publish_note(tmp_path, "项目进度", **kwargs)
    assert first_md.name == "2026-12-01 1941 项目进度.md"
    assert first_audio is not None and first_audio.name == "2026-12-01 1941 项目进度.wav"
    assert second_md.name == "2026-12-01 1941 项目进度 2.md"
    assert second_audio is not None and second_audio.name == "2026-12-01 1941 项目进度 2.wav"
    assert first_audio.read_bytes() == b"RIFFaudio"
    assert second_audio.read_bytes() == b"RIFFaudio"
    assert "![[2026-12-01 1941 项目进度.wav]]" in first_md.read_text(encoding="utf-8")
    assert "![[2026-12-01 1941 项目进度 2.wav]]" in second_md.read_text(encoding="utf-8")


def test_transcript_can_be_omitted():
    text = render_note(
        title="只有成文",
        article="成文。",
        draft="口述。",
        segments=[],
        include_transcript=False,
        include_segments=False,
    )
    assert "## 口述稿" not in text
    assert "成文。" in text


def test_subdir_cannot_escape_the_vault(tmp_path: Path):
    vault = tmp_path / "vault"
    vault.mkdir()
    (vault / ".obsidian").mkdir()
    with pytest.raises(ValueError):
        note_directory(str(vault), "../outside")
    with pytest.raises(ValueError):
        inspect_vault(str(tmp_path / "missing"), "语音笔记")

    inspected = inspect_vault(str(vault), "语音笔记")
    assert inspected["ok"] is True
    assert inspected["warning"] == ""
    destination = note_directory(str(vault), "语音笔记")
    assert destination == (vault / "语音笔记").resolve()
    assert destination.is_dir()


def test_missing_obsidian_folder_warns_but_allows_save(tmp_path: Path):
    folder = tmp_path / "notes"
    folder.mkdir()
    inspected = inspect_vault(str(folder), "")
    assert inspected["ok"] is True
    assert ".obsidian" in inspected["warning"]
