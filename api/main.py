"""Application FastAPI de Polack.

Lancement en local : uv run uvicorn api.main:app --reload
Documentation interactive : http://127.0.0.1:8000/docs

Variables d'environnement :
- API_DATABASE_URL : base à lire (utilisateur en lecture seule recommandé) ;
- API_CORS_ORIGINS : origines web autorisées, séparées par des virgules (l'application
  mobile n'en a pas besoin ; utile pour la version web d'Expo en développement).
"""

from __future__ import annotations

import os
from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from api.routes import router

CACHE_SECONDS = 300  # les données changent deux fois par jour


def create_app() -> FastAPI:
    app = FastAPI(
        title="API Polack",
        version="0.1.0",
        description="Activité de l'Assemblée nationale (votes, lois, débats), en lecture seule.",
    )
    app.include_router(router)

    origins = [o.strip() for o in os.environ.get("API_CORS_ORIGINS", "").split(",") if o.strip()]
    if origins:
        app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["GET"], allow_headers=["*"])

    @app.middleware("http")
    async def cache_headers(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        response = await call_next(request)
        if request.method == "GET" and response.status_code == 200:
            response.headers.setdefault("Cache-Control", f"public, max-age={CACHE_SECONDS}")
        return response

    return app


app = create_app()
