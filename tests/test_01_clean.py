"""清洗规则单测：全角半角、语气词、空行、标点（对应 README 的清洗规则表）。"""

from __future__ import annotations

import pytest

from meeting_prep.errors import InvalidInput
from meeting_prep.textnorm import (
    clean_text,
    normalize_newlines,
    normalize_punctuation,
    normalize_width,
    strip_repeated_fillers,
    tidy_punctuation,
)


def test_normalize_newlines_crlf_and_cr():
    assert normalize_newlines("甲\r\n乙\r丙") == "甲\n乙\n丙"


def test_normalize_width_fullwidth_digits():
    assert normalize_width("预算１２３万元") == "预算123万元"


def test_normalize_width_fullwidth_latin_and_slash():
    assert normalize_width("ＣＲＭ／ＳＯＰ") == "CRM/SOP"


def test_normalize_width_ideographic_space_and_tab():
    assert normalize_width("全角　空格\t制表") == "全角 空格 制表"


def test_normalize_punctuation_between_cjk():
    assert normalize_punctuation("你好,世界;开始:第一步!好的?") == "你好，世界；开始：第一步！好的？"


def test_normalize_punctuation_keeps_decimal_point():
    # 数字/英文之间的 ASCII 标点不动，保住 3.5 与 v1.2
    assert normalize_punctuation("版本v1.2, 比例3.5") == "版本v1.2, 比例3.5"


def test_strip_repeated_fillers_run_removed():
    assert strip_repeated_fillers("嗯嗯嗯我觉得") == "我觉得"


def test_strip_repeated_fillers_with_light_separators():
    assert strip_repeated_fillers("嗯、嗯、嗯，开始") == "开始"


def test_strip_repeated_fillers_keeps_single():
    assert strip_repeated_fillers("嗯，我觉得") == "嗯，我觉得"


def test_strip_repeated_fillers_stutter_word():
    assert strip_repeated_fillers("然后然后然后我们继续") == "然后我们继续"


def test_strip_repeated_fillers_stutter_with_comma():
    assert strip_repeated_fillers("那个，那个，那个字段") == "那个字段"


def test_clean_text_handles_crlf_and_spaces():
    assert clean_text("  第一行  \r\n\r\n\r\n  第二行\t内容  ") == "第一行\n\n第二行 内容"


def test_clean_text_collapses_inner_spaces():
    assert clean_text("今天   讨论    三件事") == "今天 讨论 三件事"


def test_clean_text_merges_multiple_blank_lines():
    assert clean_text("甲\n\n\n\n乙") == "甲\n\n乙"


def test_clean_text_collapses_repeated_punctuation():
    assert clean_text("这个方案真的。。。可以") == "这个方案真的。可以"


def test_clean_text_removes_isolated_punct_after_filler():
    assert clean_text("嗯嗯嗯，我觉得可以") == "我觉得可以"


def test_clean_text_keeps_ellipsis():
    assert "……" in clean_text("等一下……我确认下")


def test_clean_text_applies_end_to_end():
    text = "１２３\r\nＡＢＣ：嗯嗯嗯，好,我们开始\r\n\r\n\r\n下一步\r\n"
    assert clean_text(text) == "123\nABC：好，我们开始\n\n下一步"


def test_clean_text_rejects_empty():
    with pytest.raises(InvalidInput):
        clean_text("")


def test_clean_text_rejects_whitespace_only():
    with pytest.raises(InvalidInput):
        clean_text("   \n\n \t ")


def test_clean_text_is_idempotent():
    text = "嗯嗯嗯，那个那个字段\r\n\r\n\r\n要补上,谢谢！\r\n"
    once = clean_text(text)
    assert clean_text(once) == once


def test_tidy_punctuation_strips_trailing_comma():
    assert tidy_punctuation("第一项，第二项、") == "第一项，第二项"


def test_clean_text_keeps_ascii_punct_inside_code():
    # 反例保护：v1.2、48 小时这类不能被动
    assert clean_text("48 小时内首访，时间为 v1.2") == "48 小时内首访，时间为 v1.2"
