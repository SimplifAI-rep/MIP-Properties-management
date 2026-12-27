from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.deps import get_db
from app.core.database import Base
from app.main import app
from app.models.expense import Expense
from app.models.uploaded_document import UploadedDocument
from app.services.receipt_fields import parse_receipt_text

PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\x0f\x00"
    b"\x00\x01\x01\x00\x05\x18\xd8N\x00\x00\x00\x00IEND\xaeB`\x82"
)

RECEIPT_TEXT = """חנות הצבע של דני
חשבונית מס INV-77
תאריך 04/03/2026
צבע לבן 45.00
מברשת 37.50
סה"כ 82.50 ₪
שולם במזומן
"""


@pytest.fixture
def db():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    yield session
    session.close()


@pytest.fixture
def client(db):
    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def test_parse_receipt_text_reads_hebrew_fields():
    fields = parse_receipt_text(RECEIPT_TEXT, transaction_type="expense")
    assert fields.vendor_name == "חנות הצבע של דני"
    assert fields.invoice_number == "INV-77"
    assert fields.transaction_date.isoformat() == "2026-03-04"
    assert str(fields.amount) == "82.50"
    assert fields.payment_method == "cash"
    assert fields.category == "maintenance"


def test_ocr_receipt_does_not_match_property_id_inside_a_date(client, db):
    from datetime import date
    from decimal import Decimal
    from uuid import uuid4

    from app.models.owner import Owner
    from app.models.property import Property

    owner = Owner(id=uuid4(), name="Past Clients")
    db.add(owner)
    db.flush()
    db.add(
        Property(
            id=uuid4(),
            owner_id=owner.id,
            client_prop_id="3",
            name="Property 3 (from ledger)",
            address="Somewhere 3",
        )
    )
    db.commit()
    with patch("app.services.receipt_ocr.read_image_text", return_value=RECEIPT_TEXT):
        response = client.post(
            "/api/v1/uploads/ocr-receipt",
            files={"file": ("receipt.png", PNG, "image/png")},
            data={"transaction_type": "expense"},
        )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["property_id"] is None
    assert body["match_confidence"] in {None, "none"}
    assert date.fromisoformat(body["transaction_date"]) == date(2026, 3, 4)
    assert Decimal(str(body["amount"])) == Decimal("82.50")


def test_ocr_receipt_maps_fields_and_creates_nothing(client, db):
    with patch("app.services.receipt_ocr.read_image_text", return_value=RECEIPT_TEXT):
        response = client.post(
            "/api/v1/uploads/ocr-receipt",
            files={"file": ("receipt.png", PNG, "image/png")},
            data={"transaction_type": "expense"},
        )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["parser"] == "local_ocr"
    assert body["invoice_number"] == "INV-77"
    assert body["vendor_name"] == "חנות הצבע של דני"
    assert body["amount"] == "82.50" or float(body["amount"]) == 82.5
    assert body["payment_method"] == "cash"
    assert db.scalar(select(func.count()).select_from(Expense)) == 0
    assert db.scalar(select(func.count()).select_from(UploadedDocument)) == 0


def test_ocr_receipt_works_without_llm_key(client, monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "")
    from app.core.config import get_settings

    get_settings.cache_clear()
    with patch("app.services.receipt_ocr.read_image_text", return_value=RECEIPT_TEXT):
        response = client.post(
            "/api/v1/uploads/ocr-receipt",
            files={"file": ("receipt.png", PNG, "image/png")},
        )
    assert response.status_code == 200
    body = response.json()
    assert body["parser"] == "local_ocr"
    assert "LLM_API_KEY" not in (body["message"] or "")
    assert body["invoice_number"] == "INV-77"
    get_settings.cache_clear()


def test_ocr_receipt_unavailable_engine(client):
    from app.services.local_ocr import LocalOcrUnavailable

    with patch(
        "app.services.receipt_ocr.read_image_text",
        side_effect=LocalOcrUnavailable("missing"),
    ):
        response = client.post(
            "/api/v1/uploads/ocr-receipt",
            files={"file": ("receipt.png", PNG, "image/png")},
        )
    assert response.status_code == 200
    assert response.json()["parser"] == "manual"
    assert "manually" in (response.json()["message"] or "").lower()


def test_ocr_text_pdf_skips_image_ocr(client):
    pdf = b"%PDF-1.4 text"
    with (
        patch("app.services.receipt_ocr.validate_upload", return_value="application/pdf"),
        patch(
            "app.services.document_import.DocumentImportService._extract_pdf_text",
            return_value=RECEIPT_TEXT,
        ),
        patch("app.services.receipt_ocr.read_image_text") as read_image,
    ):
        response = client.post(
            "/api/v1/uploads/ocr-receipt",
            files={"file": ("receipt.pdf", pdf, "application/pdf")},
            data={"transaction_type": "expense"},
        )
    assert response.status_code == 200, response.text
    assert response.json()["parser"] == "pdf_text"
    assert response.json()["invoice_number"] == "INV-77"
    read_image.assert_not_called()


def test_ocr_scanned_pdf_uses_page_images(client):
    pdf = b"%PDF-1.4 scanned"
    with (
        patch("app.services.receipt_ocr.validate_upload", return_value="application/pdf"),
        patch("app.services.document_import.DocumentImportService._extract_pdf_text", return_value=""),
        patch("app.services.receipt_ocr.render_pdf_pages", return_value=[(PNG, "image/png")]),
        patch("app.services.receipt_ocr.read_image_text", return_value=RECEIPT_TEXT) as read_image,
    ):
        response = client.post(
            "/api/v1/uploads/ocr-receipt",
            files={"file": ("scan.pdf", pdf, "application/pdf")},
            data={"transaction_type": "expense"},
        )
    assert response.status_code == 200, response.text
    assert response.json()["parser"] == "local_scan"
    assert response.json()["invoice_number"] == "INV-77"
    read_image.assert_called_once()


@pytest.mark.real_auth
def test_ocr_receipt_requires_sign_in(client):
    response = client.post(
        "/api/v1/uploads/ocr-receipt",
        files={"file": ("receipt.png", PNG, "image/png")},
    )
    assert response.status_code == 401
