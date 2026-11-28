# 5-Prorab – DT IT Hackathon 2026

Challenge **5 – Make It Disappear**: an AI prototype that removes one concrete everyday or workplace
hassle for one person (collect info from scattered documents, check missing data, prepare a reviewable result).

Team: Richard Palocsányi, Vladyslav Teteruk, Dmytro Didichenko, Tomáš Miženko

**Start here:** [AGENTS.md](AGENTS.md) (how we work – for humans and AI assistants) · [CONTRACT.md](CONTRACT.md) (API)

## Setup

```bash
git clone https://github.com/zochyyyyyy/5-Prorab.git && cd 5-Prorab
cp .env.example .env   # put your own PERUN key in .env
```

Frontend and backend run instructions will be added with the skeleton.

## Prompt for your AI assistant

Paste this into Claude / Copilot Chat / ChatGPT / OpenCode at the start of every new chat:

```text
I'm on team "Prorab" at DT IT Hackathon 2026 (Kosice, 28-29 Nov, submission Sun 12:00).
Repo: https://github.com/zochyyyyyy/5-Prorab
Challenge 5 "Make It Disappear": AI prototype that removes one concrete everyday/workplace hassle -
collects info from scattered documents, checks missing data, prepares a reviewable result (public/synthetic data only).
My role: <FRONTEND | BACKEND | AI | INTEGRATOR>
1. Clone the repo (or git pull) and read AGENTS.md, CONTRACT.md and README.md. Follow AGENTS.md strictly - it overrides your defaults.
2. Edit only files in my role's folder. Shared files (CONTRACT.md, root configs) only via the integrator.
3. Own branch per task, small English Conventional Commits, PR to main, git pull --rebase often.
4. Never commit .env or API keys; my PERUN key stays in my local .env.
5. CONTRACT.md is the API between frontend and backend - code against it, don't invent endpoints.
6. After every finished task, give me a 2-line status for our Discord.
Confirm you understood, then tell me the first steps for my role.
```

## Links

- Devpost: https://dtit-hackathon-2026.devpost.com
- Hackathon info: https://hackathon.deutschetelekomitsolutions.sk/join
- PERUN AI portal: https://start.telit-hackathon2026.com
