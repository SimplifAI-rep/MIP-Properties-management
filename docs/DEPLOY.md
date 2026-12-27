# Deployment Guide

Deploy **frontend on Vercel** and **backend on Render**. The API cannot run on Vercel as-is (FastAPI + SQLite).

## 1. Backend — Render (persistent SQLite)

Production uses **SQLite on a Render persistent disk** so data and uploads survive redeploys. Disks require a **paid** web service plan (Starter or higher). Free-tier filesystem is ephemeral and will lose data.

### A. One-time: upgrade + disk (dashboard)

Do this **before** pointing env vars at `/var/data` if the service is still on Free.

1. Open the `simplifai-api` web service on [render.com](https://render.com)
2. Change instance type to **Starter** (or higher)
3. **Disks** → **Add disk**:
   - Mount path: `/var/data`
   - Size: **1 GB** (enough for demo ClientData + uploads)
4. **Environment** → set/update:

| Variable | Value |
|----------|--------|
| `DATABASE_URL` | `sqlite:////var/data/simplifai.db` (four slashes after `sqlite:`) |
| `STORAGE_DIR` | `/var/data/storage` |
| `CORS_ORIGINS` | `http://localhost:5173,https://your-app.vercel.app` |
| `CORS_ORIGIN_REGEX` | `https://.*\.vercel\.app` |
| `LLM_API_KEY` | (optional) your OpenAI key for AI Query and Import from file. Receipt attach OCR is local and does not need this key |
| `ADMIN_PASSWORD` | (required for admin login / DB reset / user invites) a strong password |
| `ADMIN_TOKEN_SECRET` | leave unset for current token signing. Set later if you want a separate HMAC secret; changing it logs admins out |
| `APP_PUBLIC_URL` | the live Vercel URL, used in invite and password-reset emails |
| `SMTP_HOST` / `SMTP_USERNAME` / `SMTP_PASSWORD` / `SMTP_FROM_EMAIL` | required to send invites and reset links |
| `ENABLE_API_DOCS` | leave unset (docs stay on, same as today). Set `false` later if you want `/docs` hidden |
| `DEBUG_ERRORS` | leave unset (current error text stays). Set `false` later to hide unexpected internals |

Automatic error-report emails redact amounts, emails, card last4, file paths, and URL query strings. Manual Feedback messages stay as the client typed them.

5. Save → wait for redeploy → open `https://YOUR-SERVICE.onrender.com/api/v1/health` → `{"status":"ok"}`
6. In the Vercel app: **Data Import** with ClientData Excel files (use admin login if you reset). The disk DB starts empty after first attach.

If you use **Blueprint** (`render.yaml` at repo root): it already sets `plan: starter`, the `/var/data` disk, and the env defaults above. Sync/apply the blueprint, then still set `ADMIN_PASSWORD` / your real `CORS_ORIGINS` in the dashboard (`sync: false` secrets). Set `LLM_API_KEY` only if you want OpenAI for AI Query or Import from file.

### B. Manual service settings (reference)

| Setting | Value |
|---------|--------|
| Root Directory | `backend` |
| Runtime | Python 3 |
| Build Command | `pip install -r requirements.txt` |
| Start Command | `uvicorn app.main:app --host 0.0.0.0 --port $PORT` |
| Health Check Path | `/api/v1/health` |
| Plan | Starter+ |
| Disk mount | `/var/data` |

### Notes

- Only files under `/var/data` persist. Do **not** leave `DATABASE_URL` / `STORAGE_DIR` on the default project paths.
- Receipt attach OCR runs on the API server. The first receipt read downloads about 190 MB of Hebrew/English models into `STORAGE_DIR/ocr-models` (`/var/data/storage/ocr-models` in production) and reuses that cache after later deploys.
- A service with a disk is **single-instance**; zero-downtime rolling deploys are disabled (brief downtime on each deploy is expected).
- After attaching a new disk, **re-import** ClientData — previous ephemeral DB is not copied automatically.
- Do **not** run `scripts/import_client_data.py`, seed scripts, or other local CLI rebuild tools on Render. Those tools are local-only and refuse `/var/data`. Use Data Import in the web UI.
- Smoke test: Manual Deploy on Render → Dashboard / Transactions data still present.

### C. Backups (do this in a quiet window)

Live data lives on the Render disk, not in git. ClientData files in the repo are not a backup of production.

**What to keep**

- Database: `/var/data/simplifai.db`
- Uploaded files: `/var/data/storage`

**Render disk snapshots**

Render takes an automatic disk snapshot about once a day and keeps snapshots for 7 days. That is a last-resort whole-disk copy. Do **not** restore a snapshot to recover the SQLite database. Render warns that restoring a custom database disk can bring SQLite back in a corrupted state. Also, a snapshot restore replaces the whole disk, including later uploads.

**Make a SQLite backup**

Do this when the client is not using the app. Do not migrate or replace the live database while they are working.

1. Open the `simplifai-api` **Shell** in the Render dashboard.
2. Create a consistent SQLite copy (this is safer than copying the live `.db` file while the app is writing):

```bash
python - <<'PY'
import sqlite3
src = sqlite3.connect("/var/data/simplifai.db")
dst = sqlite3.connect("/tmp/simplifai-backup.db")
src.backup(dst)
dst.close()
src.close()
print("wrote /tmp/simplifai-backup.db")
PY
```

3. Pack uploaded files:

```bash
tar -czf /tmp/storage-backup.tgz -C /var/data storage
```

4. Download both files off Render. From the same Shell, Magic-Wormhole is already available on Render native runtimes:

```bash
wormhole send /tmp/simplifai-backup.db
wormhole send /tmp/storage-backup.tgz
```

On your computer, install Magic-Wormhole if needed, then run `wormhole receive` and enter the code. Keep the downloaded files somewhere private. They contain client financial data.

5. After a backup, open the local copy only on a spare machine or local test folder. Do not point the live service at a backup file unless you are restoring on purpose.

**Restore**

1. Stop client use. Prefer a quiet window.
2. Put the backed-up `simplifai.db` at `/var/data/simplifai.db` and the unpacked `storage/` folder at `/var/data/storage`.
3. Restart the Render service.
4. Check health, then Dashboard / Transactions.

Do this backup before a reset import, a disk change, or any later production deploy that could affect `/var/data`.

## 2. Frontend — Vercel

1. Go to [vercel.com](https://vercel.com) → **Add New Project**
2. Import the same GitHub repo
3. Configure:

| Setting | Value |
|---------|--------|
| Root Directory | `frontend` |
| Framework Preset | Vite |
| Build Command | `npm run build` |
| Output Directory | `dist` |

4. **Environment variable**:

```
VITE_API_BASE_URL = https://YOUR-RENDER-SERVICE.onrender.com/api/v1
```

5. Deploy from the `frontend` directory (or with Root Directory = `frontend`).

`frontend/vercel.json` handles React Router (SPA) rewrites.

6. After first deploy, add your exact Vercel URL to Render `CORS_ORIGINS` if preview regex is not enough.

## 3. Verify

1. Open `https://YOUR-RENDER-SERVICE.onrender.com/api/v1/health` → `{"status":"ok"}`
2. Open your Vercel URL → Admin invite the first user → sign in → Data Import → load ClientData
3. Dashboard shows owners / properties / transactions
4. Trigger **Manual Deploy** on Render → data still present
5. Spot-check Transactions, Alerts, AI Query

## 4. Local development (unchanged)

```powershell
.\start.ps1
```

Uses `frontend/.env` and root `.env` for localhost. Leave `DATABASE_URL` unset to use `simplifai.db` at the project root.
