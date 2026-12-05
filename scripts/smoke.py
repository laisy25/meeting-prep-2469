"""演示脚本：把 samples/ 下三份虚构纪要跑一遍，打印关键结果。

    python scripts/smoke.py

用于人工核对「姓名是否清零、分级是否连续、保密段是否正确、编号是否连续」。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from meeting_prep import MeetingTextPreprocessor  # noqa: E402

SAMPLES = ROOT / "samples"


def main() -> int:
    processor = MeetingTextPreprocessor()
    meta_rows = json.loads((SAMPLES / "meta.json").read_text("utf-8"))

    for filename, meta in meta_rows.items():
        text = (SAMPLES / filename).read_text("utf-8")
        result = processor.run(text, {"meeting_type": meta["meeting_type"], "title": meta["title"]})
        names_left = [n for n in meta["expected_speakers"] if n in result.prepared_text]
        print(f"\n== {filename} ==")
        print(f"  会议类型      : {result.meeting_type}（闭门会={result.is_closed_door}）")
        print(f"  输入/输出字数 : {result.input_chars} / {result.output_chars}")
        print(f"  发言人代号    : {result.speaker_map}")
        print(f"  分段数        : {len(result.segments)}（机密 {result.confidential_segment_count} 段）")
        print(f"  姓名残留      : {names_left or '无'}")
        print(f"  编号          : {result.segments[0].seg_id} ... {result.segments[-1].seg_id}")
        longest = max(s.char_count for s in result.segments)
        print(f"  最长段落      : {longest} 字（上限 {result.max_segment_chars}）")
        for segment in result.segments[:3]:
            head = segment.text.splitlines()[0]
            flag = "C" if segment.confidential else "-"
            print(f"  [{flag}] {segment.seg_id} {segment.char_start:>4}-{segment.char_end:<4} {head[:42]}")

        assert not names_left, f"{filename}: 仍有姓名残留 {names_left}"
        assert longest <= result.max_segment_chars
        assert [s.seg_id for s in result.segments] == [
            f"P{i:03d}" for i in range(1, len(result.segments) + 1)
        ]

    print("\n全部样本通过：无姓名残留、编号连续、每段 ≤1500 字。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
