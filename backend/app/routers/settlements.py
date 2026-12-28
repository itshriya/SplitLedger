import uuid
from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import get_current_user, require_group_member
from app.models.group import GroupMember
from app.models.settlement import Settlement
from app.models.system import IdempotencyKey
from app.models.user import User
from app.schemas.settlement import (
    GroupBalancesResponse,
    MemberBalanceResponse,
    SettlementCreate,
    SettlementResponse,
    SimplifiedDebtsResponse,
    SimplifiedTransferResponse,
)
from app.services.debt_simplifier import simplify_debts
from app.services.balance import compute_group_balances

router = APIRouter(prefix="/groups/{group_id}", tags=["Balances & Settlements"])


@router.get("/balances", response_model=GroupBalancesResponse)
async def get_group_balances(
    group_id: uuid.UUID,
    _: GroupMember = Depends(require_group_member),
    db: AsyncSession = Depends(get_db),
):
    rows = await compute_group_balances(db, group_id)
    return GroupBalancesResponse(
        group_id=group_id,
        balances=[MemberBalanceResponse(**row) for row in rows],
    )


@router.post("/settlements", response_model=SettlementResponse, status_code=status.HTTP_201_CREATED)
async def create_settlement(
    group_id: uuid.UUID,
    payload: SettlementCreate,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key", max_length=255),
    current_user: User = Depends(get_current_user),
    _: GroupMember = Depends(require_group_member),
    db: AsyncSession = Depends(get_db),
):
    # 1. Idempotency check
    if idempotency_key:
        existing_res = await db.execute(
            select(IdempotencyKey).where(
                IdempotencyKey.key == idempotency_key,
                IdempotencyKey.user_id == current_user.id,
            )
        )
        existing = existing_res.scalar_one_or_none()
        if existing is not None:
            return JSONResponse(
                content=existing.response_body,
                status_code=existing.status_code,
            )

    payer_id = payload.payer_id or current_user.id
    if payer_id == payload.payee_id:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="payer_id and payee_id cannot be the same user",
        )

    # 2. Verify both payer and payee belong to the group
    members_res = await db.execute(
        select(GroupMember.user_id).where(
            GroupMember.group_id == group_id,
            GroupMember.user_id.in_({payer_id, payload.payee_id}),
        )
    )
    if len(set(members_res.scalars().all())) != 2:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Both payer and payee must be members of this group",
        )

    # 3. Insert settlement + idempotency record atomically
    settlement = Settlement(
        group_id=group_id,
        payer_id=payer_id,
        payee_id=payload.payee_id,
        amount_paise=payload.amount_paise,
        status=payload.status,
        external_ref=payload.external_ref,
    )
    db.add(settlement)
    await db.flush()

    response_model = SettlementResponse.model_validate(settlement)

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
            detail="Duplicate external_ref or constraint conflict",
        )

    return response_model


@router.get("/settlements", response_model=list[SettlementResponse])
async def list_group_settlements(
    group_id: uuid.UUID,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    _: GroupMember = Depends(require_group_member),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Settlement)
        .where(Settlement.group_id == group_id)
        .order_by(Settlement.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    return result.scalars().all()

@router.get("/simplified-debts", response_model=SimplifiedDebtsResponse)
async def get_simplified_debts(
    group_id: uuid.UUID,
    _: GroupMember = Depends(require_group_member),
    db: AsyncSession = Depends(get_db),
):
    balances = await compute_group_balances(db, group_id)
    transfers = simplify_debts(balances)
    return SimplifiedDebtsResponse(
        group_id=group_id,
        transaction_count=len(transfers),
        transfers=[SimplifiedTransferResponse(**t) for t in transfers],
    )