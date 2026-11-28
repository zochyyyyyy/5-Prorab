# Backend (FastAPI)

API is defined in [`../CONTRACT.md`](../CONTRACT.md). Docs UI: http://localhost:8000/docs

## Setup

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1        # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
```

Copy `../.env.example` to `../.env` (repo root) and put your personal PERUN key there.

## Run

```powershell
uvicorn app.main:app --reload --port 8000
```

## Lint / format

```powershell
ruff check . ; ruff format .
```

## Layout

- `app/main.py` – app, CORS (http://localhost:5173), `/api/health`
- `app/routers/` – `documents` (upload/list/delete), `ai` (analyze, chat)
- `app/store.py` – in-memory document store + text extraction (pdf, docx, txt, md)
- `app/schemas.py` – Pydantic request/response models
- `app/errors.py` – all errors returned as `{"error": "..."}`
- `app/ai/` – AI module (owned by the AI teammate): `client.py`, `prompts.py`, `service.py`

Documents live in memory only – restarting the server clears them.
