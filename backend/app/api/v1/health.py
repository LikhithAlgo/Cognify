from fastapi import APIRouter
from pydantic import BaseModel

from app.core.config import get_settings

router = APIRouter(tags=["Health"])


class HealthResponse(BaseModel):
    """Schema for the health-check endpoint."""

    status: str
    version: str


@router.get("/health", response_model=HealthResponse, summary="Service Health Check")
async def health_check() -> HealthResponse:
    """Return service health status and configured application version."""
    settings = get_settings()
    return HealthResponse(status="ok", version=settings.APP_VERSION)
