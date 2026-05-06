from fastapi import FastAPI

from app.api.routes.clientPortal import router as clientPortalRouter
from app.api.routes.health import router as healthRouter
from app.api.routes.parseDocument import router as parseDocumentRouter
from app.core.config import settings
from app.core.logging import configureLogging


configureLogging(
    settings.logLevel,
)


app = FastAPI(
    title=settings.appName,
    version=settings.appVersion,
)

app.include_router(
    healthRouter,
)
app.include_router(
    parseDocumentRouter,
)
app.include_router(
    clientPortalRouter,
)
