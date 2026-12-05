"""业务异常：每种异常自带 HTTP 状态码，由 FastAPI 的统一异常处理器映射。

平台要求「超出上限返回 413 与中文提示」，所以异常消息一律写中文，
且必须带上具体数字（实测值与上限），便于调用方判断该拆到多小。
"""

from __future__ import annotations


class MeetingPrepError(Exception):
    """本模块所有可预期错误的基类。"""

    status_code = 400
    code = "meeting_prep_error"

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message

    def to_dict(self) -> dict[str, str]:
        return {"code": self.code, "detail": self.message}


class PayloadTooLarge(MeetingPrepError):
    """文本字数或上传字节数超过上限 -> 413。"""

    status_code = 413
    code = "payload_too_large"


class UnsupportedMediaType(MeetingPrepError):
    """扩展名不支持的输入 -> 415。"""

    status_code = 415
    code = "unsupported_media_type"


class InvalidInput(MeetingPrepError):
    """空文本、解码失败、docx 损坏等 -> 422。"""

    status_code = 422
    code = "invalid_input"
