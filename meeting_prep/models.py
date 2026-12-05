"""数据契约（pydantic v2）：输入参数、分段、代号表、输出快照。

字段设计刻意区分「给模型看的」与「只给系统看的」：
- segments / prepared_text 可以发给模型（姓名已代号化，不含 speaker_legend）；
- speaker_map 与 speaker_legend 只落任务输入快照，由系统在入队前写入草稿的
  speaker_legend 字段，导出时用 restore_speakers() 还原真实姓名。
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, field_validator

CLOSED_DOOR_TYPES = frozenset({"闭门会", "闭门", "closed", "closed-door", "closed_door", "private"})


class MeetingMeta(BaseModel):
    """会议元信息：决定闭门会口径、白名单发言人、别名合并。"""

    model_config = ConfigDict(extra="forbid")

    meeting_id: str | None = None
    title: str | None = None
    meeting_type: str = "regular"
    speaker_detection: str = "always"
    known_speakers: list[str] = Field(default_factory=list)
    speaker_aliases: dict[str, str] = Field(default_factory=dict)
    source_kind: str = "text"

    @field_validator("meeting_type")
    @classmethod
    def _normalize_type(cls, value: str) -> str:
        return (value or "regular").strip().lower()

    @field_validator("speaker_detection")
    @classmethod
    def _normalize_detection(cls, value: str) -> str:
        detection = (value or "always").strip().lower()
        if detection not in {"always", "strict"}:
            raise ValueError("speaker_detection 只能是 always（默认，零漏名）或 strict（叠加置信规则）")
        return detection

    def is_closed_door(self) -> bool:
        return self.meeting_type in CLOSED_DOOR_TYPES


class SpeakerEntry(BaseModel):
    """代号 -> 真实姓名。只存在于快照与导出环节，不进入模型请求。"""

    model_config = ConfigDict(extra="forbid")

    code: str
    name: str
    role: str | None = None
    aliases: list[str] = Field(default_factory=list)
    first_char_start: int = 0
    header_count: int = 0
    occurrence_count: int = 0


class Segment(BaseModel):
    """一个编号段落；text 恒等于 prepared_text[char_start:char_end]。"""

    model_config = ConfigDict(extra="forbid")

    seg_id: str
    text: str
    char_start: int
    char_end: int
    char_count: int
    confidential: bool = False
    confidential_reason: str | None = None
    speakers: list[str] = Field(default_factory=list)


class PreparedMeeting(BaseModel):
    """MeetingTextPreprocessor.run() 的返回值。"""

    model_config = ConfigDict(extra="forbid")

    meeting_id: str | None = None
    title: str | None = None
    meeting_type: str = "regular"
    source_kind: str = "text"
    is_closed_door: bool = False
    max_segment_chars: int = 1500
    input_chars: int = 0
    output_chars: int = 0
    prepared_text: str = ""
    segments: list[Segment] = Field(default_factory=list)
    speaker_map: dict[str, str] = Field(default_factory=dict)
    speaker_legend: list[SpeakerEntry] = Field(default_factory=list)
    confidential_segment_count: int = 0
    speaker_count: int = 0

    def to_model_payload(self) -> dict:
        """发给模型的最小载荷：只有分段文本与坐标，不含代号-姓名映射。"""
        return {
            "meeting_id": self.meeting_id,
            "meeting_type": self.meeting_type,
            "segments": [
                {
                    "seg_id": s.seg_id,
                    "text": s.text,
                    "char_start": s.char_start,
                    "char_end": s.char_end,
                    "confidential": s.confidential,
                }
                for s in self.segments
            ],
            "confidential_segment_count": self.confidential_segment_count,
        }


class PreprocessRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str
    meeting_meta: MeetingMeta = Field(default_factory=MeetingMeta)
