from fastapi import APIRouter
from fastapi.concurrency import run_in_threadpool

from app.ai import service
from app.ai.client import AIConfigError
from app.errors import ApiError
from app.schemas import AnalyzeRequest, AnalyzeResponse, ChatRequest, ChatResponse
from app.store import store

router = APIRouter(tags=["ai"])


def _docs_payload(ids: list[str]) -> list[dict]:
    docs = store.get_many(ids)
    if not docs:
        raise ApiError(400, "no documents uploaded yet")
    return [{"id": d.id, "name": d.name, "text": d.text} for d in docs]


async def _call(fn, *args):
    try:
        return await run_in_threadpool(fn, *args)
    except AIConfigError as exc:
        raise ApiError(503, str(exc)) from exc
    except ApiError:
        raise
    except Exception as exc:
        raise ApiError(502, f"AI request failed: {type(exc).__name__}: {exc}") from exc


@router.post("/analyze", response_model=AnalyzeResponse)
async def analyze(req: AnalyzeRequest) -> AnalyzeResponse:
    docs = _docs_payload(req.document_ids)
    data = await _call(service.analyze, req.task, docs)
    return AnalyzeResponse.model_validate(data)


@router.post("/chat", response_model=ChatResponse)
async def chat(req: ChatRequest) -> ChatResponse:
    docs = store.get_many(req.document_ids)
    payload = [{"id": d.id, "name": d.name, "text": d.text} for d in docs]
    messages = [m.model_dump() for m in req.messages]
    reply = await _call(service.chat, messages, payload)
    return ChatResponse(reply=reply)
