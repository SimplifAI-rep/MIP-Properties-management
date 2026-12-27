"""Turn local OCR / PDF text into suggested receipt fields."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation

from app.models.expense import EXPENSE_CATEGORIES

TOTAL_LABEL = re.compile(
    r'(?:סה["״\']?כ|לתשלום|סכום(?:\s*לתשלום)?|total(?:\s*due)?|amount(?:\s*due)?|grand\s*total)',
    re.IGNORECASE,
)
AMOUNT_TOKEN = re.compile(
    r"(?<!\d)(\d{1,3}(?:,\d{3})+(?:\.\d{1,2})?|\d+[.,]\d{1,2}|\d+)(?!\d)"
)
DATE_TOKEN = re.compile(r"\b(\d{4}-\d{2}-\d{2}|\d{1,2}[./-]\d{1,2}[./-]\d{2,4})\b")
INVOICE_LABELED = re.compile(
    r"(?:חשבונית(?:\s*מס(?:פר)?)?|קבלה(?:\s*מס(?:פר)?)?|"
    r"invoice(?:\s*(?:no\.?|number|#))?|receipt(?:\s*(?:no\.?|number|#))?|"
    r"אסמכתא)\s*[:#\-]?\s*([A-Za-z0-9][A-Za-z0-9\-\/]{1,30})",
    re.IGNORECASE,
)
INVOICE_TOKEN = re.compile(r"\b((?:INV|REC|INVOICE)[\-\/]?\d{2,})\b", re.IGNORECASE)
SKIP_VENDOR = re.compile(
    r'(?:סה["״\']?כ|total|תאריך|date|חשבונית|קבלה|invoice|receipt|'
    r'מע["״]?מ|vat|ח\.?\s*פ|ע\.?\s*מ|טל(?:פון)?|tel|phone|www\.|http)',
    re.IGNORECASE,
)

CATEGORY_KEYWORDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("utilities", ("חשמל", "מים", "גז", "ארנונה", "electric", "water bill", "utility")),
    ("insurance", ("ביטוח", "insurance")),
    ("tax", ("מס הכנסה", "ארנונה", "tax invoice")),
    ("management_fee", ("דמי ניהול", "management fee")),
    ("maintenance", ("תחזוקה", "שיפוץ", "אינסטל", "צבע", "maintenance", "repair", "paint")),
)

PAYMENT_KEYWORDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("cash", ("מזומן", "cash")),
    ("credit_card", ("אשראי", "כרטיס אשראי", "credit card", "visa", "mastercard", "ישראכרט")),
    ("bank_transfer", ("העברה בנקאית", "העברה", "bank transfer")),
    ("check", ("שיק", "צ'ק", "צ׳ק", "check", "cheque")),
    ("bank_direct_debit", ("הוראת קבע", "direct debit", "standing order")),
)

SOURCE_KEYWORDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("credit_card", ("אשראי", "כרטיס אשראי", "credit card", "visa", "mastercard")),
    ("standing_order", ("הוראת קבע", "standing order")),
)


@dataclass
class ReceiptFields:
    transaction_type: str = "expense"
    transaction_date: date | None = None
    amount: Decimal | None = None
    invoice_number: str | None = None
    notes: str | None = None
    vendor_name: str | None = None
    category: str | None = None
    source: str | None = None
    payment_method: str | None = None
    warnings: list[str] = field(default_factory=list)


def parse_receipt_text(
    text: str,
    *,
    transaction_type: str = "expense",
    auto_detect_type: bool = False,
) -> ReceiptFields:
    cleaned = _normalize(text)
    lines = [line.strip() for line in cleaned.splitlines() if line.strip()]
    resolved_type = transaction_type if transaction_type in {"deposit", "expense"} else "expense"
    if auto_detect_type:
        resolved_type = _detect_type(cleaned, resolved_type)

    fields = ReceiptFields(transaction_type=resolved_type)
    fields.amount = _extract_amount(cleaned)
    fields.transaction_date = _extract_date(cleaned)
    fields.invoice_number = _extract_invoice(cleaned)
    fields.vendor_name = _extract_vendor(lines)
    fields.payment_method = _match_keyword(cleaned, PAYMENT_KEYWORDS)
    fields.source = _match_keyword(cleaned, SOURCE_KEYWORDS)
    if resolved_type == "expense":
        fields.category = _extract_category(cleaned)
        fields.notes = _extract_notes(lines, fields.vendor_name)
    else:
        fields.notes = _extract_notes(lines, fields.vendor_name)
        fields.category = None
        fields.payment_method = None
    fields.warnings.append("Local OCR — verify all fields.")
    return fields


def _normalize(text: str) -> str:
    return (
        text.replace("״", '"')
        .replace("׳", "'")
        .replace("\u00a0", " ")
        .replace("₪", " ₪ ")
    )


def _detect_type(text: str, fallback: str) -> str:
    lowered = text.lower()
    if any(word in lowered for word in ("deposit", "rent", "הפקדה", "שכירות")):
        return "deposit"
    if any(word in lowered for word in ("invoice", "receipt", "bill", "חשבונית", "קבלה")):
        return "expense"
    return fallback


def _parse_amount(raw: str) -> Decimal | None:
    token = raw.strip()
    if not token:
        return None
    if "," in token and "." in token:
        if token.rfind(",") > token.rfind("."):
            token = token.replace(".", "").replace(",", ".")
        else:
            token = token.replace(",", "")
    elif "," in token:
        whole, _, frac = token.partition(",")
        token = f"{whole}.{frac}" if len(frac) == 2 else token.replace(",", "")
    try:
        amount = Decimal(token)
    except InvalidOperation:
        return None
    if amount <= 0:
        return None
    return amount.quantize(Decimal("0.01"))


def _extract_amount(text: str) -> Decimal | None:
    labeled: list[Decimal] = []
    for match in TOTAL_LABEL.finditer(text):
        window = text[match.end() : match.end() + 40]
        amount_match = AMOUNT_TOKEN.search(window)
        if amount_match:
            parsed = _parse_amount(amount_match.group(1))
            if parsed is not None:
                labeled.append(parsed)
    if labeled:
        return labeled[-1]

    shekel: list[Decimal] = []
    for match in re.finditer(r"₪\s*" + AMOUNT_TOKEN.pattern + r"|" + AMOUNT_TOKEN.pattern + r"\s*₪", text):
        token = next((group for group in match.groups() if group), None)
        parsed = _parse_amount(token or "")
        if parsed is not None:
            shekel.append(parsed)
    if shekel:
        return shekel[-1]
    return None


def _parse_date(raw: str) -> date | None:
    text = raw.strip()
    try:
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
            year, month, day = (int(part) for part in text.split("-"))
            return date(year, month, day)
        parts = re.split(r"[./-]", text)
        if len(parts) != 3:
            return None
        day, month, year = (int(part) for part in parts)
        if year < 100:
            year += 2000
        if year < 2000:
            return None
        return date(year, month, day)
    except ValueError:
        return None


def _extract_date(text: str) -> date | None:
    labeled = re.search(
        r"(?:תאריך|date)\s*[:\-]?\s*" + DATE_TOKEN.pattern,
        text,
        re.IGNORECASE,
    )
    if labeled:
        parsed = _parse_date(labeled.group(1))
        if parsed:
            return parsed
    for match in DATE_TOKEN.finditer(text):
        parsed = _parse_date(match.group(1))
        if parsed:
            return parsed
    return None


def _extract_invoice(text: str) -> str | None:
    labeled = INVOICE_LABELED.search(text)
    if labeled:
        return labeled.group(1)
    token = INVOICE_TOKEN.search(text)
    if token:
        return token.group(1)
    return None


def _extract_vendor(lines: list[str]) -> str | None:
    for line in lines[:8]:
        if SKIP_VENDOR.search(line):
            continue
        if DATE_TOKEN.search(line) or AMOUNT_TOKEN.fullmatch(line.replace("₪", "").strip()):
            continue
        letters = sum(ch.isalpha() or ("\u0590" <= ch <= "\u05FF") for ch in line)
        if letters < 2:
            continue
        if len(line) > 80:
            continue
        return line
    return None


def _extract_category(text: str) -> str | None:
    lowered = text.lower()
    for category, keywords in CATEGORY_KEYWORDS:
        if category not in EXPENSE_CATEGORIES:
            continue
        if any(keyword.lower() in lowered for keyword in keywords):
            return category
    return None


def _match_keyword(text: str, pairs: tuple[tuple[str, tuple[str, ...]], ...]) -> str | None:
    lowered = text.lower()
    for value, keywords in pairs:
        if any(keyword.lower() in lowered for keyword in keywords):
            return value
    return None


def _extract_notes(lines: list[str], vendor_name: str | None) -> str | None:
    for line in lines:
        if vendor_name and line == vendor_name:
            continue
        if SKIP_VENDOR.search(line) or TOTAL_LABEL.search(line):
            continue
        if DATE_TOKEN.search(line):
            continue
        letters = sum(ch.isalpha() or ("\u0590" <= ch <= "\u05FF") for ch in line)
        if letters < 3:
            continue
        if len(line) > 120:
            continue
        return line[:240]
    return None
