"""CivicFix AI C6 Backend Routes Package"""
from .dashboard import router as dashboard_router
from .tasks import router as tasks_router
from .reviews import router as reviews_router
from .reviewers import router as reviewers_router
from .reports import router as reports_router
from .images import router as images_router
from .system import router as system_router

__all__ = [
    "dashboard_router",
    "tasks_router",
    "reviews_router",
    "reviewers_router",
    "reports_router",
    "images_router",
    "system_router"
]

