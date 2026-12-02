# Temporary backlog — signed ledger amounts (2026-12-02)

Working notes from Stu Silver / He-She investigation. Fix items as we go; delete this file when cleared.

## Fixed / in progress

- [x] **Amount column** already imports with `signed=True` (refunds like −108).
- [x] **He/She paid** — now `signed=True` on import; `repair_signed_management_amounts` rewrites existing DB rows + import_keys (local repair: 41 rows; Silver He/She now 86,911.89).
- [x] **nearly_cc / other / owner_paid / mip / cash / inflow / rental_income** — all management ledger money columns now signed on import; covered by the same repair pass.
- [x] **Live/prod repair path** — `POST /api/v1/imports/client-data/repair-signed-amounts` (management xlsx only). Local `simplifai.db` already repaired (41 rows). Full data import also runs repair before importing.

## UI

- [x] **Double-minus refund display** (`−` + `formatCurrency(-n)` → `--₪…`) — show `+` absolute + **Refund** badge; no re-upload.

## Open — do not confuse with He/She

- [ ] **Stu Silver “TOTAL AMOUNT” 49,602.25 vs app 49,985.25**  
  Dashboard / `SUM(F:F)` / app company-float Amount = **49,985.25**, balance **571.15**.  
  Sheet columns `Total Amount` / `Balance` use **`SUBTOTAL(9, …)`**, which **ignores filtered-out rows**. Client likely has an AutoFilter active on `Silver ex`. Confirm with client: clear filters → SUBTOTAL should approach 49,985.25; or compare to Dashboard row `618/619/801`, not the filtered SUBTOTAL footer.
- [ ] **He/She is excluded from Owners/Properties/Dashboard company float** — so He/She sign bugs do **not** move the 571.15 owner balance. Client “balance wrong” may still be filtered SUBTOTAL confusion, not He/She.
- [ ] **H003/H111 combined rows** land on BUFFER when H3 and H111 are different owners — Dashboard sheet total still matches; Properties page shows a split (documented earlier).
- [ ] **Indentation corruption** briefly appeared in `client_import.py` (`_parse_date` / `normalize_prop_key`); restored from git. Watch for editor/line-ending damage on that file.

## Repair approach (backwards compatible)

1. Import: parse all management expense/deposit money columns as **signed**.
2. One-shot **repair** over existing DB rows matched by `import_key` (`mgmt:{sheet}:{kind}:…:r{row}`): flip amount + rewrite `import_key` to the signed form so later imports stay idempotent (no duplicate ± rows).
3. Run repair at the start of management import and/or via a small script against `data/ClientData` — **no full wipe/re-upload required**.
