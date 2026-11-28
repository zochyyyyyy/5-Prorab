# Prorab – frontend

React + Vite + TypeScript + Tailwind CSS v4. Talks to the backend described in `../CONTRACT.md`.

## Run

```powershell
cd frontend
npm install
npm run dev        # http://localhost:5173
```

The dev server proxies `/api` → `http://localhost:8000` (start the backend with
`uvicorn app.main:app --reload` in `backend/`).

**Mock mode:** if the backend is not reachable (`GET /api/health` fails), the app automatically
uses built-in sample data, shown as the "Mock data" badge in the header (click it to re-check).
To force mock mode, create `frontend/.env.local` with `VITE_USE_MOCK=true` (see `.env.example`).

## Scripts

| Command                | What                                     |
| ---------------------- | ---------------------------------------- |
| `npm run dev`          | dev server with HMR + `/api` proxy       |
| `npm run build`        | type-check + production build to `dist/` |
| `npm run preview`      | serve the built `dist/`                  |
| `npm run lint`         | oxlint                                   |
| `npm run format`       | Prettier write                           |
| `npm run format:check` | Prettier check                           |

## Structure

```
src/
  api/types.ts      types 1:1 with CONTRACT.md
  api/client.ts     typed fetch functions for every endpoint + mock fallback
  api/mock.ts       in-memory mock backend with synthetic data
  components/       Header, DocumentPanel, TaskForm, ResultView, FieldsTable,
                    MissingList, SourcesList, ChatPanel, Markdown, ui
  App.tsx           layout + state
```
