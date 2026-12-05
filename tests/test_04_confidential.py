"""保密标记单测：【不公开】区间、闭门会全量、标记清理、边界与嵌套。"""

from __future__ import annotations

from support import PROCESSOR, load_sample


def test_marker_region_is_confidential():
    text = "公开内容第一段。\n\n【不公开】\n秘密内容第二段。\n【/不公开】\n\n公开内容第三段。"
    result = PROCESSOR.run(text)
    flags = [segment.confidential for segment in result.segments]
    assert flags == [False, True, False]
    assert result.confidential_segment_count == 1


def test_markers_removed_from_prepared_text():
    text = "公开。\n\n【不公开】\n秘密。\n【/不公开】\n\n结束。"
    result = PROCESSOR.run(text)
    assert "【不公开】" not in result.prepared_text
    assert "【/不公开】" not in result.prepared_text


def test_closed_door_marks_every_segment():
    result = PROCESSOR.run(load_sample("sample_c_closed_door.md"), {"meeting_type": "闭门会"})
    assert result.is_closed_door is True
    assert result.segments
    assert all(segment.confidential for segment in result.segments)
    assert all(segment.confidential_reason == "closed_door" for segment in result.segments)


def test_closed_door_accepts_english_alias():
    result = PROCESSOR.run("甲。\n\n乙。", {"meeting_type": "closed"})
    assert result.is_closed_door is True
    assert all(segment.confidential for segment in result.segments)


def test_multiple_marker_regions():
    text = "公开一。\n\n【不公开】\n密一。\n【/不公开】\n\n公开二。\n\n【不公开】\n密二。\n【/不公开】"
    result = PROCESSOR.run(text)
    flags = [segment.confidential for segment in result.segments]
    assert flags == [False, True, False, True]


def test_unclosed_marker_covers_to_end():
    text = "公开。\n\n【不公开】\n秘密到文末。"
    result = PROCESSOR.run(text)
    assert result.segments[0].confidential is False
    assert result.segments[-1].confidential is True


def test_nested_marker_depth():
    text = "【不公开】外【不公开】内【/不公开】仍是外【/不公开】收尾。"
    result = PROCESSOR.run(text)
    assert len(result.segments) == 1
    assert result.segments[0].confidential is True
    assert "不公开" not in result.prepared_text


def test_marker_inside_a_segment_marks_whole_segment():
    text = "开头【不公开】秘密内容【/不公开】结尾。"
    result = PROCESSOR.run(text)
    assert len(result.segments) == 1
    assert result.segments[0].confidential is True
    assert result.segments[0].confidential_reason == "marker"


def test_halfwidth_bracket_variant():
    text = "[不公开]秘密内容[/不公开]\n\n公开内容。"
    result = PROCESSOR.run(text)
    assert result.segments[0].confidential is True
    assert result.segments[1].confidential is False


def test_empty_marker_pair_marks_nothing():
    text = "【不公开】【/不公开】公开内容。"
    result = PROCESSOR.run(text)
    assert result.confidential_segment_count == 0
    assert result.segments[0].text == "公开内容。"


def test_marker_only_line_does_not_crash():
    text = "甲。\n\n【不公开】\n【不公开】\n乙。\n【/不公开】\n【/不公开】\n\n丙。"
    result = PROCESSOR.run(text)
    assert all(segment.char_count > 0 for segment in result.segments)
    assert any(segment.confidential for segment in result.segments)


def test_marker_reason_reported():
    text = "公开。\n\n【不公开】\n秘密。\n【/不公开】"
    result = PROCESSOR.run(text)
    assert result.segments[0].confidential_reason is None
    assert result.segments[1].confidential_reason == "marker"
