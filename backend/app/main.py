import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.database import init_db

logging.basicConfig(level=logging.INFO)

settings = get_settings()
_docs_url = "/docs" if settings.enable_api_docs else None
_redoc_url = "/redoc" if settings.enable_api_docs else None
_openapi_url = "/openapi.json" if settings.enable_api_docs else None

app = FastAPI(
    title="SimplifAI Property Management",
    description="MVP API for property deposit tracking",
    version="0.1.0",
    docs_url=_docs_url,
    redoc_url=_redoc_url,
    openapi_url=_openapi_url,
)

allowed_origins = [
    origin.strip()
    for origin in settings.cors_origins.split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_origin_regex=settings.cors_origin_regex or None,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def on_startup() -> None:
    """Create/migrate tables only — data is loaded via Data Import in the UI."""
    password = settings.admin_password.strip()
    if not password:
        logging.warning(
            "ADMIN_PASSWORD is empty. Admin login and database reset stay unavailable."
        )
    elif password == "change-me":
        logging.warning(
            "ADMIN_PASSWORD is still the example value. Set a real password in the environment."
        )
    init_db()


app.include_router(api_router, prefix="/api/v1")
