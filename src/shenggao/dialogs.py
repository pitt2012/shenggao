from __future__ import annotations

import logging
import os
import platform
import shutil
import subprocess

logger = logging.getLogger("shenggao.dialogs")


class PickerUnavailable(RuntimeError):
    pass


def pick_folder() -> str | None:
    """Open a native folder picker. None means the person cancelled."""
    system = platform.system()
    if system == "Darwin":
        return _osascript()
    if os.environ.get("DISPLAY") and shutil.which("zenity"):
        return _zenity()
    if shutil.which("osascript"):
        return _osascript()
    raise PickerUnavailable("没有图形化的文件夹选择器。请把 Obsidian 库的路径粘贴到输入框。")


def reveal_path(path: str) -> None:
    if platform.system() == "Darwin":
        subprocess.run(["open", "-R", path], check=False)
        return
    if platform.system() == "Windows":
        subprocess.run(["explorer", "/select,", path], check=False)
        return
    if shutil.which("xdg-open"):
        subprocess.run(["xdg-open", str(os.path.dirname(path))], check=False)
        return
    raise PickerUnavailable("这个系统上打不开文件夹。路径已经显示在页面上，可以手动复制。")


def _osascript() -> str | None:
    script = 'POSIX path of (choose folder with prompt "选择 Obsidian 库文件夹")'
    completed = subprocess.run(
        ["osascript", "-e", script],
        capture_output=True,
        text=True,
    )
    if completed.returncode != 0:
        error = (completed.stderr or "").strip()
        if completed.returncode == 1 or "User canceled" in error or "-128" in error:
            return None
        raise PickerUnavailable(error or "无法打开文件夹选择窗口。")
    chosen = completed.stdout.strip()
    return chosen or None


def _zenity() -> str | None:
    completed = subprocess.run(
        ["zenity", "--file-selection", "--directory", "--title=选择 Obsidian 库文件夹"],
        capture_output=True,
        text=True,
    )
    if completed.returncode != 0:
        return None
    chosen = completed.stdout.strip()
    return chosen or None
