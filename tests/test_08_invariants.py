"""整体不变量：确定性、性能、JSON 契约、边界输入。"""

from __future__ import annotations

import json
import time

import pytest

from meeting_prep.models import PreparedMeeting
from support import PROCESSOR, assert_segments_consistent, load_sample, run_sample


def test_same_input_same_output():
    text = "林致远：甲\n周可欣：乙\n林致远：丙\n周可欣：丁"
    assert PROCESSOR.run(text).model_dump() == PROCESSOR.run(text).model_dump()


def test_60000_chars_under_3_seconds():
    text = "林致远：这一句用来压测。\n" * 4600  # 约 55200 字，含发言人切换
    started = time.perf_counter()
    result = PROCESSOR.run(text)
    elapsed = time.perf_counter() - started
    assert result.segments
    assert elapsed < 3.0, f"60k 级输入耗时 {elapsed:.2f}s"


def test_prepared_meeting_json_round_trip():
    result = run_sample("sample_b_timestamp.md")
    restored = PreparedMeeting.model_validate_json(result.model_dump_json())
    assert restored.model_dump() == result.model_dump()


def test_to_model_payload_shape():
    result = run_sample("sample_a_standard.md")
    payload = result.to_model_payload()
    assert set(payload) == {"meeting_id", "meeting_type", "segments", "confidential_segment_count"}
    for row in payload["segments"]:
        assert set(row) == {"seg_id", "text", "char_start", "char_end", "confidential"}


def test_meeting_id_passthrough():
    result = PROCESSOR.run("甲。", {"meeting_id": "MT-2026-0011", "title": "范围对齐"})
    assert result.meeting_id == "MT-2026-0011"
    assert result.title == "范围对齐"
    assert result.to_model_payload()["meeting_id"] == "MT-2026-0011"


def test_unknown_meeting_type_falls_back_to_regular():
    result = PROCESSOR.run("甲。\n\n乙。", {"meeting_type": "standup"})
    assert result.is_closed_door is False
    assert not any(segment.confidential for segment in result.segments)


def test_name_at_segment_boundary_is_redacted():
    text = "甲" * 1490 + "\n\n林致远：乙\n林致远：丙"
    result = PROCESSOR.run(text)
    assert "林致远" not in result.prepared_text
    assert_segments_consistent(result)


def test_names_never_appear_in_segment_speaker_lists():
    result = run_sample("sample_c_closed_door.md")
    for segment in result.segments:
        assert all(code.startswith("S") and code[1:].isdigit() for code in segment.speakers)


def test_segment_ids_unique():
    result = PROCESSOR.run("\n\n".join(f"第{i}段" for i in range(50)))
    ids = [segment.seg_id for segment in result.segments]
    assert len(ids) == len(set(ids))


def test_output_counts_reported():
    raw = load_sample("sample_a_standard.md")
    result = PROCESSOR.run(raw, {"meeting_type": "regular"})
    assert result.input_chars == len(raw)
    assert result.output_chars == len(result.prepared_text)
    assert result.output_chars <= result.input_chars
    assert result.speaker_count == len(result.speaker_legend)


def test_json_serializable_without_names_in_body():
    result = run_sample("sample_a_standard.md")
    for name in ("林致远", "周可欣", "陈默"):
        assert name not in result.prepared_text
        assert all(name not in segment.text for segment in result.segments)
    raw = json.dumps(result.model_dump(), ensure_ascii=False)
    assert "S1" in raw
    assert "speaker_legend" in raw  # 代号表随快照留档，不进模型载荷


def test_very_long_single_sentence_has_no_punctuation():
    text = "甲" * 5000
    result = PROCESSOR.run(text)
    assert [segment.char_count for segment in result.segments] == [1500, 1500, 1500, 500]


def test_punctuation_split_keeps_chars():
    text = ("乙" * 149 + "。") * 30
    result = PROCESSOR.run(text)
    assert sum(segment.char_count for segment in result.segments) == len(result.prepared_text)


@pytest.mark.parametrize("size", [1499, 1500, 1501, 3001])
def test_various_sizes_are_capped(size):
    result = PROCESSOR.run("丙" * size)
    assert all(segment.char_count <= 1500 for segment in result.segments)
    assert sum(segment.char_count for segment in result.segments) == size
