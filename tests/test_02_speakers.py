"""发言人识别与代号化单测：两种行首格式、置信规则、全文脱敏、导出还原。"""

from __future__ import annotations

from meeting_prep.models import MeetingMeta
from meeting_prep.speakers import (
    build_speaker_table,
    code_names,
    codes_in_text,
    parse_header,
    restore_speakers,
)
from support import PROCESSOR, assert_segments_consistent


def test_colon_format_maps_to_codes():
    text = "林致远：第一句\n周可欣：第二句\n林致远：第三句\n周可欣：第四句"
    result = PROCESSOR.run(text)
    assert result.speaker_map == {"林致远": "S1", "周可欣": "S2"}
    assert "S1：第一句" in result.prepared_text
    assert "S2：第二句" in result.prepared_text


def test_same_speaker_reuses_code():
    result = PROCESSOR.run("林致远：甲\n林致远：乙\n林致远：丙")
    assert result.speaker_map == {"林致远": "S1"}
    assert result.speaker_legend[0].header_count == 3
    assert result.prepared_text.count("林致远") == 0


def test_timestamp_format_maps_to_codes():
    text = "林致远 00:00:12 甲\n周可欣 00:00:40 乙\n林致远 00:01:33 丙"
    result = PROCESSOR.run(text)
    assert result.speaker_map == {"林致远": "S1", "周可欣": "S2"}
    assert "S1 00:00:12 甲" in result.prepared_text
    assert "S2 00:00:40 乙" in result.prepared_text


def test_timestamp_bracketed():
    text = "林致远 [00:01:23] 甲\n林致远 [00:02:00] 乙"
    result = PROCESSOR.run(text)
    assert result.speaker_map == {"林致远": "S1"}
    assert "S1 [00:01:23] 甲" in result.prepared_text


def test_codes_assigned_by_first_appearance():
    text = "周可欣 00:00:01 甲\n林致远 00:00:02 乙\n陈默 00:00:03 丙\n周可欣 00:00:04 丁"
    result = PROCESSOR.run(text)
    assert result.speaker_map == {"周可欣": "S1", "林致远": "S2", "陈默": "S3"}


def test_role_captured_and_preserved():
    text = "林致远（主持人）：甲\n林致远（主持人）：乙"
    result = PROCESSOR.run(text)
    assert result.speaker_legend[0].role == "主持人"
    assert "S1（主持人）：甲" in result.prepared_text


def test_name_mentions_in_body_are_redacted():
    text = "林致远：请周可欣补充\n周可欣：好的，我补充\n林致远：那周可欣先说"
    result = PROCESSOR.run(text)
    assert "周可欣" not in result.prepared_text
    assert "S2" in result.prepared_text
    assert "S2：好的，我补充" in result.prepared_text


def test_stopword_header_is_not_speaker():
    assert parse_header("备注：这一行不是发言人") is None
    assert parse_header("议题：一期范围") is None
    assert parse_header("会议时间：2026-11-03 14:00") is None
    assert parse_header("参会人员：林致远、周可欣") is None


def test_single_header_is_coded_by_default():
    result = PROCESSOR.run("林致远：只出现一次的抬头")
    assert result.speaker_map == {"林致远": "S1"}
    assert "林致远" not in result.prepared_text


def test_structural_headings_are_not_speakers():
    text = (
        "议题一：会员数据中台\n议题一：会员数据中台\n"
        "备注：内部可见\n备注：内部可见\n"
        "第四项：线索池\n第四项：线索池"
    )
    result = PROCESSOR.run(text)
    assert result.speaker_map == {}
    assert "议题一：" in result.prepared_text


def test_strict_mode_requires_repetition():
    single = PROCESSOR.run("林致远：只出现一次", {"speaker_detection": "strict"})
    assert single.speaker_map == {}
    repeated = PROCESSOR.run("林致远：甲\n林致远：乙", {"speaker_detection": "strict"})
    assert repeated.speaker_map == {"林致远": "S1"}


def test_declared_speaker_accepted_with_single_header():
    result = PROCESSOR.run(
        "林致远：只出现一次，但已在白名单",
        {"known_speakers": ["林致远"], "speaker_detection": "strict"},
    )
    assert result.speaker_map == {"林致远": "S1"}
    assert "林致远" not in result.prepared_text


def test_alias_merges_into_same_code():
    text = "林总：甲\n林致远：乙\n林总：丙"
    result = PROCESSOR.run(text, {"speaker_aliases": {"林总": "林致远"}})
    assert result.speaker_map == {"林致远": "S1"}
    assert result.speaker_legend[0].aliases == ["林总"]
    assert "林总" not in result.prepared_text
    assert "林致远" not in result.prepared_text


def test_longest_name_replaced_first():
    text = "王伟明：甲\n王伟明：乙\n王伟：丙\n王伟：丁"
    result = PROCESSOR.run(text)
    assert result.speaker_map == {"王伟明": "S1", "王伟": "S2"}
    assert "王伟" not in result.prepared_text
    assert "S1：甲" in result.prepared_text
    assert "S2：丙" in result.prepared_text


def test_restore_speakers_round_trip():
    text = "林致远：甲\n周可欣：乙\n林致远：请周可欣补充\n周可欣：好"
    result = PROCESSOR.run(text)
    restored = restore_speakers(result.prepared_text, {e.code: e.name for e in result.speaker_legend})
    assert restored.count("林致远") == 2
    assert restored.count("周可欣") == 3


def test_code_pattern_does_not_confuse_s1_with_s10():
    assert codes_in_text("S10 与 S1 都在") == ["S10", "S1"]
    restored = restore_speakers("S10 与 S1", {"S1": "甲", "S10": "乙"})
    assert restored == "乙 与 甲"


def test_legend_reports_counts_and_offsets():
    text = "林致远 00:00:01 甲\n周可欣 00:00:02 乙\n林致远 00:00:03 丙"
    result = PROCESSOR.run(text)
    first = result.speaker_legend[0]
    assert first.code == "S1" and first.name == "林致远"
    assert first.header_count == 2
    assert first.occurrence_count == 2
    assert result.prepared_text[first.first_char_start:first.first_char_start + 2] == "S1"


def test_latin_name_header():
    text = "Alice：甲\nAlice：乙\nBob：丙\nBob：丁"
    result = PROCESSOR.run(text)
    assert result.speaker_map == {"Alice": "S1", "Bob": "S2"}
    assert "Alice" not in result.prepared_text


def test_no_speaker_at_all_still_segments():
    result = PROCESSOR.run("第一段没有发言人。\n\n第二段也没有。")
    assert result.speaker_map == {}
    assert result.speaker_legend == []
    assert len(result.segments) == 2
    assert_segments_consistent(result)


def test_table_builder_is_pure_and_reusable():
    lines = ["林致远：甲", "林致远：乙"]
    table = build_speaker_table(lines)
    coded, counts = code_names(lines, table)
    assert coded == ["S1：甲", "S1：乙"]
    assert counts == {"S1": 2}
    assert table.code_for("林致远") == "S1"
    assert table.code_for("不存在") is None


def test_meeting_meta_rejects_unknown_field():
    import pytest

    with pytest.raises(Exception):
        MeetingMeta(unknown_field=1)


def test_meeting_meta_speaker_detection_validation():
    import pytest

    assert MeetingMeta().speaker_detection == "always"
    assert MeetingMeta(speaker_detection="STRICT").speaker_detection == "strict"
    with pytest.raises(Exception):
        MeetingMeta(speaker_detection="maybe")
