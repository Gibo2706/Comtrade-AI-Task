from __future__ import annotations

from fastapi import APIRouter, Depends

from src.api.dependencies import get_repository
from src.api.schemas import StatsResponse
from src.storage.repositories import AppRepository


router = APIRouter()


@router.get("/stats", response_model=StatsResponse)
async def stats(repository: AppRepository = Depends(get_repository)) -> StatsResponse:
    return StatsResponse(**repository.get_stats().to_dict())
