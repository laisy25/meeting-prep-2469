"""测试公共设施：路径、样本装载、docx 构造、常用断言。

tests/ 目录没有 __init__.py，pytest 会把 tests/ 本身放进 sys.path，
所以测试里可以直接 `from support import ...`。
"""

from __future__ import annotations

import json
import sys
from io import BytesIO
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from meeting_prep import MeetingTextPreprocessor  # noqa: E402

SAMPLES_DIR = ROOT / "samples"
PROCESSOR = MeetingTextPreprocessor()


def sample_meta() -> dict:
    return json.loads((SAMPLES_DIR / "meta.json").read_text("utf-8"))


def load_sample(filename: str) -> str:
    return (SAMPLES_DIR / filename).read_text("utf-8")


def run_sample(filename: str, **override):
    meta = dict(sample_meta()[filename])
    meta.update(override)
    meeting_meta = {"meeting_type": meta["meeting_type"], "title": meta["title"]}
    return PROCESSOR.run(load_sample(filename), meeting_meta)


def build_docx(paragraphs: list[str]) -> bytes:
    import docx

    document = docx.Document()
    for paragraph in paragraphs:
        document.add_paragraph(paragraph)
    buffer = BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def assert_segments_consistent(result) -> None:
    """单测/样本共用的三条结构不变量。"""
    ids = [segment.seg_id for segment in result.segments]
    assert ids == [f"P{index:03d}" for index in range(1, len(ids) + 1)]
    for segment in result.segments:
        assert segment.char_count == len(segment.text)
        assert segment.char_count <= result.max_segment_chars
        assert result.prepared_text[segment.char_start:segment.char_end] == segment.text
        assert segment.text.strip() == segment.text
    for prev, nxt in zip(result.segments, result.segments[1:]):
        assert prev.char_end <= nxt.char_start
        assert result.prepared_text[prev.char_end:nxt.char_start].strip() == ""
