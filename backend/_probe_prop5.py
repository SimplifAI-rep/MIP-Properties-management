from collections import defaultdict
from decimal import Decimal
from pathlib import Path

from openpyxl import load_workbook
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.models.deposit import Deposit
from app.models.expense import Expense
from app.models.property import Property
from app.services.client_import import _parse_amount, normalize_prop_key
from app.services.client_import_verify import _detect_header

path = Path(r"c:\Users\Administrator\Desktop\SimplifAI\data\ClientData\New Management sheet (2).xlsx")
wb = load_workbook(path, read_only=True, data_only=True)

all5: dict[str, Decimal] = defaultdict(lambda: Decimal("0"))
counts: dict[str, int] = defaultdict(int)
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
    ws = wb[sn]
    header = None
    for row in ws.iter_rows(values_only=True):
        vals = list(row)
        if header is None:
            h = _detect_header(vals)
            if h:
                header = h
            continue

        def col(name: str):
            idx = header.get(name)
            return vals[idx] if idx is not None and idx < len(vals) else None

        prop_raw = col("prop_id")
        pid = normalize_prop_key(prop_raw) if prop_raw is not None else normalize_prop_key(sn)
        if pid != "5":
            continue
        amount = _parse_amount(col("amount"), signed=True)
        inflow = _parse_amount(col("inflow"), signed=False)
        he = _parse_amount(col("he_she_paid"), signed=False)
        if amount is not None:
            all5["amount"] += amount
            counts["amount"] += 1
        if inflow is not None:
            all5["inflow"] += inflow
            counts["inflow"] += 1
        if he is not None:
            all5["he"] += he
            counts["he"] += 1

print("excel prop5 from ledgers", dict(all5), dict(counts))
wb.close()

engine = create_engine("sqlite:///c:/Users/Administrator/Desktop/SimplifAI/simplifai.db")
db = sessionmaker(bind=engine)()
prop = db.scalars(select(Property).where(Property.client_prop_id == "5")).first()
print("prop", prop.id if prop else None)
if prop:
    deps = list(db.scalars(select(Deposit).where(Deposit.property_id == prop.id)).all())
    exps = list(db.scalars(select(Expense).where(Expense.property_id == prop.id)).all())
    float_dep = sum((d.amount for d in deps if not d.is_rental_income), Decimal(0))
    rental = sum((d.amount for d in deps if d.is_rental_income), Decimal(0))
    float_exp = sum(
        (e.amount for e in exps if not e.paid_by_resident and not e.paid_by_owner),
        Decimal(0),
    )
    he_exp = sum((e.amount for e in exps if e.paid_by_resident), Decimal(0))
    owner_exp = sum((e.amount for e in exps if e.paid_by_owner), Decimal(0))
    print(
        "db float_in",
        float_dep,
        "rental",
        rental,
        "n_dep",
        len(deps),
        "n_float_dep",
        sum(1 for d in deps if not d.is_rental_income),
    )
    print(
        "db float_exp",
        float_exp,
        "he",
        he_exp,
        "owner",
        owner_exp,
        "n_exp",
        len(exps),
        "n_float_exp",
        sum(1 for e in exps if not e.paid_by_resident and not e.paid_by_owner),
    )
    negs = [e for e in exps if e.amount < 0]
    print(
        "neg expenses",
        [(str(e.amount), str(e.transaction_date), e.notes, e.paid_by_resident) for e in negs[:10]],
        "count",
        len(negs),
    )
    # source breakdown
    by_src: dict[str, Decimal] = defaultdict(lambda: Decimal("0"))
    for e in exps:
        if e.paid_by_resident or e.paid_by_owner:
            continue
        by_src[e.source or "?"] += e.amount
    print("float exp by source", dict(by_src))
