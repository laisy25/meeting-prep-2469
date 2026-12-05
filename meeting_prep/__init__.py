"""会后纪要预处理（S5-OPS-030）。

对外只暴露三样东西：
    MeetingTextPreprocessor  核心流水线
    PreparedMeeting          输出快照（pydantic）
    restore_speakers()       导出时把 S 代号还原成真实姓名
"""

from __future__ import annotations

from .confidential import strip_markers
from .errors import InvalidInput, MeetingPrepError, PayloadTooLarge, UnsupportedMediaType
from .loader import MAX_UPLOAD_BYTES, extract_docx, load_upload
from .models import MeetingMeta, PreparedMeeting, PreprocessRequest, Segment, SpeakerEntry
from .preprocessor import MeetingTextPreprocessor
from .speakers import build_speaker_table, code_names, codes_in_text, restore_speakers
from .textnorm import MAX_TEXT_CHARS, clean_text

__all__ = [
    "MAX_TEXT_CHARS",
    "MAX_UPLOAD_BYTES",
    "MeetingMeta",
    "MeetingPrepError",
    "MeetingTextPreprocessor",
    "PreparedMeeting",
    "PreprocessRequest",
    "InvalidInput",
    "PayloadTooLarge",
    "Segment",
    "SpeakerEntry",
    "UnsupportedMediaType",
    "build_speaker_table",
    "clean_text",
    "code_names",
    "codes_in_text",
    "extract_docx",
    "load_upload",
    "restore_speakers",
    "strip_markers",
]

__version__ = "1.0.0"
