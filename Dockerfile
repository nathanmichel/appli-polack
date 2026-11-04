# Image de l'API Polack (lecture seule).
#   docker build -t polack-api .
#   docker run -e API_DATABASE_URL=… -p 8000:8000 polack-api
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

RUN pip install --no-cache-dir uv==0.11.32

WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY models ./models
COPY db ./db
COPY api ./api
COPY alembic.ini ./

# Utilisateur non privilégié dans le conteneur.
RUN useradd --create-home --uid 10001 polack
USER polack

EXPOSE 8000
CMD ["/app/.venv/bin/uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--workers", "2"]
