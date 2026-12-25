import uuid
from datetime import datetime
from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.models.group import GroupRole


class GroupCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)


class GroupMemberResponse(BaseModel):
    user_id: uuid.UUID
    email: EmailStr
    role: GroupRole
    joined_at: datetime


class GroupResponse(BaseModel):
    id: uuid.UUID
    name: str
    created_by: uuid.UUID

    model_config = ConfigDict(from_attributes=True)


class GroupDetailResponse(GroupResponse):
    members: list[GroupMemberResponse]


class InviteTokenResponse(BaseModel):
    invite_token: str
    expires_in_hours: int


class GroupJoinRequest(BaseModel):
    invite_token: str