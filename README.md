# ProfitLens AI — Production Excel-Based AI Profit Analysis & Hybrid RAG Platform

An enterprise-grade AI Profit Analysis Platform that synchronizes `profit_data.xlsx` from Google Drive, validates every cell against an 8-column schema, builds dual ChromaDB + BM25 search indexes, orchestrates queries through a 12-node LangGraph workflow, computes exact financial answers in Python/Pandas, and explains verified results with Groq.

---

## Architecture Overview

```text
Google Drive (`profit_data.xlsx`)
  ↓ Google Drive API v3 (OAuth 2.0 backend-only + modifiedTime/version/MD5 diffing)
Temporary File Download
  ↓ Pandas + OpenPyXL (`ExcelProcessor` — strict 8-column & date/weekday/month checks)
Atomic Dataset Store (`active_dataset.json` — preserved if validation fails)
  ├── ChromaDB Vector Index (`EmbeddingService` — incremental content_hash diffing)
  └── BM25 Keyword Index (`BM25Service` — `rank_bm25` over record representations)
        ↓
LangGraph 12-Node Query Workflow
  1. query_input            → Normalize query & load compact session context
  2. intent_classification  → Preliminary intent detection
  3. query_parsing          → Groq structured output + deterministic NLP parser
  4. query_validation       → Bounds, calendar & ambiguity verification
  5. query_planning         → Conditional stage execution plan
  6. retrieval              → Semantic (ChromaDB) + BM25 + Reciprocal Rank Fusion (RRF)
  7. metadata_filtering     → Deterministic exact filtering over validated dataset
  8. calculation            → Exact Python/Pandas engine (sum/avg/min/max/group/compare/growth)
  9. result_validation      → Completeness check & missing-date reporting
 10. llm_response_generation→ Grounded Groq explanation (never fabricates numbers)
 11. source_attribution     → Exact Record IDs, filename, worksheet & filters
 12. final_response         → Telemetry (actual Groq token metadata + stage latencies)
        ↓
React + Vite + Tailwind + Recharts Frontend
```

### Core Guarantees

- **Zero LLM Arithmetic:** All numerical totals, averages, extremes, grouped rollups, growth rates, and comparisons are executed exclusively in Python/Pandas (`backend/app/services/calculation_engine.py`).
- **Complete Metadata Filtering:** Numerical queries never rely on top-K vector retrieval alone; exact deterministic filters select 100% of matching records from the validated active dataset.
- **Resilient Smart Sync:** Google Drive sync inspects file metadata (`modifiedTime`, `version`, `md5Checksum`, `headRevisionId`) before downloading. Unchanged files skip download and re-embedding; invalid uploads fail safely without overwriting the last valid dataset or indexes.
- **Actual Token Telemetry:** Only real usage metadata returned by the Groq API is reported; when unavailable or bypassed, the UI explicitly shows token usage as unavailable.

---

## Project Structure

```text
├── backend/
│   ├── app/
│   │   ├── main.py                     # FastAPI entrypoint, CORS, global error handlers
│   │   ├── config.py                   # Environment-backed Pydantic Settings
│   │   ├── container.py                # Service dependency container
│   │   ├── api/                        # Thin FastAPI routers (drive, chat, documents, analytics, system)
│   │   ├── agents/                     # 12-node LangGraph workflow (state, nodes, graph)
│   │   ├── models/                     # ProfitRecord, ValidationReport, API schemas
│   │   ├── services/                   # Drive sync, Excel processor, RAG, parser, calculation, analytics
│   │   └── utils/                      # Date utilities, deterministic filters, TTL cache, logging
│   ├── scripts/generate_sample_excel.py# Sample 365-row 2025 profit_data.xlsx generator
│   ├── tests/                          # Pytest unit & integration test suite
│   ├── requirements.txt
│   └── .env.example
└── frontend/
    ├── src/
    │   ├── components/                 # Layout, dashboard, chat, analytics, documents, common
    │   ├── context/                    # ThemeContext (light/dark), SessionContext
    │   ├── pages/                      # Dashboard, Chat, Analytics, DriveIntegration, DocumentExplorer, RetrievalInspector
    │   ├── services/api.js             # Centralized Axios client
    │   └── utils/formatters.js
    ├── package.json
    └── .env.example
```

---

## Setup Guide

### 1. Excel Workbook Configuration (`profit_data.xlsx`)

Create or upload `profit_data.xlsx` in Google Drive with a worksheet named **`Profit Records`** and exactly these 8 columns:

| Column | Example |
|---|---|
| `Record ID` | `PROFIT-001` |
| `Date` | `2025-01-01` |
| `Day` | `Wednesday` |
| `Month` | `January` |
| `Month Number` | `1` |
| `Profit` | `1` |
| `Currency` | `INR` |
| `Category` | `Sales` |

To generate a valid 365-row 2025 test workbook locally:

```powershell
backend\.venv\Scripts\python.exe backend\scripts\generate_sample_excel.py --output backend\data\profit_data.xlsx
```

### 2. Google Drive OAuth 2.0 Setup

