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
    paid_by: uuid.UUID | None = None  # Defaults to logged-in user if omitted
    total_paise: int = Field(gt=0)
    category: str = Field(default="GENERAL", min_length=1, max_length=60)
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
    created_at: datetime
    splits: list[ExpenseSplitResponse]

    model_config = ConfigDict(from_attributes=True)