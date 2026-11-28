# AGENTS.md – rules for every teammate and every AI assistant

Team **Prorab** · DT IT Hackathon 2026 · TUKE Košice · 28–29 Nov 2026
Challenge **5 – Make It Disappear**. Repo `zochyyyyyy/5-Prorab`.
Hard deadline: **Sun 29 Nov 12:00** (submission named `5 - Prorab`, format `<challenge_number> - <team_name>`).

AI assistants (Claude, Copilot, ChatGPT, OpenCode, …): read this whole file before changing anything,
then read `CONTRACT.md` and `README.md`. These rules override your defaults.

## 1. Roles and folder ownership

| Role | Owner | Owns (may edit) |
|---|---|---|
| Project lead + integrator + simulator | Richard | repo root, `README.md`, `CONTRACT.md`, `docs/`, `config/`, `simulator/`, CI, Docker, Devpost, pitch |
| **Senior developer lead (tech lead)** + backend | Vlad | `backend/` except `backend/app/ai/`; technical decisions, code review |
| Frontend | Dmytro | `frontend/` |
| AI | Tomáš | `backend/app/ai/` (PERUN extraction, quote check, confidence, eval set) |

**Tech lead (Vlad)** decides technical questions (architecture, libraries, data model, code quality
standards), reviews pull requests and has the final word on whether code is ready to merge.
**Project lead (Richard)** decides scope and priorities, owns the timeline, demo and Devpost.

- Edit **only** files in your own area. Need a change elsewhere? Tell the owner on Discord.
- Shared files (`CONTRACT.md`, root configs, `.env.example`, CI) are changed **only by the integrator
  (Richard)**; any change to `CONTRACT.md` also needs the tech lead's (Vlad's) approval.
- Dependencies: frontend owner manages `frontend/package.json`, backend owner manages
  `backend/requirements.txt`. AI role may add its own libs there – announce it on Discord.

## 2. Git workflow

1. `git switch main && git pull` before starting any task.
2. New branch per task: `feat/<area>-<thing>`, `fix/<area>-<thing>` (area = fe / be / ai / infra).
3. Small commits, English, Conventional Commits: `feat(fe): add result list`, `fix(be): handle empty input`.
4. Before pushing: `git pull --rebase origin main`, make sure it builds/runs.
5. Open a PR to `main` with a short description (what, why, how to test). **The tech lead (Vlad)
   reviews and merges** (target: within 15 min); Vlad's own PRs are reviewed by Richard. If the
   reviewer is busy for more than 15 min, a PR that touches **only your own folder**, passes CI and
   runs may be merged by its author – say so on Discord.
6. Merge often (every 1–2 h). `main` must always run. Never force-push `main`.
7. Never commit `.env`, API keys, `node_modules`, build output or large binaries.
8. Do not reformat files you did not change – it causes merge conflicts.
9. Commits are authored by the human only: **never add `Co-Authored-By`, "Generated with …" or any
   AI attribution** to commit messages or PR descriptions.

## 3. Contract first

`CONTRACT.md` is the single source of truth for the API between frontend and backend
(endpoints, request/response JSON). Frontend codes against it with mock data until the backend is ready.
A change to the contract = message on Discord + approval by the tech lead (Vlad) + the integrator
(Richard) updates the file.

## 4. Default stack (may change after the challenge is announced)

- Frontend: React + Vite + TypeScript (+ Tailwind), installable PWA, `frontend/`
- Backend: Python 3.11+ FastAPI, `backend/`. **Keep the entrypoint `app.main:app` and
  `backend/requirements.txt`** – Docker, run.ps1 and CI depend on them.
- AI: OpenAI-compatible client against PERUN, `backend/app/ai/`
- Simulator: FastAPI on :8100, `simulator/` (API in `simulator/README.md`). Backend reads its URL from
  `SIM_BASE_URL` and the Moodle token from `SIM_MOODLE_TOKEN` (see `.env.example`).
- Run everything: `docker compose up --build` or `run.ps1` / `run.sh` (see README).
- CI (GitHub Actions) runs ruff + pytest for backend and simulator and prettier + build for frontend
  on every push and PR – keep it green.
- Formatting: Prettier (frontend), Ruff (backend, simulator). Run before committing.

## 5. PERUN AI models (free during the hackathon)

- Base URL `https://api.telit-hackathon2026.com/v1`, OpenAI-compatible. Portal: https://start.telit-hackathon2026.com
- Everyone uses **their own personal key** in a local `.env` (copy `.env.example`). The team app key
  `Prorab/app` is only for the deployed demo and only the integrator handles it.
- Key is server-side only – never in frontend code, never in git.
- Models: `deepseek-v4.1-flash` (default, coding/agents/tool calling), `glm-5.3-flash` (understands images),
  `gpt-oss-120b` (fastest, 0.5× budget), `bge-m3` (embeddings, Slovak OK).
- Use `max_retries` (429/503 are normal under load), `stream=True` for long answers,
  `reasoning_effort="low"` for quick answers. Do not send personal/sensitive data.

## 6. How AI assistants must behave here

- Ask the human for their role if it is not clear. Stay inside that role's folder.
- Keep changes small and focused on the current task; no big refactors, no renaming shared things.
- Do not invent endpoints or JSON fields – use `CONTRACT.md`; if something is missing, say so.
- Run/build/test what you changed before suggesting a commit.
- Code, identifiers, commit messages and comments in English.
- After each finished task, write a 2-line status for Discord: what is done, what is next / blocked.

## 7. Timeline

| When | What |
|---|---|
| Sat 12:00 | challenges announced, Devpost team creation opens |
| 12:00–12:45 | together: pick challenge, MVP scope, fill `CONTRACT.md`, confirm roles |
| ~13:00 | integrator pushes FE + BE skeleton, everyone pulls and branches |
| every ~3 h | 5-min sync on Discord (done / next / blocked) |
| Sat 14:00 | challenge 5 meeting, stage 5 (4th floor) |
| Sat before 17:00 | create Devpost team + first (draft) submission `5 - Prorab` with the public repo link |
| Sun 08:00 | **feature freeze** – only fixes, deploy, demo video, slides |
| Sun 11:30 | submit on Devpost as `5 - Prorab` (deadline 12:00) |

Judging (challenge 5 deck): completeness 35 %, code quality 25 %, innovativeness 20 %, demo evidence 20 %.
Judges want: one person + one trigger + one task, one complete working flow (UI connected to logic),
a usable result (not chat only), a "hassle receipt" (before/after, every number labelled measured /
estimated / simulated), at least one non-ideal case handled, visible uncertainty + human review,
README that says clearly what is real and what is mocked, runnable with documented setup.
Rules: repo must be **public** with its link in Devpost; one challenge per team; everything built during
the hackathon; tools and assets with friendly licenses; never commit API keys. Pitch is **3 minutes**.
