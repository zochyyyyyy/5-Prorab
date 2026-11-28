import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.ai.client import get_extract_model

logging.basicConfig(level=logging.INFO)

app = FastAPI(title="EasySchool API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:8080"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health", tags=["meta"])
def health() -> dict[str, str]:
    return {"status": "ok", "version": app.version, "model": get_extract_model()}
