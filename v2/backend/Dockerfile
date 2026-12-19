FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv/app

RUN apt-get update && apt-get install -y --no-install-recommends \
    libharfbuzz-subset0 libpango-1.0-0 libpangoft2-1.0-0 \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml .
COPY app ./app
COPY scripts ./scripts
COPY alembic ./alembic
COPY alembic.ini .
RUN pip install --no-cache-dir .

EXPOSE 8020
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port 8020 --workers 1"]
