import uuid
from datetime import datetime
from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.models.settlement import SettlementStatus


class MemberBalanceResponse(BaseModel):
    user_id: uuid.UUID
    email: EmailStr
    net_balance_paise: int


class GroupBalancesResponse(BaseModel):
    group_id: uuid.UUID
    balances: list[MemberBalanceResponse]


class SettlementCreate(BaseModel):
    payer_id: uuid.UUID | None = None  # Defaults to logged-in user
    payee_id: uuid.UUID
    amount_paise: int = Field(gt=0)
    status: SettlementStatus = SettlementStatus.COMPLETED
    external_ref: str | None = Field(default=None, max_length=255)


class SettlementResponse(BaseModel):
    id: uuid.UUID
    group_id: uuid.UUID
    payer_id: uuid.UUID
    payee_id: uuid.UUID
    amount_paise: int
    status: SettlementStatus
    external_ref: str | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class SimplifiedTransferResponse(BaseModel):
    from_user_id: uuid.UUID
    from_email: EmailStr
    to_user_id: uuid.UUID
    to_email: EmailStr
    amount_paise: int


class SimplifiedDebtsResponse(BaseModel):
    group_id: uuid.UUID
    transaction_count: int
    transfers: list[SimplifiedTransferResponse]