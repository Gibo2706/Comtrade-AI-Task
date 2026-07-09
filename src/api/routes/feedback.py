from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from src.api.dependencies import get_repository
from src.api.schemas import FeedbackRequest, FeedbackResponse
from src.storage.models import FeedbackCreate
from src.storage.repositories import AppRepository


router = APIRouter()


@router.post("/feedback", response_model=FeedbackResponse)
async def create_feedback(
    request: FeedbackRequest,
    repository: AppRepository = Depends(get_repository),
) -> FeedbackResponse:
    if request.ask_run_id and repository.get_ask_run(request.ask_run_id) is None:
        raise HTTPException(status_code=404, detail="ask_run_id was not found")

    record = repository.create_feedback(
        FeedbackCreate(
            ask_run_id=request.ask_run_id,
            rating=request.rating,
            reason=request.reason,
            comment=request.comment,
        )
    )
    return FeedbackResponse(feedback_id=record.id, status="stored")
