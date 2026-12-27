# Namma Stay

> **"Don't just find a PG. Find the right PG."**
> **Transparent pricing. Smarter comparisons. Better decisions.**

A trustworthy PG discovery, comparison, and accommodation information platform for students and working professionals. Namma Stay is **not a booking platform**:

`Search → Explore → Compare → Decide → Contact PG directly.`

---

## Project Structure (Separated Frontend, Backend, API & Docs)

```text
namma-stay/
├── frontend/               # Static UI (HTML, CSS, ES6 JS modules, images, uploads)
│   ├── index.html
│   ├── css/styles.css
│   ├── js/
│   │   ├── api.js
│   │   ├── app.js
│   │   ├── assistant.js
│   │   ├── components.js
│   │   ├── icons.js
│   │   ├── map.js
│   │   └── views.js
│   ├── images/             # Demo PG photography
│   └── uploads/            # Local owner photo uploads
├── backend/                # Python REST API, SQLite DB, pricing engine, AI assistant
│   ├── __init__.py
│   ├── server.py           # Local server + NammaStayHandler
│   └── db.py               # Schema, transparent pricing engine, distance utils, demo seed
├── api/                    # Vercel Python Serverless Function entrypoint
│   └── index.py            # Routes /api/* requests to NammaStayHandler on Vercel
├── data/                   # Local SQLite database (gitignored)
├── docs/
│   └── NAMMA_STAY.md       # Complete master specification & architecture guide
├── tests/
│   └── smoke_test.py       # Automated 12-suite end-to-end tests
├── vercel.json             # Vercel static + serverless deployment config
├── requirements.txt        # Zero required external Python packages
├── .env.example            # Optional API/integration environment variables
└── .gitignore
```

---

## Run Locally (Zero External Dependencies)

Requires Python 3.10+ (tested on Python 3.13.7):

```powershell
cd C:\Users\Varun\OneDrive\Desktop\namma-stay
python backend/server.py
```

Open **http://127.0.0.1:8000** in your browser.

On first run, `backend/db.py` creates `data/namma_stay.db` and populates clearly labeled **demo data** across Bengaluru localities.

---

## Deploy on Vercel

This repo is pre-configured with `vercel.json` (serves `frontend/` statically on Vercel's CDN and runs `api/index.py` as a Python Serverless Function for `/api/*`).

### Option A — Deploy via GitHub (Recommended, no CLI needed)
1. Push this folder to a GitHub repository.
2. Open [https://vercel.com/new](https://vercel.com/new) and import the repository.
3. Keep default settings (Vercel reads `vercel.json` automatically).
4. Add any optional environment variables from `.env.example` under **Project Settings → Environment Variables**.
5. Click **Deploy**.

### Option B — Deploy via Vercel CLI (requires Node.js)
```powershell
npm i -g vercel
cd C:\Users\Varun\OneDrive\Desktop\namma-stay
vercel --prod
```

> **Important Serverless Database Note:** On Vercel, the filesystem is read-only except `/tmp`, so `backend/db.py` automatically places the SQLite database at `/tmp/namma_stay_data/namma_stay.db` and auto-seeds demo data on cold start. Because `/tmp` is **ephemeral** (resets between cold starts/instances), demo browsing works great out of the box — for persistent production user accounts, reviews, and owner listings, connect an external database (e.g., MongoDB Atlas, Supabase/PostgreSQL, or Turso) and Cloudinary for uploaded images.

---

## Demo Accounts (Sandbox Data)

| Role | Email | Password |
|---|---|---|
| Regular User | `priya.demo@nammastay.example` | `DemoPass#123` |
| PG Owner | `owner.demo@nammastay.example` | `OwnerPass#123` |
| Admin | `admin.demo@nammastay.example` | `AdminPass#123` |

*All demo listings, contacts, reviews, and locality rent insights are clearly labeled illustrative data.*

---

## Automated Tests

```powershell
python tests/smoke_test.py
```

Checks static frontend serving from `frontend/`, search/filters, transparent pricing (`"Not disclosed"` & `"Triple Sharing"` basis room), comparison, guest/user/owner/admin RBAC, email verify & password reset, OTP rate limiting, Google Sign-In `501` unconfigured response, and database-grounded AI Assistant answers.
