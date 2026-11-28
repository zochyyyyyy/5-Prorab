import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.ai.client import get_model
from app.errors import register_error_handlers
from app.routers import ai, documents
from app.schemas import HealthResponse

logging.basicConfig(level=logging.INFO)

app = FastAPI(title="Prorab API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

register_error_handlers(app)


@app.get("/api/health", response_model=HealthResponse, tags=["meta"])
def health() -> HealthResponse:
    return HealthResponse(status="ok", model=get_model())


app.include_router(documents.router, prefix="/api")
app.include_router(ai.router, prefix="/api")
