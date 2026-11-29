from collections import Counter
from decimal import Decimal
from pathlib import Path
import re

from openpyxl import load_workbook
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.models.expense import Expense
from app.models.property import Property
from app.services.client_import import _parse_amount, _parse_date, normalize_prop_key
from app.services.client_import_verify import _detect_header

path = Path(r"c:\Users\Administrator\Desktop\SimplifAI\data\ClientData\New Management sheet (2).xlsx")
wb = load_workbook(path, read_only=True, data_only=True)

skip_sheets = {
    "dashboard",
    "prop id",
    "clients",
    "convert clients",
    "expenses",
    "bills",
    "oldbuffer",
}


def content_key(date, amount, section: str) -> str:
    d = date.isoformat() if date else "nodate"
    sec = (section or "")[:60]
    return f"{d}|{amount}|{sec}"


excel: list[tuple[str, Decimal, dict]] = []
for sn in wb.sheetnames:
    if sn.strip().lower() in skip_sheets:
        continue
    ws = wb[sn]
    header = None
    for row_number, row in enumerate(ws.iter_rows(values_only=True), 1):
        vals = list(row)
        if header is None:
            h = _detect_header(vals)
            if h:
                header = h
            continue
        if not any(v is not None and str(v).strip() for v in vals):
            continue

        def col(name: str):
            idx = header.get(name)
            return vals[idx] if idx is not None and idx < len(vals) else None

        prop_raw = col("prop_id")
        pid = normalize_prop_key(prop_raw) if prop_raw is not None else normalize_prop_key(sn)
        if pid != "5":
            continue
        amount = _parse_amount(col("amount"), signed=True)
        if amount is None:
            continue
        tx_date = _parse_date(col("date"))
        section_raw = col("section") if col("section") is not None else col("type")
        section = str(section_raw).strip() if section_raw is not None else ""
        # Normalize newlines like DB category may expand
        section_norm = re.sub(r"\s+", " ", section).strip()
        ck = content_key(tx_date, amount, section_norm[:40])
        excel.append(
            (
                ck,
                amount,
                {"sheet": sn, "row": row_number, "date": tx_date, "section": section_norm, "notes": col("notes")},
            )
        )
wb.close()

engine = create_engine("sqlite:///c:/Users/Administrator/Desktop/SimplifAI/simplifai.db")
db = sessionmaker(bind=engine)()
prop = db.scalars(select(Property).where(Property.client_prop_id == "5")).first()
exps = list(
    db.scalars(
        select(Expense).where(
            Expense.property_id == prop.id,
            Expense.paid_by_resident.is_(False),
            Expense.paid_by_owner.is_(False),
        )
    ).all()
)

db_items: list[tuple[str, Decimal, Expense]] = []
for e in exps:
    sec = re.sub(r"\s+", " ", (e.category or "")).strip()
    ck = content_key(e.transaction_date, e.amount.quantize(Decimal("0.01")), sec[:40])
    db_items.append((ck, e.amount.quantize(Decimal("0.01")), e))

excel_c = Counter(k for k, _, _ in excel)
db_c = Counter(k for k, _, _ in db_items)
missing = excel_c - db_c
extra = db_c - excel_c

print("excel", len(excel), sum(a for _, a, _ in excel))
print("db", len(db_items), sum(a for _, a, _ in db_items))
print("missing unique", len(missing), "mult", sum(missing.values()))
print("extra unique", len(extra), "mult", sum(extra.values()))

print("\nONLY IN EXCEL:")
miss_sum = Decimal("0")
for k, _, meta in excel:
    if missing.get(k, 0) <= 0:
        continue
    # consume
    missing[k] -= 1
    miss_sum += meta and Decimal("0")  # placeholder
for k, cnt in (excel_c - db_c).items():
    # find one meta
    meta = next(m for kk, a, m in excel if kk == k)
    amt = next(a for kk, a, m in excel if kk == k)
    miss_sum += amt * cnt
    print(f"  x{cnt} {meta['date']} {amt} {meta['section']!r} notes={meta['notes']!r} ({meta['sheet']} R{meta['row']})")
print("only-excel amt", miss_sum)

print("\nONLY IN DB:")
extra_sum = Decimal("0")
for k, cnt in (db_c - excel_c).items():
    e = next(ex for kk, a, ex in db_items if kk == k)
    amt = e.amount.quantize(Decimal("0.01"))
    extra_sum += amt * cnt
    print(f"  x{cnt} {e.transaction_date} {amt} {(e.category or '')[:60]!r} notes={e.notes!r}")
print("only-db amt", extra_sum)
print("net (excel-only - db-only) should ~ excel_sum - db_sum:", miss_sum - extra_sum)
