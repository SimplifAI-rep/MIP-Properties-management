"""Read a receipt image or PDF and return suggested transaction fields.

This does not store a file or create a transaction. Receipt OCR runs locally.
"""

from __future__ import annotations

import logging
import re
from io import BytesIO

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models.bank_account import BankAccount
from app.models.property import Property
from app.schemas import ReceiptOcrResponse
from app.services.document_import import AnalyzeContext, DocumentImportService
from app.services.document_storage import validate_upload
from app.services.local_ocr import LocalOcrUnavailable, read_image_text
from app.services.receipt_fields import parse_receipt_text

logger = logging.getLogger(__name__)

SCANNED_PDF_TEXT_MIN = 40
MIN_OCR_TEXT = 8


def render_pdf_pages(content: bytes, *, max_pages: int = 2) -> list[tuple[bytes, str]]:
    try:
        import pypdfium2 as pdfium
    except ImportError:
        logger.warning("pypdfium2 not installed — scanned PDF OCR unavailable")
        return []

    pages: list[tuple[bytes, str]] = []
    pdf = pdfium.PdfDocument(content)
    try:
        for index in range(min(len(pdf), max_pages)):
            page = pdf[index]
            bitmap = page.render(scale=2)
            image = bitmap.to_pil()
            buffer = BytesIO()
            image.save(buffer, format="PNG")
            pages.append((buffer.getvalue(), "image/png"))
    finally:
        pdf.close()
    return pages


def _manual(message: str) -> ReceiptOcrResponse:
    return ReceiptOcrResponse(parser="manual", message=message)


def _standalone_token(token: str, text: str) -> bool:
    cleaned = (token or "").strip()
    if not cleaned:
        return False
    pattern = r"(?<![A-Za-z0-9./-])" + re.escape(cleaned) + r"(?![A-Za-z0-9./-])"
    return re.search(pattern, text, re.IGNORECASE) is not None


def _phrase_in_text(phrase: str, text: str, *, min_len: int = 6) -> bool:
    cleaned = (phrase or "").strip()
    if len(cleaned) < min_len:
        return False
    return cleaned.lower() in text.lower()


def _match_property(db: Session, text: str, ctx: AnalyzeContext):
    service = DocumentImportService(db)
    hints = {
        "account_number": None,
        "client_prop_id": None,
        "property_name": None,
        "owner_name": None,
        "address": None,
    }
    for account in db.scalars(select(BankAccount)).all():
        if account.account_number and _standalone_token(account.account_number, text):
            hints["account_number"] = account.account_number
            break
    for prop in db.scalars(select(Property).options(joinedload(Property.owner))).unique().all():
        if prop.client_prop_id and _standalone_token(prop.client_prop_id, text):
            hints["client_prop_id"] = prop.client_prop_id
        if prop.name and _phrase_in_text(prop.name, text):
            hints["property_name"] = prop.name
        if prop.owner and prop.owner.name and _phrase_in_text(prop.owner.name, text):
            hints["owner_name"] = prop.owner.name
        if prop.address:
            street = prop.address.split(",")[0]
            if _phrase_in_text(street, text, min_len=8):
                hints["address"] = prop.address
    return service._resolve_property_match(hints, ctx)


def _response_from_text(
    db: Session,
    *,
    text: str,
    parser: str,
    ctx: AnalyzeContext,
    transaction_type: str | None,
) -> ReceiptOcrResponse:
    if len(text.strip()) < MIN_OCR_TEXT:
        return _manual("Could not read this receipt. Fill in the fields manually.")

    fields = parse_receipt_text(
        text,
        transaction_type=ctx.transaction_type,
        auto_detect_type=transaction_type in {None, "auto"},
    )
    matched = _match_property(db, text, ctx)
    confident = matched is not None and matched.confidence in {"high", "medium"}
    return ReceiptOcrResponse(
        parser=parser,
        message=None,
        transaction_type=fields.transaction_type,  # type: ignore[arg-type]
        transaction_date=fields.transaction_date,
        amount=fields.amount,
        invoice_number=fields.invoice_number,
        notes=fields.notes,
        vendor_name=fields.vendor_name,
        category=fields.category,
        source=fields.source,
        payment_method=fields.payment_method,
        property_id=matched.property_id if confident else None,
        owner_id=matched.owner_id if confident else None,
        property_name=matched.property_name if confident else None,
        owner_name=matched.owner_name if confident else None,
        match_confidence=matched.confidence if matched else "none",
        warnings=fields.warnings,
    )


def ocr_receipt(
    db: Session,
    *,
    filename: str,
    content: bytes,
    content_type: str | None,
    transaction_type: str | None,
) -> ReceiptOcrResponse:
    mime_type = validate_upload(filename, content, content_type)
    suffix = (filename.rsplit(".", 1)[-1] if "." in filename else "").lower()
    if suffix not in {"pdf", "png", "jpg", "jpeg", "webp"}:
        raise ValueError("OCR supports PDF and image receipts only.")

    resolved_type = transaction_type if transaction_type in {"deposit", "expense"} else "expense"
    ctx = AnalyzeContext(
        property_id=None,
        owner_id=None,
        transaction_type=resolved_type,  # type: ignore[arg-type]
        filename=filename,
        mime_type=mime_type,
        auto_detect_type=transaction_type in {None, "auto"},
    )
    service = DocumentImportService(db)

    try:
        if mime_type.startswith("image/"):
            text = read_image_text(content)
            parser = "local_ocr"
        else:
            pdf_text = service._extract_pdf_text(content)
            if len(pdf_text.strip()) < SCANNED_PDF_TEXT_MIN:
                pages = render_pdf_pages(content)
                if not pages:
                    return _manual("Could not read this scanned PDF. Fill in the fields manually.")
                text = "\n".join(read_image_text(page_bytes) for page_bytes, _mime in pages)
                parser = "local_scan"
            else:
                text = pdf_text
                parser = "pdf_text"
    except LocalOcrUnavailable as exc:
        logger.warning("Local OCR unavailable: %s", exc)
        return _manual("Local OCR is unavailable. Fill in the fields manually.")
    except Exception as exc:  # noqa: BLE001
        logger.exception("Receipt OCR failed")
        return _manual(f"Could not read this receipt: {exc}")

    return _response_from_text(
        db,
        text=text,
        parser=parser,
        ctx=ctx,
        transaction_type=transaction_type,
    )
