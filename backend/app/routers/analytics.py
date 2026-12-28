import uuid
from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import require_group_member
from app.models.group import GroupMember
from app.schemas.analytics import (
    CategoryBreakdownItem,
    GroupAnalyticsResponse,
    MonthlyTrendPoint,
    TopPayerItem,
)

router = APIRouter(prefix="/groups/{group_id}/analytics", tags=["Analytics"])

MONTHLY_TREND_SQL = text("""
    WITH monthly_totals AS (
        SELECT
            DATE_TRUNC('month', created_at) AS month_bucket,
            SUM(total_paise)::BIGINT AS monthly_total_paise
        FROM expenses
        WHERE group_id = :group_id
        GROUP BY DATE_TRUNC('month', created_at)
    )
    SELECT
        TO_CHAR(month_bucket, 'YYYY-MM') AS month,
        monthly_total_paise,
        SUM(monthly_total_paise) OVER (ORDER BY month_bucket)::BIGINT AS cumulative_total_paise,
        LAG(monthly_total_paise) OVER (ORDER BY month_bucket)::BIGINT AS prev_month_paise,
        (monthly_total_paise - LAG(monthly_total_paise) OVER (ORDER BY month_bucket))::BIGINT AS mom_delta_paise
    FROM monthly_totals
    ORDER BY month_bucket;
""")

CATEGORY_BREAKDOWN_SQL = text("""
    WITH category_totals AS (
        SELECT
            category,
            COUNT(*)::INT AS expense_count,
            SUM(total_paise)::BIGINT AS total_paise
        FROM expenses
        WHERE group_id = :group_id
        GROUP BY category
    )
    SELECT
        category,
        expense_count,
        total_paise,
        RANK() OVER (ORDER BY total_paise DESC)::INT AS spend_rank,
        ROUND(
            (total_paise * 100.0) / NULLIF(SUM(total_paise) OVER (), 0),
            2
        )::FLOAT AS pct_of_total
    FROM category_totals
    ORDER BY spend_rank, category;
""")

TOP_PAYERS_SQL = text("""
    WITH payer_totals AS (
        SELECT
            e.paid_by AS user_id,
            u.email,
            COUNT(*)::INT AS expense_count,
            SUM(e.total_paise)::BIGINT AS total_paid_paise
        FROM expenses e
        JOIN users u ON u.id = e.paid_by
        WHERE e.group_id = :group_id
        GROUP BY e.paid_by, u.email
    )
    SELECT
        user_id,
        email,
        expense_count,
        total_paid_paise,
        RANK() OVER (ORDER BY total_paid_paise DESC)::INT AS payer_rank
    FROM payer_totals
    ORDER BY payer_rank, email;
""")


@router.get("", response_model=GroupAnalyticsResponse)
async def get_group_analytics(
    group_id: uuid.UUID,
    _: GroupMember = Depends(require_group_member),
    db: AsyncSession = Depends(get_db),
):
    params = {"group_id": group_id}

    monthly_rows = (await db.execute(MONTHLY_TREND_SQL, params)).mappings().all()
    category_rows = (await db.execute(CATEGORY_BREAKDOWN_SQL, params)).mappings().all()
    payer_rows = (await db.execute(TOP_PAYERS_SQL, params)).mappings().all()

    return GroupAnalyticsResponse(
        group_id=group_id,
        monthly_trend=[MonthlyTrendPoint(**row) for row in monthly_rows],
        category_breakdown=[CategoryBreakdownItem(**row) for row in category_rows],
        top_payers=[TopPayerItem(**row) for row in payer_rows],
    )