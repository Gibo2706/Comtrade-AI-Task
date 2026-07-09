from __future__ import annotations

from fastapi import APIRouter, Depends

from src.api.dependencies import HealthStatus, get_health_checker
from src.api.schemas import HealthResponse


router = APIRouter()


@router.get("/health", response_model=HealthResponse)
async def health(
    health_status: HealthStatus = Depends(get_health_checker),
) -> HealthResponse:
    return HealthResponse(**health_status)
