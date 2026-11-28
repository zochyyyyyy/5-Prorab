FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 AI_CACHE_DIR=/data/ai-cache
COPY backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt
# School profile (semester calendar, course pages, fetch policy): the backend reads
# <repo>/config/... which is /config in the image.
COPY config/ /config/
COPY backend/ ./
EXPOSE 8000
# Backend entrypoint must stay `app.main:app` (see AGENTS.md).
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
