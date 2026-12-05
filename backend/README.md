# StockBridge AI — Backend Service

FastAPI + SQLAlchemy + PostgreSQL + Gemini AI + RapidFuzz backend for the StockBridge AI wholesale electrical operations platform.

## Demo Credentials (Auto-seeded on startup)
| Role | Email | Password | Customer Code |
| :--- | :--- | :--- | :--- |
| Owner | `owner@demo.com` | `demo123` | — |
| Staff | `staff@demo.com` | `demo123` | — |
| Customer (Kannada/Kanglish) | `ravi@demo.com` | `demo123` | `KH-204` (Ravi Electricals: ₹84,000 due, 47d overdue, ₹1,00,000 limit) |
| Customer (Hindi/Hinglish) | `hindi@demo.com` | `demo123` | `KH-118` (Shree Ganesh Hardware) |

---

## Local Development Setup

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env

# Run database migrations
alembic upgrade head

# Start backend server
uvicorn app.main:app --reload --port 8000
```

Verify health:
```bash
curl http://localhost:8000/health
```

Run tests:
```bash
pytest -v
```

---

## Deploying to Render

1. **Push repository to GitHub** (including `render.yaml` and `backend/`).
2. **Create Blueprint or Web Service on Render**:
   - **Option A (Blueprint):** In Render Dashboard, click **New + -> Blueprint** and connect your GitHub repository. `render.yaml` provisions both `stockbridge-db` (PostgreSQL) and `stockbridge-api` (Python Web Service).
   - **Option B (Manual Web Service):**
     - Root Directory: `backend`
     - Build Command: `pip install -r requirements.txt`
     - Start Command: `alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port $PORT`
     - Health Check Path: `/health`
3. **Configure Environment Variables on Render**:
   - `DATABASE_URL` (linked from Render PostgreSQL)
   - `GEMINI_API_KEY` (your Google Gemini API key)
   - `JWT_SECRET_KEY` (long random secret)
   - `CORS_ORIGINS=https://stock-bridge-ai.vercel.app,http://localhost:5173`
   - `ENVIRONMENT=production`
   - `ALLOW_DEMO_FRONTEND_COMPAT=true`
4. **Verify Deployment**:
   ```bash
   curl https://YOUR-RENDER-BACKEND.onrender.com/health
   ```
   Expected response:
   ```json
   {"status":"healthy","service":"StockBridge AI Backend"}
   ```
5. **Connect Existing Vercel Frontend (No UI/Code Changes Required)**:
   - Open your Vercel project (`https://stock-bridge-ai.vercel.app/`).
   - Go to **Settings -> Environment Variables**.
   - Set `VITE_API_URL=https://YOUR-RENDER-BACKEND.onrender.com` (this is the exact variable read by `frontend/src/api/client.ts`).
   - Trigger a **Redeploy** in Vercel so Vite bundles the production backend URL.
