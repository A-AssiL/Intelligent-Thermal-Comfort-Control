"""FastAPI application entry point.

Run from the project root with::

    python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000

The API lives under ``/api``; the static dashboard is served at ``/`` and the
interactive Swagger documentation at ``/docs``.
"""
from __future__ import annotations

import logging
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from . import __version__
from .api import configuration, simulation
from .config import PROJECT_ROOT

FRONTEND_DIR: Path = PROJECT_ROOT / "frontend"

#: Local development origins only (backend-served UI is same-origin and needs no CORS).
ALLOWED_ORIGINS: list[str] = [
    "http://localhost:8000",
    "http://127.0.0.1:8000",
    "http://localhost:5500",
    "http://127.0.0.1:5500",
    "http://localhost:8080",
    "http://127.0.0.1:8080",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "null",  # allows opening frontend/index.html directly from disk during development
]

logger = logging.getLogger("thermal_comfort.api")

API_DESCRIPTION = """
Backend for the **Intelligent Thermal Comfort Control** engineering mini-project.

* One-zone lumped-capacitance thermal model integrated with Forward Euler
* Conventional thermostat with hysteresis (baseline)
* Occupancy-aware rule-based controller with analytical preheating
* Energy, comfort and heater-usage metrics
* Physical model validation, time-step sensitivity and robustness experiments

All physical and controller parameters are validated with Pydantic; invalid
configurations are rejected with HTTP 422 and a structured error list.
"""


def create_app() -> FastAPI:
    """Application factory (used by uvicorn and by the automated API tests)."""
    app = FastAPI(
        title="Intelligent Thermal Comfort Control API",
        description=API_DESCRIPTION,
        version=__version__,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=ALLOWED_ORIGINS,
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type"],
    )

    @app.exception_handler(RequestValidationError)
    async def request_validation_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
        errors: list[dict[str, str]] = []
        for error in exc.errors():
            location = ".".join(
                str(part) for part in error.get("loc", ()) if part not in ("body", "query", "path")
            )
            errors.append({"field": location or "request", "message": str(error.get("msg", "Invalid value"))})
        summary = "; ".join(f"{item['field']}: {item['message']}" for item in errors[:5])
        return JSONResponse(
            status_code=422,
            content={"detail": f"Invalid request: {summary or 'validation failed'}", "errors": errors},
        )

    @app.exception_handler(ValueError)
    async def value_error_handler(_: Request, exc: ValueError) -> JSONResponse:
        return JSONResponse(status_code=400, content={"detail": str(exc) or "Invalid input."})

    @app.exception_handler(FileNotFoundError)
    async def file_not_found_handler(_: Request, exc: FileNotFoundError) -> JSONResponse:
        logger.error("Required configuration file missing: %s", exc)
        return JSONResponse(
            status_code=500,
            content={"detail": "A required configuration file is missing on the server."},
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        # Log the full error on the server console, but never expose tracebacks to users.
        logger.exception("Unhandled error while processing %s %s", request.method, request.url.path)
        return JSONResponse(
            status_code=500,
            content={
                "detail": "Internal server error while processing the request. Check the backend console for details."
            },
        )

    app.include_router(configuration.router)
    app.include_router(simulation.router)

    # Serve the frontend (HTML/CSS/JS) from the same origin when the folder exists.
    if FRONTEND_DIR.is_dir():
        app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")

    return app


app = create_app()
