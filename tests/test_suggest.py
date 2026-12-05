from shenggao.suggest import interpret


def test_fillers_and_hallucinations_are_suggestions_not_deletions():
    filler = interpret("嗯。", None, None, 0.8)
    assert filler.skip is False
    assert filler.suggest_drop is True
    assert filler.reason == "口头禅"

    junk = interpret("谢谢观看", -0.2, 0.1, 1.2)
    assert junk.skip is False
    assert junk.reason == "疑似空白误识别"

    short = interpret("啊", None, None, 0.2)
    assert short.suggest_drop is True


def test_real_sentence_is_kept():
    result = interpret("今天把导出功能做完。", -0.3, 0.05, 2.4)
    assert result.skip is False
    assert result.suggest_drop is False
    assert "导出" in result.text


def test_prompt_echo_is_not_kept_as_content():
    echoed = interpret("以下是普通话口述，可能夹杂英文单词。", -0.4, 0.2, 1.0)
    assert echoed.skip is True
    misheard = interpret("此下是普通话口述，可能夹杂英文单词。", -0.4, 0.2, 1.0)
    assert misheard.skip is True

    mixed = interpret("以下是普通话口述，可能夹杂英文单词。今天开会。", -0.3, 0.1, 2.0)
    assert mixed.suggest_drop is False
    assert mixed.text.startswith("今天开会")


def test_repeated_hallucination_is_only_a_suggestion():
    looped = interpret("1.2,1.2,1.2,1.2,1.2,1.2,1.2,1.2,1.2,1.2", -0.4, 0.1, 3.0)
    assert looped.skip is False
    assert looped.suggest_drop is True
    assert looped.reason == "疑似空白误识别"
    echoed = interpret("可夹杂英文术语，" * 6, -0.3, 0.1, 4.0)
    assert echoed.suggest_drop is True
    stutter = interpret("请问" + "问" * 30, -0.2, 0.1, 4.0)
    assert stutter.suggest_drop is True


def test_empty_text_is_skipped():
    assert interpret("  。 ", None, None, 1.0).skip is True