1. Open [Google Cloud Console](https://console.cloud.google.com/) and create/select a project.
2. Enable the **Google Drive API**.
3. Configure **OAuth consent screen** (External or Internal) and add scope `https://www.googleapis.com/auth/drive.readonly`.
4. Create **OAuth 2.0 Client ID** (Web application):
   - Authorized redirect URI: `http://localhost:8000/api/drive/callback`
5. Upload `profit_data.xlsx` to Google Drive and copy its File ID from the Drive URL (`https://drive.google.com/file/d/<FILE_ID>/view`).
6. Set `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REDIRECT_URI`, and `GOOGLE_DRIVE_FILE_ID` in `backend/.env`.
   - Optionally generate a Fernet key for encrypting backend-stored OAuth tokens at rest:
     ```powershell
     backend\.venv\Scripts\python.exe -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
     ```

### 3. Groq API Setup

1. Create an API key in the [Groq Console](https://console.groq.com/).
2. Set `GROQ_API_KEY` and optionally `GROQ_MODEL` (default `openai/gpt-oss-120b`) in `backend/.env`.

### 4. Local Development Setup

#### Backend (`FastAPI`)

```powershell
cd backend
copy .env.example .env
# Edit .env with your GROQ_API_KEY, GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, GOOGLE_DRIVE_FILE_ID
python -m venv .venv
.venv\Scripts\activate
pip install --only-binary=:all: -r requirements.txt
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Interactive API docs (Swagger UI) will be available at `http://localhost:8000/docs`.

#### Frontend (`React + Vite`)

```powershell
cd frontend
copy .env.example .env
npm install
npm run dev
```

Open `http://localhost:5173`.

---

## API Endpoints

| Group | Method & Path | Description |
|---|---|---|
| Google Drive | `POST /api/drive/connect` | Start backend OAuth 2.0 consent flow |
| Google Drive | `GET /api/drive/callback` | Exchange OAuth code for backend-only token |
| Google Drive | `POST /api/drive/disconnect` | Remove stored OAuth credentials |
| Google Drive | `POST /api/drive/sync` | Smart metadata check, download, validate & index |
| Google Drive | `GET /api/drive/status` | Connection, dataset version & validation status |
| AI Chat | `POST /api/chat` | Run LangGraph RAG + exact calculation query |
| AI Chat | `GET /api/chat/history` | Retrieve session chat history & context |
| AI Chat | `DELETE /api/chat/history` | Clear session chat history |
| Documents | `GET /api/documents` | Paginated, sorted, multi-filter record table |
| Documents | `GET /api/documents/search` | Hybrid Semantic + BM25 + RRF search trace |
| Documents | `GET /api/documents/{record_id}` | Single validated record detail |
| Analytics | `GET /api/analytics/summary` | KPI totals, best month, best weekday, extremes |
| Analytics | `GET /api/analytics/monthly` | Monthly totals, averages & MoM growth |
| Analytics | `GET /api/analytics/daily` | Daily time-series (filterable by date/month) |
| Analytics | `GET /api/analytics/weekday` | Weekday performance (Monday → Sunday) |
| Analytics | `GET /api/analytics/category` | Category breakdown & share percentages |
| System | `GET /api/health` | Service liveness check |
| System | `GET /api/system/status` | Index counts, Drive/Groq readiness & cache size |

---

## Running Automated Tests

All unit and integration tests run offline with mocked Google Drive and Groq APIs:

```powershell
cd backend
.venv\Scripts\python.exe -m pytest
```

---

## Deploying to Production (Vercel + Render)

### 1. Deploy Backend on Render

1. Create a new **Web Service** on [Render](https://render.com/) connected to this repository (or use the included [`render.yaml`](render.yaml) Blueprint).
   - **Root Directory:** `backend`
   - **Build Command:** `pip install --upgrade pip && pip install -r requirements.txt`
   - **Start Command:** `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
   - **Health Check Path:** `/api/health`
2. Configure these environment variables in Render:
   - `GROQ_API_KEY`
   - `GROQ_MODEL=openai/gpt-oss-120b`
   - `GROQ_PARSER_MODEL=openai/gpt-oss-120b`
   - `GOOGLE_CLIENT_ID`
   - `GOOGLE_CLIENT_SECRET`
   - `GOOGLE_DRIVE_FILE_ID`
   - `GOOGLE_REDIRECT_URI=https://<your-render-service>.onrender.com/api/drive/callback`
   - `TOKEN_ENCRYPTION_KEY` (32-byte Fernet key)
   - `FRONTEND_URL=https://<your-vercel-app>.vercel.app`
   - `CORS_ORIGINS=https://<your-vercel-app>.vercel.app`
3. In Google Cloud Console → **Credentials** → OAuth 2.0 Client ID → **Authorized redirect URIs**, add:
   `https://<your-render-service>.onrender.com/api/drive/callback`

### 2. Deploy Frontend on Vercel

1. Import this repository in [Vercel](https://vercel.com/).
   - **Root Directory:** `frontend`
   - **Framework Preset:** Vite (`npm run build`, output `dist`)
   - [`frontend/vercel.json`](frontend/vercel.json) automatically handles SPA routing for `/chat`, `/admin`, `/addmin`, `/admin/analytics`, `/admin/drive`, `/admin/documents`, and `/admin/inspector`.
2. Add the environment variable in Vercel:
   - `VITE_API_BASE_URL=https://<your-render-service>.onrender.com`
3. Redeploy after setting `VITE_API_BASE_URL`. Open `https://<your-vercel-app>.vercel.app/admin/drive` once to connect Google Drive and run **Sync Now**.
