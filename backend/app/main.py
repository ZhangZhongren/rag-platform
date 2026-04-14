import asyncio
from contextlib import asynccontextmanager

from fastapi import APIRouter, Depends, FastAPI
from starlette.middleware.cors import CORSMiddleware
from starlette.staticfiles import StaticFiles

from app.api.deps import get_current_user
from app.api.v1.auth import admin_users_router, current_user_router, login_router
from app.api.v1.chat import router as chat_router
from app.api.v1.rag_profile import router as rag_profile_router
from app.api.v1.configs import router as config_router
from app.api.v1.document_libraries import router as document_libraries_router
from app.api.v1.documents import router as documents_router
from app.api.v1.health import router as health_router
from app.api.v1.ingestion import router as ingestion_router
from app.api.v1.knowledge_bases import router as knowledge_bases_router
from app.api.v1.retrieval import router as retrieval_router
from app.api.v1.tenants import router as tenants_router
from app.core.config import ROOT_DIR, get_settings
from app.core.logging import configure_logging
from app.core.middleware.request_id import RequestIDMiddleware
from app.core.middleware.tenant_context import TenantContextMiddleware
from app.db.bootstrap import ensure_bootstrap_admin_user, ensure_database_schema, upgrade_database_to_head

WEB_MINIMAL_DIR = ROOT_DIR / "web" / "minimal"
ADMIN_UI_DIST = ROOT_DIR / "frontend" / "dist"


@asynccontextmanager
async def lifespan(_: FastAPI):
    await ensure_database_schema()
    await asyncio.to_thread(upgrade_database_to_head)
    await ensure_bootstrap_admin_user()
    get_settings().upload_dir.mkdir(parents=True, exist_ok=True)
    yield


def create_app() -> FastAPI:
    configure_logging()
    settings = get_settings()

    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )
    app.add_middleware(RequestIDMiddleware)
    app.add_middleware(TenantContextMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    protected = APIRouter(dependencies=[Depends(get_current_user)])
    protected.include_router(config_router)
    protected.include_router(tenants_router)
    protected.include_router(knowledge_bases_router)
    protected.include_router(document_libraries_router)
    protected.include_router(documents_router)
    protected.include_router(ingestion_router)
    protected.include_router(retrieval_router)
    protected.include_router(chat_router)
    protected.include_router(rag_profile_router)

    app.include_router(health_router, prefix=settings.api_prefix)
    app.include_router(login_router, prefix=settings.api_prefix)
    app.include_router(current_user_router, prefix=settings.api_prefix)
    app.include_router(admin_users_router, prefix=settings.api_prefix)
    app.include_router(protected, prefix=settings.api_prefix)
    if WEB_MINIMAL_DIR.is_dir():
        app.mount(
            "/ui",
            StaticFiles(directory=str(WEB_MINIMAL_DIR), html=True),
            name="minimal_ui",
        )
    if ADMIN_UI_DIST.is_dir():
        app.mount(
            "/admin",
            StaticFiles(directory=str(ADMIN_UI_DIST), html=True),
            name="admin_ui",
        )
    return app


app = create_app()
