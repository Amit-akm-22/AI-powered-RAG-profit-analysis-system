<div align="center">

<img src="docs/assets/hero-banner.svg" alt="ProfitLens AI — Excel-Grounded Profit Intelligence" width="100%" />

<br />

<p>
  <img src="https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white" alt="FastAPI" />
  <img src="https://img.shields.io/badge/LangGraph-1C3C3C?style=for-the-badge&logo=langchain&logoColor=white" alt="LangGraph" />
  <img src="https://img.shields.io/badge/ChromaDB-FF6F00?style=for-the-badge&logo=databricks&logoColor=white" alt="ChromaDB" />
  <img src="https://img.shields.io/badge/Groq-111827?style=for-the-badge&logo=openai&logoColor=white" alt="Groq" />
  <img src="https://img.shields.io/badge/React-0B101B?style=for-the-badge&logo=react&logoColor=61DAFB" alt="React" />
  <img src="https://img.shields.io/badge/Tailwind_CSS-0F172A?style=for-the-badge&logo=tailwindcss&logoColor=38BDF8" alt="Tailwind CSS" />
</p>

**Production Excel profit analytics & Hybrid RAG platform with Google Drive smart sync, 12-node LangGraph orchestration, and Python-verified math.**

</div>

---

### Core Capabilities

<table>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/assets/icon-engine.svg" width="32" align="left" alt="Exact Math" />
      <strong>&nbsp;&nbsp;Zero Hallucinated Math</strong><br />
      &nbsp;&nbsp;Totals, averages, thresholds & comparisons computed strictly in Python/Pandas.
    </td>
    <td width="50%" valign="top">
      <img src="docs/assets/icon-rag.svg" width="32" align="left" alt="Hybrid RAG" />
      <strong>&nbsp;&nbsp;Hybrid RAG + RRF</strong><br />
      &nbsp;&nbsp;ChromaDB vector search + BM25 fused via Reciprocal Rank Fusion & exact filters.
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/assets/icon-drive.svg" width="32" align="left" alt="Drive Sync" />
      <strong>&nbsp;&nbsp;Smart Google Drive Sync</strong><br />
      &nbsp;&nbsp;OAuth 2.0 backend flow with MD5/timestamp diffing & atomic validation rollback.
    </td>
    <td width="50%" valign="top">
      <img src="docs/assets/icon-ui.svg" width="32" align="left" alt="Dual UI" />
      <strong>&nbsp;&nbsp;User Chat & Admin Console</strong><br />
      &nbsp;&nbsp;Clean conversational assistant at <code>/chat</code> and analytics workbench at <code>/admin</code>.
    </td>
  </tr>
</table>

---

### Data & Query Pipeline

<div align="center">
  <img src="docs/assets/pipeline-flow.svg" alt="Animated Architecture Transition Flow" width="100%" />
</div>

---

### Quick Routes

| Surface | Route | Purpose |
|---|---|---|
| **Profit Assistant** | `/chat` | Conversational Q&A, breakdown tables, comparison cards & citations |
| **Admin Dashboard** | `/admin` | KPI overview, daily/monthly charts & sync health (alias: `/addmin`) |
| **Analytics & Records** | `/admin/analytics` · `/admin/documents` | Weekday/category charts, filters & record detail inspection |
| **Drive & Search Trace** | `/admin/drive` · `/admin/inspector` | OAuth workbook sync, validation logs & RRF score inspector |

---

<details>
<summary><strong>⚡ Quick Local Setup (Backend & Frontend)</strong></summary>

1. **Backend (`FastAPI`)**
   ```powershell
   cd backend
   copy .env.example .env   # Add GROQ_API_KEY + Google Drive OAuth credentials
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
   ```
2. **Frontend (`React + Vite`)**
   ```powershell
   cd frontend
   copy .env.example .env
   npm install
   npm run dev
   ```
3. **Run Tests (`24 passed`)**
   ```powershell
   backend\.venv\Scripts\python.exe -m pytest -v
   ```

</details>

<details>
<summary><strong>🚀 Deploy Backend on Render & Frontend on Vercel</strong></summary>

#### Backend → Render (`render.yaml` included)
- **Root Directory:** `backend` · **Build:** `pip install -r requirements.txt` · **Start:** `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
- **Env Vars:** `GROQ_API_KEY`, `GROQ_MODEL=openai/gpt-oss-120b`, `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_DRIVE_FILE_ID`, `TOKEN_ENCRYPTION_KEY`, `GOOGLE_REDIRECT_URI=https://<render-app>.onrender.com/api/drive/callback`, `FRONTEND_URL=https://<vercel-app>.vercel.app`, `CORS_ORIGINS=https://<vercel-app>.vercel.app`
- Add `https://<render-app>.onrender.com/api/drive/callback` under **Authorized redirect URIs** in Google Cloud Console.

#### Frontend → Vercel (`frontend/vercel.json` SPA rewrites included)
- **Root Directory:** `frontend` · **Framework:** Vite (`npm run build` → `dist`)
- **Env Var:** `VITE_API_BASE_URL=https://<render-app>.onrender.com`

</details>
