"""限额与装载单测：60000 字、2 MB、扩展名、编码、docx。"""

from __future__ import annotations

import pytest

from meeting_prep.errors import InvalidInput, PayloadTooLarge, UnsupportedMediaType
from meeting_prep.loader import MAX_UPLOAD_BYTES, load_upload
from support import PROCESSOR, build_docx

TEXT_LIMIT = 60000


def test_exactly_60000_chars_is_accepted():
    result = PROCESSOR.run("甲" * TEXT_LIMIT)
    assert result.input_chars == TEXT_LIMIT
    assert len(result.segments) == 40


def test_60001_chars_raises_413():
    with pytest.raises(PayloadTooLarge) as excinfo:
        PROCESSOR.run("甲" * (TEXT_LIMIT + 1))
    assert excinfo.value.status_code == 413
    assert "60000" in str(excinfo.value)
    assert "超过" in str(excinfo.value)


def test_upload_larger_than_2mb_raises_413():
    with pytest.raises(PayloadTooLarge) as excinfo:
        load_upload("note.txt", b"a" * (MAX_UPLOAD_BYTES + 1))
    assert excinfo.value.status_code == 413
    assert "2 MB" in str(excinfo.value)


def test_upload_txt_ok():
    text = "林致远：甲\n林致远：乙"
    payload, kind = load_upload("note.txt", text.encode("utf-8"))
    assert payload == text
    assert kind == "txt"


def test_upload_md_ok():
    text = "林致远：甲\n林致远：乙"
    payload, kind = load_upload("note.md", text.encode("utf-8"))
    assert payload == text
    assert kind == "md"


def test_upload_docx_ok():
    data = build_docx(["林致远：甲", "林致远：乙"])
    payload, kind = load_upload("note.docx", data)
    assert kind == "docx"
    assert "林致远：甲" in payload


def test_upload_pdf_rejected_415():
    with pytest.raises(UnsupportedMediaType) as excinfo:
        load_upload("note.pdf", b"%PDF-1.4")
    assert excinfo.value.status_code == 415
    assert ".pdf" in str(excinfo.value)


def test_upload_without_suffix_rejected():
    with pytest.raises(UnsupportedMediaType):
        load_upload("note", b"hello")


def test_docx_text_over_limit_raises_413():
    data = build_docx(["甲" * (TEXT_LIMIT + 1)])
    with pytest.raises(PayloadTooLarge):
        load_upload("note.docx", data)


def test_gb18030_text_is_decoded():
    payload, _ = load_upload("note.txt", "会议纪要".encode("gb18030"))
    assert payload == "会议纪要"


def test_corrupted_docx_raises_422():
    with pytest.raises(InvalidInput):
        load_upload("note.docx", b"this is not a docx")


def test_empty_text_raises_422():
    with pytest.raises(InvalidInput) as excinfo:
        PROCESSOR.run("")
    assert excinfo.value.status_code == 422


def test_blank_upload_raises_422():
    with pytest.raises(InvalidInput):
        load_upload("note.txt", "   \n\n".encode("utf-8"))


def test_limit_constants_match_spec():
    from meeting_prep.loader import check_upload_size
    from meeting_prep.textnorm import MAX_TEXT_CHARS

    assert MAX_TEXT_CHARS == 60000
    assert MAX_UPLOAD_BYTES == 2 * 1024 * 1024
    check_upload_size(MAX_UPLOAD_BYTES)  # 正好 2MB 不报错
