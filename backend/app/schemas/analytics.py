import uuid
from pydantic import BaseModel, EmailStr


class MonthlyTrendPoint(BaseModel):
    month: str
    monthly_total_paise: int
    cumulative_total_paise: int
    prev_month_paise: int | None
    mom_delta_paise: int | None


class CategoryBreakdownItem(BaseModel):
    category: str
    expense_count: int
    total_paise: int
    spend_rank: int
    pct_of_total: float


class TopPayerItem(BaseModel):
    user_id: uuid.UUID
    email: EmailStr
    expense_count: int
    total_paid_paise: int
    payer_rank: int


class GroupAnalyticsResponse(BaseModel):
    group_id: uuid.UUID
    monthly_trend: list[MonthlyTrendPoint]
    category_breakdown: list[CategoryBreakdownItem]
    top_payers: list[TopPayerItem]