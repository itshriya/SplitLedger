import uuid
from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import get_current_user, require_group_member
from app.models.expense import Expense, ExpenseSplit
from app.models.group import GroupMember
from app.models.system import IdempotencyKey
from app.models.user import User
from app.schemas.expense import ExpenseCreate, ExpenseResponse, ExpenseSplitResponse
from app.services.split_engine import SplitCalculationError, calculate_splits

router = APIRouter(prefix="/groups/{group_id}/expenses", tags=["Expenses"])


@router.post("", response_model=ExpenseResponse, status_code=status.HTTP_201_CREATED)
async def create_expense(
    group_id: uuid.UUID,
    payload: ExpenseCreate,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key", max_length=255),
    current_user: User = Depends(get_current_user),
    _: GroupMember = Depends(require_group_member),
    db: AsyncSession = Depends(get_db),
):
    # 1. Idempotency check: if this user already used this key, replay the stored response
    if idempotency_key:
        existing_key_res = await db.execute(
            select(IdempotencyKey).where(
                IdempotencyKey.key == idempotency_key,
                IdempotencyKey.user_id == current_user.id,
            )
        )
        existing_key = existing_key_res.scalar_one_or_none()
        if existing_key is not None:
            return JSONResponse(
                content=existing_key.response_body,
                status_code=existing_key.status_code,
            )

    # 2. Calculate exact paise splits using our pure split engine
    try:
        computed_splits = calculate_splits(
            total_paise=payload.total_paise,
            split_type=payload.split_type,
            splits=payload.splits,
        )
    except SplitCalculationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        )

    # 3. Verify payer and all split participants belong to this group
    payer_id = payload.paid_by or current_user.id
    required_member_ids = set(computed_splits.keys()) | {payer_id}

    members_res = await db.execute(
        select(GroupMember.user_id).where(
            GroupMember.group_id == group_id,
            GroupMember.user_id.in_(required_member_ids),
        )
    )
    valid_member_ids = set(members_res.scalars().all())
    invalid_ids = required_member_ids - valid_member_ids
    if invalid_ids:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Users are not members of this group: {[str(uid) for uid in invalid_ids]}",
        )

    # 4. Insert expense, splits, and idempotency record atomically in ONE transaction
    expense = Expense(
    group_id=group_id,
    paid_by=payer_id,
    total_paise=payload.total_paise,
    category=payload.category.upper(),
    receipt_file_id=payload.receipt_file_id,
    receipt_path=payload.receipt_path,
)
    db.add(expense)
    await db.flush()  # Generates expense.id and created_at without committing yet

    split_rows = [
        ExpenseSplit(
            expense_id=expense.id,
            user_id=uid,
            owed_paise=owed,
        )
        for uid, owed in computed_splits.items()
    ]
    db.add_all(split_rows)

    response_model = ExpenseResponse(
        id=expense.id,
        group_id=expense.group_id,
        paid_by=expense.paid_by,
        total_paise=expense.total_paise,
        category=expense.category,
        created_at=expense.created_at,
        receipt_file_id=expense.receipt_file_id,
        receipt_path=expense.receipt_path,
        splits=[
            ExpenseSplitResponse(user_id=row.user_id, owed_paise=row.owed_paise)
            for row in split_rows
        ],
    )

    if idempotency_key:
        db.add(
            IdempotencyKey(
                key=idempotency_key,
                user_id=current_user.id,
                response_body=response_model.model_dump(mode="json"),
                status_code=status.HTTP_201_CREATED,
            )
        )

    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        # Handles simultaneous duplicate requests racing on the same Idempotency-Key
        if idempotency_key:
            replay_res = await db.execute(
                select(IdempotencyKey).where(
                    IdempotencyKey.key == idempotency_key,
                    IdempotencyKey.user_id == current_user.id,
                )
            )
            replay = replay_res.scalar_one_or_none()
            if replay is not None:
                return JSONResponse(
                    content=replay.response_body,
                    status_code=replay.status_code,
                )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Could not create expense due to a database constraint conflict",
        )

    return response_model


@router.get("", response_model=list[ExpenseResponse])
async def list_group_expenses(
    group_id: uuid.UUID,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    _: GroupMember = Depends(require_group_member),
    db: AsyncSession = Depends(get_db),
):
    expenses_res = await db.execute(
        select(Expense)
        .where(Expense.group_id == group_id)
        .order_by(Expense.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    expenses = expenses_res.scalars().all()
    if not expenses:
        return []

    # Batch-fetch all splits in ONE query (prevents N+1 queries)
    expense_ids = [e.id for e in expenses]
    splits_res = await db.execute(
        select(ExpenseSplit).where(ExpenseSplit.expense_id.in_(expense_ids))
    )
    splits_by_expense: dict[uuid.UUID, list[ExpenseSplitResponse]] = {
        eid: [] for eid in expense_ids
    }
    for s in splits_res.scalars().all():
        splits_by_expense[s.expense_id].append(
            ExpenseSplitResponse(user_id=s.user_id, owed_paise=s.owed_paise)
        )

    return [
        ExpenseResponse(
            id=e.id,
            group_id=e.group_id,
            paid_by=e.paid_by,
            total_paise=e.total_paise,
            category=e.category,
            created_at=e.created_at,
            splits=splits_by_expense[e.id],
            receipt_file_id=e.receipt_file_id,
            receipt_path=e.receipt_path,
        )
        for e in expenses
    ]