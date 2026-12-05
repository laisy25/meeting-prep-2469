"""分段与编号单测：段落/发言人切换切分、1500 硬上限、偏移与覆盖不变量。"""

from __future__ import annotations

from support import PROCESSOR, assert_segments_consistent


def test_paragraph_break_splits():
    result = PROCESSOR.run("第一段内容。\n\n第二段内容。")
    assert len(result.segments) == 2
    assert result.segments[0].text == "第一段内容。"
    assert result.segments[1].text == "第二段内容。"


def test_speaker_switch_splits():
    text = "林致远：甲\n周可欣：乙\n林致远：丙\n周可欣：丁"
    result = PROCESSOR.run(text)
    assert len(result.segments) == 4
    assert [s.text[:2] for s in result.segments] == ["S1", "S2", "S1", "S2"]
    assert_segments_consistent(result)


def test_continuation_line_stays_with_speaker():
    text = "林致远：甲\n接着说了一句。\n周可欣：乙\n周可欣：丙\n林致远：丁"
    result = PROCESSOR.run(text)
    assert result.segments[0].text.endswith("接着说了一句。")
    assert len(result.segments) == 3


def test_segment_max_chars_is_hard_limit():
    result = PROCESSOR.run("甲" * 3000)
    assert len(result.segments) == 2
    assert all(segment.char_count <= 1500 for segment in result.segments)
    assert [s.char_count for s in result.segments] == [1500, 1500]


def test_exactly_1500_is_one_segment():
    result = PROCESSOR.run("甲" * 1500)
    assert len(result.segments) == 1
    assert result.segments[0].char_count == 1500


def test_1501_splits_into_two():
    result = PROCESSOR.run("甲" * 1501)
    assert len(result.segments) == 2
    assert result.segments[0].char_count <= 1500


def test_hard_split_prefers_sentence_boundary():
    text = ("吾" * 99 + "。") * 20
    result = PROCESSOR.run(text)
    assert all(segment.char_count <= 1500 for segment in result.segments)
    assert result.segments[0].text.endswith("。")
    assert result.segments[0].char_count == 1500


def test_numbering_is_continuous():
    result = PROCESSOR.run("\n\n".join(f"第{index}段" for index in range(30)))
    ids = [segment.seg_id for segment in result.segments]
    assert ids == [f"P{index:03d}" for index in range(1, 31)]


def test_numbering_beyond_999():
    text = "\n\n".join(f"第{index}段" for index in range(1005))
    result = PROCESSOR.run(text)
    assert len(result.segments) == 1005
    assert result.segments[-1].seg_id == "P1005"
    assert [int(s.seg_id[1:]) for s in result.segments] == list(range(1, 1006))


def test_segment_offsets_index_prepared_text():
    text = "林致远：甲。\n\n" + "乙" * 2000 + "\n\n周可欣：丙\n周可欣：丁"
    result = PROCESSOR.run(text)
    assert_segments_consistent(result)


def test_segments_cover_text_without_loss():
    text = "第一段。\n\n第二段。\n\n第三段。"
    result = PROCESSOR.run(text)
    rebuilt = "\n\n".join(segment.text for segment in result.segments)
    assert rebuilt == result.prepared_text


def test_segment_reports_speaker_codes():
    text = "林致远：甲\n周可欣：乙\n周可欣：丙\n林致远：丁"
    result = PROCESSOR.run(text)
    assert result.segments[0].speakers == ["S1"]
    assert result.segments[1].speakers == ["S2"]


def test_single_line_is_one_segment():
    result = PROCESSOR.run("只有一行内容。")
    assert len(result.segments) == 1
    assert result.segments[0].seg_id == "P001"


def test_whitespace_gaps_between_segments():
    text = "甲。\n\n\n\n乙。"
    result = PROCESSOR.run(text)
    assert len(result.segments) == 2
    assert result.segments[0].char_end < result.segments[1].char_start


def test_no_empty_segments():
    text = "\n\n\n甲。\n\n\n\n\n乙。\n\n"
    result = PROCESSOR.run(text)
    assert all(segment.text for segment in result.segments)
    assert len(result.segments) == 2


def test_long_paragraph_with_speakers_still_capped():
    head = "林致远：\n周可欣：\n林致远：\n周可欣："
    body = "内容" * 4000
    result = PROCESSOR.run(head + body)
    assert all(segment.char_count <= 1500 for segment in result.segments)
    assert_segments_consistent(result)
