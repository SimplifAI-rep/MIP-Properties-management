# SimplifAI — Property Asset Management

Web app for property managers to track owner and property money (ILS): enter receipts as they arrive, then verify them against bank and credit-card statements.

**Current status:** In use locally and in production (Vercel frontend, Render API with persistent SQLite). People sign in with an invited username and password. Staff also sign in as **Admin** for import, bank settings, alert rules, user invites, and database reset.

## How the app is used

1. An admin signs in, invites the first user from **Users**, and that person chooses a username and password.
2. An admin loads the **client list** and **management ledger** Excel files on Data Import (empty database on first run).
3. Day to day, receipts go in on **Transactions** (manual or file upload). Attaching a receipt on add/edit can fill fields after you confirm the local OCR result. Rows can be tagged as rental income, He/She paid, owner-paid, or paid with a card.
4. At period end, upload the **bank Excel** on Verification. If that statement includes a card settlement, upload the matching **card Excel** next.
5. Confirm suggested matches. For leftovers: create (with a real owner/property), merge, or ignore. Finish the period when the lists are clear and the gap is within tolerance.
6. Use **Alerts** and **Next cycle** for leftovers and deferred card charges. Use **Reports** to save an owner’s filters and export every matching transaction as CSV.

## Features

- **Verification** — bank statement as ground truth, optional card statement, period history, and a finishable gap
- **Transactions** — unified deposits and expenses, type/date/owner/property filters, inline edit, attachments, CSV export
- **Alerts** — missing deposits, incomplete imports, unmatched bank/card rows, unverified-for-more-than-a-month
- **Data Import** — ClientData Excel from the UI (no auto-seed on startup)
- **Reports** — same filters as Transactions, saved presets, CSV named after the owner
- **Credit cards** — last-4 and labels; cards also appear when a card statement is uploaded
- **AI querying** — natural-language questions (rule-based; optional OpenAI via `LLM_API_KEY`)
- **Feedback** — in-app form emailed via SMTP
- **Dark mode** — toggle in the sidebar

**Not in this product yet:** per-owner portals or separate books per user. Every signed-in user sees the same company data. Storage is SQLite (local file, or a Render disk in production).

## Pages

| Page | URL | Who | What you can do |
|------|-----|-----|-----------------|
| Sign in | `/login` | public | Username and password; forgot password |
| Dashboard | `/` | signed in | Period totals, deposit gaps, verification status, recent activity |
| Properties | `/properties` | signed in | Property list + detail, balances, jump to transactions |
| Owners | `/owners` | signed in | Owner list + detail, balances, jump to transactions |
| Transactions | `/transactions` | signed in | Deposits/expenses, filters, add/edit, attachments, CSV export |
| Verification | `/verification` | signed in | Upload bank then card Excel, match leftovers, finish the period |
| Next cycle | `/next-cycle` | signed in | Card charges waiting for the next statement |
| Credit cards | `/credit-cards` | signed in | Add, rename, or deactivate cards |
| Alerts | `/alerts` | signed in | Review and resolve alerts |
| Reports | `/reports` | signed in | Saved filter presets, owner transaction list, CSV export |
| Data import | `/data-import` | admin | Upload ClientData Excel; optional database reset |
| Bank settings | `/admin/bank-settings` | admin | Opening balance, last verification date, go-live cutover |
| Alert rules | `/admin/alert-rules` | admin | Low-balance thresholds (global and per property) |
| Users | `/admin/users` | admin | Invite people by email |
| AI Query | `/ai` | signed in | Natural-language questions |

The books stay closed until you sign in. Admin pages are hidden until you also sign in from **Admin**.

## Documentation

- **[docs/DEPLOY.md](docs/DEPLOY.md)** — Vercel frontend + Render API (persistent SQLite disk)

## Tech Stack

