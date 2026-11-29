# EasySchool frontend

Dmytro's frontend for team Prorab. Active implementation: `src/easyschool/`.

The minimal dark presentation is defined in `src/easyschool/styles/theme.css` (on top of `styles/base.css`): restrained blue accents,
thin borders, horizontal desktop navigation and compact task cards. It is inspired by the
[Bloxodes collection layout](https://bloxodes.com/wiki/stand-out/accessories), using original
EasySchool content and icons. Existing data, API clients and event handlers are unchanged.

## Run and review

Node.js 22.17+ recommended (tests use native TypeScript stripping).

```sh
npm ci
npm run dev
```

Open http://localhost:5173. On Windows, `Open-EasySchool.cmd` starts a loopback-only preview.
Use `?demo=1` to explicitly open the interactive synthetic workspace. The banner stays visible.
The app also opens the labelled demo when a compatible v2 backend is unavailable at startup.
Click Connect live workspace to retry. Once live, failed writes never fall back to demo.

## Implemented

- Weekly board, day/course/search/status filters, task review and manual correction.
- Original source quotes, quote-match indicators, uncertainty acknowledgement.
- Deadline conflicts require choosing a source before confirmation; unknown dates block confirmation.
- Changes feed, source management, course points and exam-term information.
- Reminder rules, per-course exceptions, quiet hours, weekly digest and explicit notification test.
- Calendar export of confirmed tasks; blocked when confirmed tasks contain conflicts or missing dates.
- Hassle Receipt with measured/estimated/simulated labels; demo figures are explicitly simulated.
- Installable app manifest and generated service worker; static UI only, no API response caching.
- Demo reset/persistence, partial-read errors and no automatic write retries.
- School-profile shortcuts for KP, UX and DBS; synthetic courses aligned with the team profile.
- All-dates task browsing, including undated project milestones and work outside the selected week.
- Nullable AI extraction fields remain reviewable; unknown points/rules never imply a passed threshold.

## Contract and boundaries

HTTP calls follow `../CONTRACT.md` v2. Vite proxies `/api` to localhost:8000.
The frontend never calls PERUN or private university portals directly and contains no API keys.
Evidence is rendered as plain React text. Public-source input rejects credentials, secret query
parameters and obvious private/local targets; backend SSRF/DNS/redirect validation is still required.
Production CSP permits same-origin API connections. Server authentication/authorization, security
headers such as frame-ancestors, rate limits and notification delivery remain backend/deployment duties.
No real student accounts are connected.

## Validation

```sh
npm test
npm run lint
npm run format:check
npm run build
npm audit
```

The build generates `dist/sw.js`; do not commit dist or node_modules. A compatible transitive
CSS-parser override fixes the inherited typography dependency advisory without downgrading Tailwind.

## Review handoff

Done: EasySchool frontend and v2 client, synthetic walkthrough, explicit review safeguards and PWA shell.
Next: Vlad reviews this frontend-only branch, then verifies it against the integrated backend/simulator.
Live backend integration is not claimed by the standalone demo. Web push is explicitly unavailable.
The design branch is based on main `e6e86b4`, including its account/session handling, subscriptions,
portal connections and semester overview. These behaviors are preserved; this branch adds presentation
styles only. API 0.2.0 is available on main; full live integration is not claimed by visual preview checks.
