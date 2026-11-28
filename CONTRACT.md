# API contract (frontend ⇄ backend)

Challenge **5 – Make It Disappear**: one person, one concrete repetitive task. The app collects
information from scattered documents, checks for missing data and prepares a usable, reviewable result.
Only public or synthetic datasets.

Owner: integrator. Change only via Discord + integrator. Base URL (dev): `http://localhost:8000/api`
Errors everywhere: status 4xx/5xx with `{ "error": "message" }`.

## `GET /api/health`
`200` → `{ "status": "ok", "model": "deepseek-v4.1-flash" }`

## `POST /api/documents` (multipart/form-data, field `files`, 1..n files: pdf, txt, md, docx)
`201` →
```json
{ "documents": [ { "id": "doc_1", "name": "invoice.pdf", "size": 12345, "chars": 3456 } ] }
```

## `GET /api/documents`
`200` → `{ "documents": [ { "id": "doc_1", "name": "invoice.pdf", "size": 12345, "chars": 3456 } ] }`

## `DELETE /api/documents/{id}`
`204` (no body)

## `POST /api/analyze`
Request:
```json
{ "task": "Prepare a reimbursement request", "document_ids": ["doc_1", "doc_2"] }
```
Response `200`:
```json
{
  "result": "markdown text of the prepared, reviewable output",
  "fields": [ { "name": "amount", "value": "120.50 EUR", "source": "doc_1", "confidence": 0.9 } ],
  "missing": [ { "name": "iban", "reason": "not found in any document", "question": "What is your IBAN?" } ],
  "sources": [ { "document_id": "doc_1", "quote": "Total: 120.50 EUR" } ]
}
```

## `POST /api/chat` (follow-up questions / filling missing data)
Request: `{ "messages": [ { "role": "user", "content": "..." } ], "document_ids": ["doc_1"] }`
Response `200`: `{ "reply": "markdown text" }`
