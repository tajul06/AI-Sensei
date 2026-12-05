import os
import sys
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from langchain_core.documents import Document

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))


def test_check_pdf_health_flags_low_char_and_encoding_error_pages():
    from services.pdf_loader import check_pdf_health

    docs = [
        Document(page_content="A" * 120, metadata={"page": 1}),
        Document(page_content="Too short", metadata={"page": 2}),
        Document(page_content=("\ufffd" * 10) + ("B" * 90), metadata={"page": 3}),
        Document(page_content="C" * 150, metadata={"page": 4}),
        Document(page_content="D" * 150, metadata={"page": 5}),
    ]

    report = check_pdf_health(docs)
    assert report["total_pages"] == 5
    flagged_pages = {item["page"]: item["reason"] for item in report["flagged_pages"]}
    assert 2 in flagged_pages
    assert 3 in flagged_pages
    assert 1 not in flagged_pages


def test_check_pdf_health_raises_when_mostly_flagged():
    from services.pdf_loader import UnreadablePDFError, check_pdf_health

    docs = [
        Document(page_content="x", metadata={"page": 1}),
        Document(page_content="y", metadata={"page": 2}),
        Document(page_content="z", metadata={"page": 3}),
        Document(page_content="w", metadata={"page": 4}),
        Document(page_content="v", metadata={"page": 5}),
        Document(page_content="A" * 250, metadata={"page": 6}),
    ]

    with pytest.raises(UnreadablePDFError):
        check_pdf_health(docs)


def test_check_pdf_health_raises_when_total_text_too_short():
    from services.pdf_loader import UnreadablePDFError, check_pdf_health

    docs = [
        Document(page_content="A" * 60, metadata={"page": 1}),
        Document(page_content="B" * 60, metadata={"page": 2}),
    ]

    with pytest.raises(UnreadablePDFError):
        check_pdf_health(docs)


def test_upload_pdf_returns_422_on_unreadable_pdf():
    from main import app
    from services.auth import get_current_user
    from services.pdf_loader import UnreadablePDFError

    app.dependency_overrides[get_current_user] = lambda: "u1"
    try:
        with patch("api.upload_pdf.load_and_embed_documents", new=AsyncMock(side_effect=UnreadablePDFError("Scanned PDF"))):
            client = TestClient(app)
            response = client.post(
                "/upload_pdf/",
                files={"files": ("scan.pdf", b"%PDF-1.4 fake", "application/pdf")},
                data={"subject": "Math"},
            )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 422
    assert "Scanned PDF" in response.json()["message"]


def test_upload_pdf_returns_200_with_health_report():
    from main import app
    from services.auth import get_current_user

    health_report = {
        "total_pages": 3,
        "flagged_pages": [{"page": 2, "reason": "low_character_count"}],
    }

    app.dependency_overrides[get_current_user] = lambda: "u1"
    try:
        with patch("api.upload_pdf.load_and_embed_documents", new=AsyncMock(return_value=health_report)):
            client = TestClient(app)
            response = client.post(
                "/upload_pdf/",
                files={"files": ("notes.pdf", b"%PDF-1.4 fake", "application/pdf")},
                data={"subject": "Math"},
            )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json()["health_report"] == health_report
