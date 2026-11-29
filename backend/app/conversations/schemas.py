from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.planner.schemas import PlanProposal


class ConversationCreate(BaseModel):
    title: str = Field(default="New conversation", min_length=1, max_length=200)


class ConversationUpdate(BaseModel):
    title: str = Field(min_length=1, max_length=200)


class ConversationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    created_at: datetime
    updated_at: datetime


class MessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    role: str
    content: str
    model: str | None
    created_at: datetime


class ChatRequest(BaseModel):
    content: str = Field(min_length=1, max_length=4000)


class ChatResponse(BaseModel):
    user_message: MessageResponse
    assistant_message: MessageResponse
    proposal: PlanProposal


class ConversationDetailResponse(ConversationResponse):
    messages: list[MessageResponse]
