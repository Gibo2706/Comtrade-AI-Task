from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from src.api.dependencies import get_repository
from src.api.schemas import (
    ConversationCreateRequest,
    ConversationMessagesResponse,
    ConversationResponse,
    DeleteConversationResponse,
)
from src.storage.models import ConversationCreate
from src.storage.repositories import AppRepository


router = APIRouter(prefix="/conversations", tags=["conversations"])


@router.post("", response_model=ConversationResponse)
async def create_conversation(
    request: ConversationCreateRequest,
    repository: AppRepository = Depends(get_repository),
) -> ConversationResponse:
    return ConversationResponse(
        **repository.create_conversation(ConversationCreate(title=request.title)).__dict__
    )


@router.get("/{conversation_id}", response_model=ConversationResponse)
async def get_conversation(
    conversation_id: str,
    repository: AppRepository = Depends(get_repository),
) -> ConversationResponse:
    conversation = repository.get_conversation(conversation_id)
    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return ConversationResponse(**conversation.__dict__)


@router.get("/{conversation_id}/messages", response_model=ConversationMessagesResponse)
async def get_conversation_messages(
    conversation_id: str,
    repository: AppRepository = Depends(get_repository),
) -> ConversationMessagesResponse:
    if repository.get_conversation(conversation_id) is None:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    messages = repository.list_conversation_messages(conversation_id)
    return ConversationMessagesResponse(
        conversation_id=conversation_id,
        messages=[message.__dict__ for message in messages],
    )


@router.delete("/{conversation_id}", response_model=DeleteConversationResponse)
async def delete_conversation(
    conversation_id: str,
    repository: AppRepository = Depends(get_repository),
) -> DeleteConversationResponse:
    deleted = repository.delete_conversation(conversation_id)
    return DeleteConversationResponse(conversation_id=conversation_id, deleted=deleted)