| Layer | Technology |
|-------|------------|
| Backend | Python 3.12+, FastAPI, SQLAlchemy |
| Database | SQLite (`simplifai.db` at project root by default) |
| Frontend | React, TypeScript, Vite, Tailwind CSS, TanStack Query, React Router |
| Auth | Invite-only user accounts; Admin password (`ADMIN_PASSWORD`) for staff tools |

## Project Structure

```
SimplifAI/
├── backend/          # FastAPI API
├── frontend/         # React web UI
├── data/             # Optional ClientData / seed fixtures
├── scripts/          # Dev startup + optional CLI import tools
├── docs/             # Deploy guide
├── storage/          # Uploaded files (local)
└── simplifai.db      # SQLite database (created on first run)
```

## Quick Start — One Command

**Prerequisites:** Python 3.12+, Node.js 18+, git

From the **project root**:

```powershell
# Windows
.\start.ps1

# macOS / Linux
chmod +x start.sh
./start.sh

# Or directly with Python
python scripts/start_dev.py
```

The script will:

1. Create `backend/.venv` and install Python dependencies (first run)
2. Run `npm install` in `frontend/` (first run)
3. Start the API on http://127.0.0.1:8000
4. Start the web UI on http://localhost:5173

The database starts **empty** (tables only). Load data via **Data Import** in the UI (admin).

Press **Ctrl+C** to stop both servers.

> **Note:** If ports 8000/5173 are busy, the script picks the next free port. Use the URLs printed in the terminal.

## Quick Start — Manual Steps

### 1. Start the API

```powershell
cd backend
.\.venv\Scripts\pip.exe install -r requirements.txt
.\.venv\Scripts\uvicorn.exe app.main:app --reload --host 127.0.0.1 --port 8000
```

API docs: http://127.0.0.1:8000/docs

### 2. Start the web UI

```powershell
cd frontend
npm install
npm run dev
```

Open: **http://localhost:5173**

## Troubleshooting

### Ports already in use

```powershell
.\stop.ps1
```

Or let `.\start.ps1` choose the next free port and open the URLs it prints.

Always stop with **Ctrl+C** in the terminal where `.\start.ps1` is running.

## Tests and utility scripts

```powershell
# Backend tests
cd backend
.\.venv\Scripts\python.exe -m pytest

# Frontend lint + production build
cd frontend
npm run lint
npm run build

# Inspect database contents (from project root)
backend\.venv\Scripts\python.exe scripts\inspect_database.py

# CLI ClientData import (UI import is preferred). Local SQLite only.
# --reset asks you to type yes, or pass --yes, before wiping the working database.
backend\.venv\Scripts\python.exe scripts\import_client_data.py --reset --yes
```

## Environment

Copy `.env.example` to `.env` at the project root.

- **Database:** leave `DATABASE_URL` unset to use `simplifai.db` at the project root (recommended). Relative SQLite URLs resolve from process cwd and can point at the wrong file.
- **Frontend API URL:** `frontend/.env` → `VITE_API_BASE_URL=http://localhost:8000/api/v1`
- **Admin:** `ADMIN_PASSWORD` (required to sign in as admin and to reset the database). Optional `ADMIN_TOKEN_SECRET` signs admin tokens separately; leave it unset to keep current login behavior.
- **AI:** optional `LLM_API_KEY` for AI Query and Import from file. Receipt attach OCR runs locally and does not need this key.
- **Receipt OCR:** the first receipt read downloads Hebrew/English OCR models (about 190 MB) into `storage/ocr-models`. Later reads reuse that cache.
- **Feedback email:** SMTP settings in `.env`
- **Secrets:** real passwords and API keys stay in `.env` or the host dashboard. Example files use placeholders only.
- **Client files:** keep Excel/PDF imports in `data/ClientData/` on disk. That folder is local and is not committed.

See [docs/DEPLOY.md](docs/DEPLOY.md) for production deploy notes (Vercel frontend + Render backend with **persistent SQLite disk**) and Render disk backup steps. Live data is on the Render disk, not in git.
