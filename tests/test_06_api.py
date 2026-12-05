"""HTTP 接口测试：413/415/422 映射、上传、契约与 OpenAPI。"""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from meeting_prep.main import app
from support import load_sample

client = TestClient(app)

LONG_TEXT = "甲" * 60001


def test_healthz():
    response = client.get("/healthz")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["max_text_chars"] == 60000
    assert body["max_segment_chars"] == 1500


def test_limits_endpoint():
    body = client.get("/api/v1/meeting-notes/limits").json()
    assert body["max_upload_bytes"] == 2 * 1024 * 1024
    assert ".docx" in body["allowed_suffixes"]


def test_preprocess_ok():
    text = "林致远：甲\n周可欣：乙\n林致远：丙\n周可欣：丁"
    response = client.post("/api/v1/meeting-notes/preprocess", json={"text": text})
    assert response.status_code == 200
    body = response.json()
    assert body["speaker_map"] == {"林致远": "S1", "周可欣": "S2"}
    assert body["segments"][0]["seg_id"] == "P001"
    assert body["speaker_legend"][0]["code"] == "S1"


def test_preprocess_rejects_over_limit_with_413():
    response = client.post("/api/v1/meeting-notes/preprocess", json={"text": LONG_TEXT})
    assert response.status_code == 413
    body = response.json()
    assert body["code"] == "payload_too_large"
    assert "60000" in body["detail"]


def test_preprocess_empty_text_422():
    response = client.post("/api/v1/meeting-notes/preprocess", json={"text": "   "})
    assert response.status_code == 422
    assert response.json()["code"] == "invalid_input"


def test_preprocess_unknown_meta_field_422():
    response = client.post(
        "/api/v1/meeting-notes/preprocess",
        json={"text": "甲。\n\n乙。", "meeting_meta": {"not_allowed": 1}},
    )
    assert response.status_code == 422


def test_upload_txt_ok():
    files = {"file": ("note.txt", "林致远：甲\n林致远：乙".encode("utf-8"), "text/plain")}
    response = client.post("/api/v1/meeting-notes/preprocess/upload", files=files)
    assert response.status_code == 200
    assert response.json()["source_kind"] == "txt"


def test_upload_with_meeting_meta_closed_door():
    files = {"file": ("note.md", "甲。\n\n乙。".encode("utf-8"), "text/markdown")}
    response = client.post(
        "/api/v1/meeting-notes/preprocess/upload",
        files=files,
        data={"meeting_meta": json.dumps({"meeting_type": "闭门会"})},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["is_closed_door"] is True
    assert all(segment["confidential"] for segment in body["segments"])


def test_upload_too_large_413():
    files = {"file": ("big.txt", b"a" * (2 * 1024 * 1024 + 1), "text/plain")}
    response = client.post("/api/v1/meeting-notes/preprocess/upload", files=files)
    assert response.status_code == 413
    assert "2 MB" in response.json()["detail"]


def test_upload_pdf_415():
    files = {"file": ("note.pdf", b"%PDF-1.4", "application/pdf")}
    response = client.post("/api/v1/meeting-notes/preprocess/upload", files=files)
    assert response.status_code == 415


def test_openapi_contains_both_routes():
    schema = client.get("/openapi.json").json()
    paths = schema["paths"]
    assert "/api/v1/meeting-notes/preprocess" in paths
    assert "/api/v1/meeting-notes/preprocess/upload" in paths
    assert "PreparedMeeting" in schema["components"]["schemas"]


def test_response_never_leaks_speaker_names_in_segments():
    """分段正文与 prepared_text 零姓名；代号-姓名映射只出现在 speaker_legend/speaker_map（系统留档用）。"""
    text = load_sample("sample_a_standard.md")
    response = client.post(
        "/api/v1/meeting-notes/preprocess",
        json={"text": text, "meeting_meta": {"meeting_type": "regular"}},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["prepared_text"]
    for name in ("林致远", "周可欣", "陈默"):
        assert name not in body["prepared_text"]
        assert all(name not in segment["text"] for segment in body["segments"])
    assert body["speaker_legend"], "代号表应随快照返回，供复核与导出还原"


def test_upload_bad_meeting_meta_422():
    files = {"file": ("note.txt", "甲。".encode("utf-8"), "text/plain")}
    response = client.post(
        "/api/v1/meeting-notes/preprocess/upload",
        files=files,
        data={"meeting_meta": "{not json"},
    )
    assert response.status_code == 422


def test_upload_meeting_meta_must_be_object():
    files = {"file": ("note.txt", "甲。".encode("utf-8"), "text/plain")}
    response = client.post(
        "/api/v1/meeting-notes/preprocess/upload",
        files=files,
        data={"meeting_meta": json.dumps([1, 2])},
    )
    assert response.status_code == 422


@pytest.mark.parametrize("text", ["只有一行。", "甲。\n\n乙。"])
def test_preprocess_small_inputs_ok(text):
    response = client.post("/api/v1/meeting-notes/preprocess", json={"text": text})
    assert response.status_code == 200
