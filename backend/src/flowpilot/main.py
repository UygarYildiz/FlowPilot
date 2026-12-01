from fastapi import APIRouter, FastAPI
from starlette.middleware.sessions import SessionMiddleware

from flowpilot.api.deps import current_user, get_db
from flowpilot.api.panel import mount_panel
from flowpilot.api.routes import router
from flowpilot.bootstrap import get_plugin_routers
from flowpilot.config import get_settings
from flowpilot.core.crypto import warn_if_default_encryption_key
from flowpilot.core.registry import PluginApiDeps
from flowpilot.core.webhooks import validate_webhook_settings

SESSION_MAX_AGE = 12 * 60 * 60  # 12 saat


def create_app() -> FastAPI:
    settings = get_settings()
    settings.validate_outbound_config()
    validate_webhook_settings(settings)
    warn_if_default_encryption_key(env=settings.env, encryption_key=settings.encryption_key)
    app = FastAPI(title="FlowPilot")
    # İmzalı çerezde yalnızca kullanıcı kimliği tutulur.
    app.add_middleware(
        SessionMiddleware,
        secret_key=settings.secret_key,
        session_cookie="flowpilot_session",
        max_age=SESSION_MAX_AGE,
        same_site="lax",
        https_only=settings.env == "production",
    )
    app.include_router(router)
    for plugin_router in get_plugin_routers(
        PluginApiDeps(get_db=get_db, get_current_user=current_user)
    ):
        assert isinstance(plugin_router, APIRouter)
        app.include_router(plugin_router)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "env": settings.env}

    if settings.panel_dir.strip():
        mount_panel(app, settings.panel_dir.strip())

    return app


app = create_app()
