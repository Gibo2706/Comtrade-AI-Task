from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from src.api.dependencies import get_repository
from src.api.schemas import (
    BusinessRequestCreateRequest,
    BusinessRequestCreateResponse,
    BusinessRequestResponse,
)
from src.storage.models import BusinessRequestCreate, BusinessRequestRecord
from src.storage.repositories import AppRepository


router = APIRouter()


@router.post("/requests", response_model=BusinessRequestCreateResponse)
async def create_business_request(
    request: BusinessRequestCreateRequest,
    repository: AppRepository = Depends(get_repository),
) -> BusinessRequestCreateResponse:
    if request.source_ask_run_id and repository.get_ask_run(request.source_ask_run_id) is None:
        raise HTTPException(status_code=404, detail="source_ask_run_id was not found")

    record = repository.create_business_request(
        BusinessRequestCreate(
            request_type=request.request_type,
            requester_name=request.requester_name,
            requester_email=request.requester_email,
            title=request.title,
            description=request.description,
            priority=request.priority,
            source_ask_run_id=request.source_ask_run_id,
            metadata=request.metadata,
        )
    )
    return BusinessRequestCreateResponse(request_id=record.id, status=record.status)


@router.get("/requests/{request_id}", response_model=BusinessRequestResponse)
async def get_business_request(
    request_id: str,
    repository: AppRepository = Depends(get_repository),
) -> BusinessRequestResponse:
    record = repository.get_business_request(request_id)
    if record is None:
        raise HTTPException(status_code=404, detail="request_id was not found")
    return _response_from_record(record)


def _response_from_record(record: BusinessRequestRecord) -> BusinessRequestResponse:
    return BusinessRequestResponse(
        id=record.id,
        request_type=record.request_type,
        requester_name=record.requester_name,
        requester_email=record.requester_email,
        title=record.title,
        description=record.description,
        priority=record.priority,
        status=record.status,
        source_ask_run_id=record.source_ask_run_id,
        metadata=record.metadata,
        created_at=record.created_at,
        updated_at=record.updated_at,
    )
