from shenggao.polish import polish_locally


def test_local_polish_removes_fillers_and_makes_a_title():
    title, article = polish_locally("嗯，今天想说一下项目进度。\n就是，录音已经能用。")
    assert title == "项目进度"
    assert "嗯" not in article
    assert "就是" not in article
    assert "录音已经能用。" in article
    assert "项目进度" in article


def test_local_polish_keeps_a_real_connector():
    _title, article = polish_locally("然后我们出发。保存到 Obsidian 还没测。")
    assert "然后我们出发。" in article
    assert "保存到 Obsidian 还没测。" in article


def test_paragraph_break_before_a_new_point():
    _title, article = polish_locally(
        "录音和转写已经能用。界面也过了一遍。另外保存到库里还要再试一次。"
    )
    assert "\n\n" in article
    assert article.split("\n\n")[-1].startswith("另外")
