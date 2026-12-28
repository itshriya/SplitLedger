import uuid
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.expense import Expense, ExpenseSplit
from app.models.group import GroupMember
from app.models.settlement import Settlement, SettlementStatus
from app.models.user import User


async def compute_group_balances(
    db: AsyncSession, group_id: uuid.UUID
) -> list[dict]:
    """
    Computes net_balance_paise for every member of a group.
    Only COMPLETED settlements affect balances.
    """
    # 1. Fetch all group members
    members_res = await db.execute(
        select(GroupMember.user_id, User.email)
        .join(User, User.id == GroupMember.user_id)
        .where(GroupMember.group_id == group_id)
    )
    members = members_res.all()
    balances: dict[uuid.UUID, int] = {uid: 0 for uid, _ in members}
    emails: dict[uuid.UUID, str] = {uid: email for uid, email in members}

    # 2. Add total paid per user
    paid_res = await db.execute(
        select(Expense.paid_by, func.coalesce(func.sum(Expense.total_paise), 0))
        .where(Expense.group_id == group_id)
        .group_by(Expense.paid_by)
    )
    for uid, total_paid in paid_res.all():
        if uid in balances:
            balances[uid] += int(total_paid)

    # 3. Subtract total owed per user
    owed_res = await db.execute(
        select(ExpenseSplit.user_id, func.coalesce(func.sum(ExpenseSplit.owed_paise), 0))
        .join(Expense, Expense.id == ExpenseSplit.expense_id)
        .where(Expense.group_id == group_id)
        .group_by(ExpenseSplit.user_id)
    )
    for uid, total_owed in owed_res.all():
        if uid in balances:
            balances[uid] -= int(total_owed)

    # 4. Add completed settlements paid by user
    settled_out_res = await db.execute(
        select(Settlement.payer_id, func.coalesce(func.sum(Settlement.amount_paise), 0))
        .where(
            Settlement.group_id == group_id,
            Settlement.status == SettlementStatus.COMPLETED,
        )
        .group_by(Settlement.payer_id)
    )
    for uid, settled_out in settled_out_res.all():
        if uid in balances:
            balances[uid] += int(settled_out)

    # 5. Subtract completed settlements received by user
    settled_in_res = await db.execute(
        select(Settlement.payee_id, func.coalesce(func.sum(Settlement.amount_paise), 0))
        .where(
            Settlement.group_id == group_id,
            Settlement.status == SettlementStatus.COMPLETED,
        )
        .group_by(Settlement.payee_id)
    )
    for uid, settled_in in settled_in_res.all():
        if uid in balances:
            balances[uid] -= int(settled_in)

    return [
        {
            "user_id": uid,
            "email": emails[uid],
            "net_balance_paise": balances[uid],
        }
        for uid in balances
    ]