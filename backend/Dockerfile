# GigPilot backend — single-container deploy for Hugging Face Spaces (Docker).
# Runs uvicorn + celery worker + celery beat via honcho (Procfile).
# Alembic auto-migrates on container start (see start.sh).
# 04_TRD §9: free, no card, always-on.

FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# System deps for asyncpg/bcrypt/bs4
RUN apt-get update && \
    apt-get install -y --no-install-recommends gcc libpq-dev && \
    rm -rf /var/lib/apt/lists/*

COPY requirements.lock ./
RUN pip install --no-cache-dir -r requirements.lock

COPY . .

# HF Spaces exposes port 7860 by default
ENV PORT=7860

RUN chmod +x start.sh

EXPOSE 7860

CMD ["./start.sh"]
