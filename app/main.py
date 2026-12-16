import logging
from contextlib import asynccontextmanager

from alembic import command
from alembic.config import Config
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, RedirectResponse
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException
from starlette.middleware.gzip import GZipMiddleware
from starlette.middleware.sessions import SessionMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.staticfiles import StaticFiles

from .config import ROOT, get_settings
from .database import make_database
from .models import Appointment
from .presentation import page
from .routers import admin, appointments, pages, services

log = logging.getLogger(__name__)
ERRORS = {403: "Access denied", 404: "Page not found", 500: "Something went wrong", 429: "Too many attempts"}

def migrate(engine):
    config = Config(str(ROOT / "alembic.ini"))
    with engine.connect() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "head")

class AccessLogFilter(logging.Filter):
    def filter(self, record):
        # Uvicorn's access arguments include the complete path and query string.
        if isinstance(record.args, tuple) and len(record.args) >= 3:
            path = str(record.args[2]).split("?", 1)[0]
            if path.startswith(("/admin", "/api/appointments", "/appointment/whatsapp")):
                return False
            record.args = (*record.args[:2], path, *record.args[3:])
        return True

def create_app(settings=None):
    settings = settings or get_settings()
    engine, sessions = make_database(settings.database_url)
    production = settings.app_env == "production"

    @asynccontextmanager
    async def lifespan(application):
        access_log = logging.getLogger("uvicorn.access")
        access_filter = AccessLogFilter()
        access_log.addFilter(access_filter)
        try:
            if not production:
                migrate(engine)
            yield
        finally:
            access_log.removeFilter(access_filter)
            engine.dispose()

    application = FastAPI(
        title="Jishnu Health Centre", lifespan=lifespan,
        docs_url=None, redoc_url=None,
        openapi_url=None if production else "/openapi.json",
    )
    application.state.settings = settings
    application.state.sessions = sessions
    application.state.engine = engine
    application.add_middleware(SessionMiddleware, secret_key=settings.secret_key, same_site="lax",
                               session_cookie="jhc_session", max_age=settings.session_minutes * 60,
                               https_only=settings.secure_cookies)
    application.add_middleware(GZipMiddleware, minimum_size=1024)
    if production or settings.allowed_hosts:
        hosts = [item.strip() for item in settings.allowed_hosts.split(",") if item.strip()]
        application.add_middleware(TrustedHostMiddleware, allowed_hosts=hosts or [settings.base_url.host])

    @application.middleware("http")
    async def security_headers(request: Request, call_next):
        path = request.url.path
        if production and request.url.scheme != "https" and path != "/health":
            if request.method in {"GET", "HEAD"}:
                query = f"?{request.url.query}" if request.url.query else ""
                response = RedirectResponse(settings.origin + path + query, status_code=308)
            else:
                response = await render_error(request, 403)
        elif path.startswith("/static/images/clinic/") and not (settings.demo_mode or settings.clinic_media_approved):
            response = page(request, "errors/error.html", status_code=404, page_title=ERRORS[404], crumbs=[], code=404)
        else:
            try:
                response = await call_next(request)
            except Exception:
                # Exception strings and parameters can include sensitive submitted values.
                log.error("An unhandled application error occurred.")
                response = await render_error(request, 500)
        headers = response.headers
        headers["X-Content-Type-Options"] = "nosniff"
        consultation_form = getattr(request.state, "consultation_form", False)
        consultation_request = consultation_form or path == "/appointment/whatsapp"
        headers["Referrer-Policy"] = "no-referrer" if consultation_request else "strict-origin-when-cross-origin"
        headers["X-Frame-Options"] = "DENY"
        headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
        form_targets = "'self'"
        if consultation_form:
            form_targets += " https://wa.me https://api.whatsapp.com https://web.whatsapp.com"
        headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self'; font-src 'self'; "
            "img-src 'self' data:; connect-src 'self'; frame-src https://www.google.com https://maps.google.com; "
            f"frame-ancestors 'none'; base-uri 'none'; object-src 'none'; form-action {form_targets}"
        )
        if settings.secure_cookies:
            headers["Strict-Transport-Security"] = "max-age=31536000"
        if settings.demo_mode or not settings.indexing_enabled or path.startswith("/admin"):
            headers["X-Robots-Tag"] = "noindex, nofollow"
        if path.startswith(("/admin", "/appointment", "/api/appointments")) or response.status_code >= 400:
            headers["Cache-Control"] = "no-store"
        elif path.startswith("/static/"):
            headers["Cache-Control"] = "public, max-age=86400"
        return response

    async def render_error(request, status, detail=None, headers=None):
        if request.url.path.startswith("/api/") and request.headers.get("content-type", "").split(";")[0] == "application/json":
            return JSONResponse({"detail": detail or ERRORS.get(status, "Request failed")}, status, headers=headers)
        response = page(request, "errors/error.html", status_code=status,
                        page_title=ERRORS.get(status, "Unable to complete your request"), crumbs=[], code=status,
                        detail=detail if status in {413, 415, 422, 429} else None)
        if headers:
            response.headers.update(headers)
        return response

    @application.exception_handler(HTTPException)
    async def http_error(request, error):
        return await render_error(request, error.status_code, error.detail, error.headers)

    @application.get("/health", tags=["operations"])
    def health():
        try:
            with engine.connect() as connection:
                connection.execute(select(Appointment.id).limit(1))
        except SQLAlchemyError:
            return JSONResponse({"status":"unavailable"}, status_code=503)
        return {"status":"ok"}

    for router in (pages.router, services.router, appointments.router, admin.router):
        application.include_router(router)
    application.mount("/static", StaticFiles(directory=ROOT / "app" / "static"), name="static")
    return application

app = create_app()
