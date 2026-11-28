"""AI logic: analyze(task, docs) -> dict and chat(messages, docs) -> str.

docs: list of {"id": str, "name": str, "text": str}
"""

import json
import logging
import re

from app.ai import prompts
from app.ai.client import get_client, get_model

log = logging.getLogger(__name__)

MAX_TOTAL_CHARS = 120_000  # budget for all documents in one prompt
MIN_PER_DOC_CHARS = 4_000


def format_documents(docs: list[dict], budget: int = MAX_TOTAL_CHARS) -> str:
    """Render documents for the prompt, truncating long ones (head + tail) to fit the budget."""
    if not docs:
        return "(no documents)"
    per_doc = max(MIN_PER_DOC_CHARS, budget // len(docs))
    parts = []
    for d in docs:
        text = d.get("text") or ""
        if len(text) > per_doc:
            head = int(per_doc * 0.8)
            tail = per_doc - head
            omitted = len(text) - per_doc
            text = f"{text[:head]}\n\n[... {omitted} characters omitted ...]\n\n{text[-tail:]}"
        parts.append(
            f'<document id="{d["id"]}" name="{d["name"]}">\n{text or "(empty)"}\n</document>'
        )
    return "\n\n".join(parts)


def _parse_json(raw: str) -> dict | None:
    if not raw:
        return None
    raw = raw.strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", raw, re.DOTALL)
    candidates = [raw]
    if fence:
        candidates.append(fence.group(1))
    start, end = raw.find("{"), raw.rfind("}")
    if start != -1 and end > start:
        candidates.append(raw[start : end + 1])
    for c in candidates:
        try:
            data = json.loads(c)
            if isinstance(data, dict):
                return data
        except (json.JSONDecodeError, ValueError):
            continue
    return None


def _str(v) -> str:
    if v is None:
        return ""
    if isinstance(v, str):
        return v
    return json.dumps(v, ensure_ascii=False)


def _conf(v) -> float:
    try:
        return min(1.0, max(0.0, float(v)))
    except (TypeError, ValueError):
        return 0.5


def normalize_analysis(data: dict | None, raw: str, doc_ids: set[str]) -> dict:
    """Coerce model output into the contract shape; never raises."""
    if not data:
        return {
            "result": raw.strip() or "_The model returned no usable output._",
            "fields": [],
            "missing": [],
            "sources": [],
        }

    fields = []
    for f in data.get("fields") or []:
        if not isinstance(f, dict) or not f.get("name"):
            continue
        source = _str(f.get("source")) or None
        if source and source not in doc_ids:
            log.info("field %r cites unknown source %r", f.get("name"), source)
        fields.append(
            {
                "name": _str(f.get("name")),
                "value": _str(f.get("value")),
                "source": source,
                "confidence": _conf(f.get("confidence")),
            }
        )

    missing = []
    for m in data.get("missing") or []:
        if isinstance(m, str):
            m = {"name": m}
        if not isinstance(m, dict) or not m.get("name"):
            continue
        missing.append(
            {
                "name": _str(m.get("name")),
                "reason": _str(m.get("reason")),
                "question": _str(m.get("question")),
            }
        )

    sources = []
    for s in data.get("sources") or []:
        if not isinstance(s, dict):
            continue
        doc_id = _str(s.get("document_id") or s.get("source"))
        quote = _str(s.get("quote"))
        if doc_id and quote:
            sources.append({"document_id": doc_id, "quote": quote})

    return {
        "result": _str(data.get("result")) or "_No result text returned._",
        "fields": fields,
        "missing": missing,
        "sources": sources,
    }


def analyze(task: str, docs: list[dict]) -> dict:
    client = get_client()
    messages = [
        {"role": "system", "content": prompts.ANALYZE_SYSTEM},
        {
            "role": "user",
            "content": prompts.ANALYZE_USER.format(task=task, documents=format_documents(docs)),
        },
    ]
    try:
        resp = client.chat.completions.create(
            model=get_model(),
            messages=messages,
            response_format={"type": "json_object"},
            temperature=0.2,
        )
    except Exception as exc:  # some providers reject response_format -> retry without it
        if "response_format" not in str(exc):
            raise
        log.warning("response_format rejected, retrying without it")
        resp = client.chat.completions.create(model=get_model(), messages=messages, temperature=0.2)

    raw = resp.choices[0].message.content or ""
    data = _parse_json(raw)
    if data is None:
        log.warning("analyze: model did not return valid JSON")
    return normalize_analysis(data, raw, {d["id"] for d in docs})


def chat(messages: list[dict], docs: list[dict]) -> str:
    client = get_client()
    system = prompts.CHAT_SYSTEM.format(documents=format_documents(docs))
    history = [m for m in messages if m.get("role") in {"user", "assistant"}]
    resp = client.chat.completions.create(
        model=get_model(),
        messages=[{"role": "system", "content": system}, *history],
        temperature=0.3,
    )
    return (resp.choices[0].message.content or "").strip()
