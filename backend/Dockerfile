FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PIP_NO_CACHE_DIR=1

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends build-essential libpq-dev \
    && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt .
RUN pip install --upgrade pip && pip install -r requirements.txt

COPY algorithm/requirements.txt /tmp/algorithm-requirements.txt
RUN pip install -r /tmp/algorithm-requirements.txt

COPY backend/app ./app
COPY backend/tests ./tests
COPY backend/pytest.ini .
COPY backend/alembic.ini .
COPY backend/alembic ./alembic
COPY algorithm ./algorithm

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
