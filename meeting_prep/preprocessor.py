"""MeetingTextPreprocessor：把原始纪要文本变成可直接入队的 PreparedMeeting。

流水线（顺序不能换，全是坐标敏感的）：
    原始文本
      -> clean_text()           清洗（全角半角、语气词、空行）
      -> build_speaker_table()  识别两种行首格式，按置信规则发代号
      -> code_names()           正文里所有姓名/别名 -> 代号
      -> strip_markers()        删保密标记并记录机密区间（最终坐标）
      -> segment_text()         按段落/发言人切换切分，超长硬切
      -> PreparedMeeting        分段 + 代号表（代号表不进模型载荷）

字数上限按原始输入计（len(text) > 60000 -> 413），与平台口径一致。
"""

from __future__ import annotations

from .confidential import overlaps, strip_markers
from .errors import InvalidInput, PayloadTooLarge
from .models import MeetingMeta, PreparedMeeting, Segment, SpeakerEntry
from .segmenter import line_offsets, segment_text
from .speakers import build_speaker_table, code_names, codes_in_text
from .textnorm import MAX_TEXT_CHARS, clean_text


class MeetingTextPreprocessor:
    """本单的核心类：run(text, meeting_meta) -> PreparedMeeting。"""

    MAX_CHARS = MAX_TEXT_CHARS
    MAX_SEGMENT_CHARS = 1500

    def run(self, text: str, meeting_meta: MeetingMeta | dict | None = None) -> PreparedMeeting:
        meta = self._coerce_meta(meeting_meta)

        if not isinstance(text, str):
            raise InvalidInput("输入必须是文本字符串")
        if len(text) > self.MAX_CHARS:
            raise PayloadTooLarge(
                f"文本共 {len(text)} 字，超过单次 {self.MAX_CHARS} 字上限，请拆分后重试"
            )

        cleaned = clean_text(text)
        lines = cleaned.split("\n")

        table = build_speaker_table(
            lines,
            meta.known_speakers,
            meta.speaker_aliases,
            detection=meta.speaker_detection,
        )
        coded_lines, _ = code_names(lines, table)
        coded = "\n".join(coded_lines)

        prepared, conf_spans = strip_markers(coded)
        closed_door = meta.is_closed_door()

        ranges = segment_text(prepared, table.line_codes, self.MAX_SEGMENT_CHARS)
        segments: list[Segment] = []
        confidential_count = 0
        for index, (start, end) in enumerate(ranges, start=1):
            body = prepared[start:end]
            if closed_door:
                confidential, reason = True, "closed_door"
            elif overlaps(conf_spans, start, end):
                confidential, reason = True, "marker"
            else:
                confidential, reason = False, None
            if confidential:
                confidential_count += 1
            segments.append(
                Segment(
                    seg_id=f"P{index:03d}",
                    text=body,
                    char_start=start,
                    char_end=end,
                    char_count=len(body),
                    confidential=confidential,
                    confidential_reason=reason,
                    speakers=codes_in_text(body),
                )
            )

        legend = self._build_legend(table, prepared)
        return PreparedMeeting(
            meeting_id=meta.meeting_id,
            title=meta.title,
            meeting_type=meta.meeting_type,
            source_kind=meta.source_kind,
            is_closed_door=closed_door,
            max_segment_chars=self.MAX_SEGMENT_CHARS,
            input_chars=len(text),
            output_chars=len(prepared),
            prepared_text=prepared,
            segments=segments,
            speaker_map=dict(table.name_to_code),
            speaker_legend=legend,
            confidential_segment_count=confidential_count,
            speaker_count=len(legend),
        )

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def _coerce_meta(meeting_meta: MeetingMeta | dict | None) -> MeetingMeta:
        if isinstance(meeting_meta, MeetingMeta):
            return meeting_meta
        if meeting_meta is None:
            return MeetingMeta()
        return MeetingMeta.model_validate(meeting_meta)

    @staticmethod
    def _build_legend(table, prepared: str) -> list[SpeakerEntry]:
        rows = line_offsets(prepared)
        legend: list[SpeakerEntry] = []
        for code in sorted(table.code_to_entry, key=lambda c: int(c[1:])):
            info = table.code_to_entry[code]
            first_line = info["first_line"]
            first_offset = 0
            if 0 <= first_line < len(rows):
                line_start, line_text = rows[first_line]
                pos = line_text.find(code)
                first_offset = line_start + (pos if pos >= 0 else 0)
            legend.append(
                SpeakerEntry(
                    code=code,
                    name=info["name"],
                    role=info["role"],
                    aliases=list(info["aliases"]),
                    first_char_start=first_offset,
                    header_count=info["header_count"],
                    occurrence_count=info["occurrence_count"],
                )
            )
        return legend
