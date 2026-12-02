"""Admin controllers package."""

from app.controllers.admin.auth import router as auth_router
from app.controllers.admin.agents import router as agents_router
from app.controllers.admin.config import router as config_router
from app.controllers.admin.contacts import router as contacts_router
from app.controllers.admin.media import router as media_router
from app.controllers.admin.personas import router as personas_router
from app.controllers.admin.tools import router as tools_router
from app.controllers.admin.waha import router as waha_router

__all__ = [
    "auth_router",
    "agents_router",
    "config_router",
    "contacts_router",
    "media_router",
    "personas_router",
    "tools_router",
    "waha_router",
]
