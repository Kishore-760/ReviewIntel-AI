from fastapi import APIRouter

from app.api.v1.endpoints.analyses import router as analyses_router
from app.api.v1.endpoints.auth import router as auth_router
from app.api.v1.endpoints.comparisons import router as comparisons_router
from app.api.v1.endpoints.health import router as health_router

api_router = APIRouter()
api_router.include_router(health_router)
api_router.include_router(auth_router)
api_router.include_router(analyses_router)
api_router.include_router(comparisons_router)
