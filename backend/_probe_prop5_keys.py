import re
from collections import Counter
from decimal import Decimal
from pathlib import Path

from openpyxl import load_workbook
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.models.expense import Expense
from app.models.property import Property
from app.services.client_import import (
    _mgmt_import_key,
    _parse_amount,
    _parse_date,
    normalize_prop_key,
)
from app.services.client_import_verify import _detect_header

path = Path(r"c:\Users\Administrator\Desktop\SimplifAI\data\ClientData\New Management sheet (2).xlsx")
wb = load_workbook(path, read_only=True, data_only=True)

excel_rows: list[dict] = []
skip_sheets = {
    "dashboard",
    "prop id",
    "clients",
    "convert clients",
    "expenses",
    "bills",
    "oldbuffer",
}

for sn in wb.sheetnames:
    if sn.strip().lower() in skip_sheets:
        continue
    sheet_slug = re.sub(r"[^A-Za-z0-9]+", "", sn).lower() or "sheet"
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
        section = (section or "other")[:40]
        date_key = tx_date.isoformat() if tx_date else "nodate"
        key = _mgmt_import_key(
            sheet_slug=sheet_slug,
            kind="expense",
            date_key=date_key,
            amount=amount,
            prop_id=pid,
            row_number=row_number,
            section=section,
        )
        excel_rows.append(
            {
                "key": key,
                "amount": amount,
                "sheet": sn,
                "row": row_number,
                "date": tx_date,
                "section": section,
                "notes": col("notes"),
            }
        )

wb.close()
print("excel amount rows", len(excel_rows), "sum", sum((r["amount"] for r in excel_rows), Decimal(0)))
print("excel undated", sum(1 for r in excel_rows if r["date"] is None))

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
db_by_key = Counter(e.import_key for e in exps if e.import_key)
excel_by_key = Counter(r["key"] for r in excel_rows)

missing = excel_by_key - db_by_key
extra = db_by_key - excel_by_key
print("missing multiplicity", sum(missing.values()), "unique", len(missing))
print("extra multiplicity", sum(extra.values()), "unique", len(extra))

miss_amt = Decimal("0")
print("\nMissing excel amount rows:")
seen = set()
for r in excel_rows:
    if missing.get(r["key"], 0) <= 0 or r["key"] in seen:
        continue
    seen.add(r["key"])
    miss_amt += r["amount"] * missing[r["key"]]
    print(
        f"  {r['sheet']} R{r['row']} date={r['date']} amt={r['amount']} "
        f"section={r['section']!r} notes={r['notes']!r}"
    )
print("missing amt", miss_amt)

# Exact key match sum in DB for mgmt expense keys
matched_sum = Decimal("0")
for e in exps:
    if e.import_key and e.import_key in excel_by_key:
        matched_sum += e.amount
print("\nDB float expenses whose key is in excel set:", matched_sum, "count", sum(1 for e in exps if e.import_key in excel_by_key))
print("DB float total", sum((e.amount for e in exps), Decimal(0)))

# Show extras that aren't excel keys
print("\nExtra DB rows (not in excel key set), first 40:")
n = 0
extra_amt = Decimal("0")
for e in sorted(exps, key=lambda x: (x.transaction_date or "", str(x.amount))):
    if e.import_key and extra.get(e.import_key, 0) > 0:
        n += 1
        extra_amt += e.amount
        if n <= 40:
            print(
                f"  amt={e.amount} date={e.transaction_date} src={e.source} "
                f"cat={e.category!r} notes={e.notes!r} key={(e.import_key or '')[:110]}"
            )
print("extra n/amt", n, extra_amt)
