"""FastAPI 应用：会后纪要预处理。

POST /api/v1/meeting-notes/preprocess           JSON：{text, meeting_meta}
POST /api/v1/meeting-notes/preprocess/upload     multipart：file(.txt/.md/.docx) + meeting_meta(JSON 字符串，可选)
GET  /healthz                                    健康检查与限额
GET  /api/v1/meeting-notes/limits                限额常量（前端做前置校验用）

错误码：超字数/超 2MB -> 413；扩展名不支持 -> 415；空文本/解码失败/docx 损坏 -> 422。
"""

from __future__ import annotations

import json

from fastapi import FastAPI, File, Form, UploadFile
from fastapi.responses import JSONResponse

from .errors import InvalidInput, MeetingPrepError
from .loader import MAX_UPLOAD_BYTES, load_upload
from .models import MeetingMeta, PreprocessRequest, PreparedMeeting
from .preprocessor import MeetingTextPreprocessor
from .textnorm import MAX_TEXT_CHARS

app = FastAPI(
    title="会后纪要预处理（S5-OPS-030）",
    version="1.0.0",
    description="清洗、发言人代号化、分段编号、保密标记。代号表不进模型载荷。",
)

processor = MeetingTextPreprocessor()


@app.exception_handler(MeetingPrepError)
async def meeting_prep_error_handler(_request, exc: MeetingPrepError) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content=exc.to_dict())


@app.get("/healthz")
def healthz() -> dict:
    return {
        "status": "ok",
        "service": "meeting-prep",
        "max_text_chars": MAX_TEXT_CHARS,
        "max_segment_chars": MeetingTextPreprocessor.MAX_SEGMENT_CHARS,
        "max_upload_bytes": MAX_UPLOAD_BYTES,
    }


@app.get("/api/v1/meeting-notes/limits")
def limits() -> dict:
    return {
        "max_text_chars": MAX_TEXT_CHARS,
        "max_segment_chars": MeetingTextPreprocessor.MAX_SEGMENT_CHARS,
        "max_upload_bytes": MAX_UPLOAD_BYTES,
        "allowed_suffixes": [".txt", ".md", ".docx"],
    }


@app.post("/api/v1/meeting-notes/preprocess", response_model=PreparedMeeting)
def preprocess(request: PreprocessRequest) -> PreparedMeeting:
    return processor.run(request.text, request.meeting_meta)


@app.post("/api/v1/meeting-notes/preprocess/upload", response_model=PreparedMeeting)
async def preprocess_upload(
    file: UploadFile = File(...),
    meeting_meta: str | None = Form(default=None),
) -> PreparedMeeting:
    raw = await file.read()
    text, kind = load_upload(file.filename or "", raw)
    meta = MeetingMeta(source_kind=kind)
    if meeting_meta:
        try:
            payload = json.loads(meeting_meta)
        except json.JSONDecodeError as exc:
            raise InvalidInput(f"meeting_meta 不是合法 JSON：{exc}") from exc
        if not isinstance(payload, dict):
            raise InvalidInput("meeting_meta 必须是 JSON 对象")
        payload.setdefault("source_kind", kind)
        meta = MeetingMeta.model_validate(payload)
    return processor.run(text, meta)
