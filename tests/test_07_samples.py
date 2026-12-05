"""三份虚构样本的验收回归：两种发言人格式、不公开标记、闭门会、姓名零残留。"""

from __future__ import annotations

import json

import pytest

from support import PROCESSOR, assert_segments_consistent, load_sample, run_sample, sample_meta

NAMES = ("林致远", "周可欣", "陈默")


@pytest.mark.parametrize("filename", sorted(sample_meta()))
def test_no_speaker_name_in_prepared_text(filename):
    result = run_sample(filename)
    assert result.prepared_text
    for name in NAMES:
        assert name not in result.prepared_text


@pytest.mark.parametrize("filename", sorted(sample_meta()))
def test_no_speaker_name_in_any_segment(filename):
    result = run_sample(filename)
    for segment in result.segments:
        for name in NAMES:
            assert name not in segment.text


@pytest.mark.parametrize("filename", sorted(sample_meta()))
def test_segments_are_capped_and_numbered(filename):
    result = run_sample(filename)
    assert result.segments
    assert_segments_consistent(result)


@pytest.mark.parametrize("filename", sorted(sample_meta()))
def test_speaker_codes_match_expected_names(filename):
    meta = sample_meta()[filename]
    result = run_sample(filename)
    assert set(result.speaker_map) == set(meta["expected_speakers"])
    assert set(result.speaker_map.values()) == {"S1", "S2", "S3"}


@pytest.mark.parametrize("filename", sorted(sample_meta()))
def test_model_payload_has_no_legend(filename):
    result = run_sample(filename)
    payload = result.to_model_payload()
    raw = json.dumps(payload, ensure_ascii=False)
    for name in NAMES:
        assert name not in raw
    assert "speaker_legend" not in payload
    assert "speaker_map" not in payload


def test_sample_a_marker_region_flags():
    result = run_sample("sample_a_standard.md")
    confidential = [segment for segment in result.segments if segment.confidential]
    assert len(confidential) == 3
    assert all(segment.confidential_reason == "marker" for segment in confidential)
    joined = "".join(segment.text for segment in confidential)
    assert "8 万元" in joined and "12%" in joined
    assert "8 万元" not in "".join(
        segment.text for segment in result.segments if not segment.confidential
    )


def test_sample_b_timestamp_format_preserved():
    result = run_sample("sample_b_timestamp.md")
    assert "S1 00:00:12" in result.prepared_text
    assert "S2 00:00:40" in result.prepared_text
    assert "S3 00:01:05" in result.prepared_text
    assert result.confidential_segment_count >= 1


def test_sample_c_closed_door_all_confidential():
    meta = sample_meta()["sample_c_closed_door.md"]
    assert meta["meeting_type"] == "闭门会"
    result = run_sample("sample_c_closed_door.md")
    assert result.is_closed_door
    assert all(segment.confidential for segment in result.segments)
    assert result.confidential_segment_count == len(result.segments)


def test_sample_meta_is_consistent_with_detection():
    meta = sample_meta()
    for filename, row in meta.items():
        result = run_sample(filename)
        assert result.speaker_count == len(row["expected_speakers"])
        if row["has_marker"]:
            assert result.confidential_segment_count >= 1
        else:
            assert result.confidential_segment_count in (0, len(result.segments))


def test_restore_round_trip_on_samples():
    from meeting_prep import restore_speakers

    for filename in sample_meta():
        result = run_sample(filename)
        restored = restore_speakers(
            result.prepared_text, {entry.code: entry.name for entry in result.speaker_legend}
        )
        for name in sample_meta()[filename]["expected_speakers"]:
            assert name in restored
            assert name not in result.prepared_text


def test_samples_are_fictional_and_small():
    for filename in sample_meta():
        raw = load_sample(filename)
        assert len(raw) < 2000
        assert "客户名称" not in raw
        assert "138000" not in raw


def test_processor_is_reusable_across_runs():
    first = PROCESSOR.run(load_sample("sample_a_standard.md"))
    second = PROCESSOR.run(load_sample("sample_a_standard.md"))
    assert first.model_dump() == second.model_dump()
