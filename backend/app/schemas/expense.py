import enum
import uuid
from datetime import datetime
from decimal import Decimal
from pydantic import BaseModel, ConfigDict, Field


class SplitType(str, enum.Enum):
    EQUAL = "EQUAL"
    EXACT = "EXACT"
    PERCENTAGE = "PERCENTAGE"


class SplitInput(BaseModel):
    user_id: uuid.UUID
    owed_paise: int | None = Field(default=None, ge=0)
    percentage: Decimal | None = Field(default=None, ge=Decimal("0"), le=Decimal("100"))


class ExpenseCreate(BaseModel):
    paid_by: uuid.UUID | None = None
    total_paise: int = Field(gt=0)
    category: str = Field(default="GENERAL", min_length=1, max_length=60)
    receipt_file_id: str | None = Field(default=None, max_length=255)
    receipt_path: str | None = Field(default=None, max_length=500)
    split_type: SplitType
    splits: list[SplitInput] = Field(min_length=1)


class ExpenseSplitResponse(BaseModel):
    user_id: uuid.UUID
    owed_paise: int

    model_config = ConfigDict(from_attributes=True)


class ExpenseResponse(BaseModel):
    id: uuid.UUID
    group_id: uuid.UUID
    paid_by: uuid.UUID
    total_paise: int
    category: str
    receipt_file_id: str | None = None
    receipt_path: str | None = None
    created_at: datetime
    splits: list[ExpenseSplitResponse]

    model_config = ConfigDict(from_attributes=True)


class UploadAuthResponse(BaseModel):
    token: str
    expire: int
    signature: str
    public_key: str
    url_endpoint: str


class ReceiptAttachRequest(BaseModel):
    receipt_file_id: str = Field(min_length=1, max_length=255)
    receipt_path: str = Field(min_length=1, max_length=500)


class ReceiptUrlResponse(BaseModel):
    expense_id: uuid.UUID
    receipt_url: str
    expires_in_seconds: int