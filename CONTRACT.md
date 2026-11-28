# API contract (frontend ⇄ backend)

Owner: integrator. Filled in right after the challenge is announced. Change only via Discord + integrator.

Base URL (dev): `http://localhost:8000/api`

## Endpoints

<!-- template – replace after the challenge is known -->

### `GET /api/health`
Response `200`:
```json
{ "status": "ok" }
```

### `POST /api/<something>`
Request:
```json
{ "field": "string" }
```
Response `200`:
```json
{ "result": "string" }
```
Errors: `{ "error": "message" }` with status 4xx/5xx.
