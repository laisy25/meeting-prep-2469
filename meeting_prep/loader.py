"""输入装载：粘贴文本或上传 .txt / .md / .docx。

限额按规定：
  - 文件 ≤ 2 MB（2 * 1024 * 1024 字节，超了 413）；
  - 总字数 ≤ 60000 字（超了 413）；
  - 扩展名只认 .txt / .md / .docx（其他 415）；
  - 编码先 UTF-8（含 BOM），失败退 GB18030，仍失败 422。
"""

from __future__ import annotations

from pathlib import PurePath

from .errors import InvalidInput, PayloadTooLarge, UnsupportedMediaType
from .textnorm import MAX_TEXT_CHARS

MAX_UPLOAD_BYTES = 2 * 1024 * 1024
TEXT_SUFFIXES = {".txt", ".md", ".markdown"}
DOCX_SUFFIXES = {".docx"}
ALLOWED_SUFFIXES = TEXT_SUFFIXES | DOCX_SUFFIXES


def check_upload_size(size: int) -> None:
    if size > MAX_UPLOAD_BYTES:
        raise PayloadTooLarge(
            f"上传文件 {_mb(size)} MB，超过 2 MB 上限（{MAX_UPLOAD_BYTES} 字节），请拆分后重试"
        )


def decode_text(data: bytes) -> str:
    for encoding in ("utf-8-sig", "gb18030"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise InvalidInput("文件不是 UTF-8 或 GB18030 编码的文本，无法解码")


def extract_docx(data: bytes) -> str:
    try:
        import docx  # python-docx
    except ImportError as exc:  # pragma: no cover - 依赖缺失时的兜底
        raise UnsupportedMediaType(
            "服务端缺少 python-docx 依赖，暂时无法解析 .docx；请先 pip install -r requirements.txt"
        ) from exc

    from io import BytesIO

    try:
        document = docx.Document(BytesIO(data))
    except Exception as exc:  # noqa: BLE001 - 第三方库异常类型不稳定，统一转 422
        raise InvalidInput(f".docx 解析失败（文件可能损坏或不是 Word 文档）：{exc}") from exc

    parts: list[str] = []
    for paragraph in document.paragraphs:
        text = paragraph.text.strip()
        if text:
            parts.append(text)
    for table in document.tables:
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells]
            line = " | ".join([cell for cell in cells if cell])
            if line:
                parts.append(line)
    return "\n".join(parts)


def load_upload(filename: str, data: bytes) -> tuple[str, str]:
    """返回（文本, source_kind）。"""
    check_upload_size(len(data))
    suffix = PurePath(filename or "").suffix.lower()
    if suffix not in ALLOWED_SUFFIXES:
        raise UnsupportedMediaType(
            f"不支持的文件类型「{suffix or '无扩展名'}」，只接受 .txt / .md / .docx"
        )
    if suffix in DOCX_SUFFIXES:
        text = extract_docx(data)
        kind = "docx"
    else:
        text = decode_text(data)
        kind = "md" if suffix in {".md", ".markdown"} else "txt"

    if len(text) > MAX_TEXT_CHARS:
        raise PayloadTooLarge(
            f"文本共 {len(text)} 字，超过单次 {MAX_TEXT_CHARS} 字上限，请拆分后重试"
        )
    if not text.strip():
        raise InvalidInput("文件里没有可用文本")
    return text, kind


def _mb(size: int) -> str:
    return f"{size / (1024 * 1024):.2f}"
