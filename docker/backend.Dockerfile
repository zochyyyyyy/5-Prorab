FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/ ./
# School profile read by backend/app/ai/pages.py as <repo>/config/... -> /config in the image
COPY config/ /config/
EXPOSE 8000
# Backend entrypoint must stay `app.main:app` (see AGENTS.md).
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
