import uuid
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import get_current_user
from app.models.expense import Expense
from app.models.group import GroupMember
from app.models.user import User
from app.schemas.expense import (
    ReceiptAttachRequest,
    ReceiptUrlResponse,
    UploadAuthResponse,
)
from app.services.imagekit import (
    ImageKitConfigError,
    generate_signed_receipt_url,
    get_upload_auth_params,
)

router = APIRouter(prefix="/expenses", tags=["Receipts"])


async def _get_expense_for_member(
    expense_id: uuid.UUID,
    user_id: uuid.UUID,
    db: AsyncSession,
) -> Expense:
    """Fetches an expense and verifies the requesting user belongs to its group."""
    exp_res = await db.execute(select(Expense).where(Expense.id == expense_id))
    expense = exp_res.scalar_one_or_none()
    if expense is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Expense not found",
        )

    member_res = await db.execute(
        select(GroupMember).where(
            GroupMember.group_id == expense.group_id,
            GroupMember.user_id == user_id,
        )
    )
    if member_res.scalar_one_or_none() is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not a member of this expense's group",
        )

    return expense


@router.get("/upload-auth", response_model=UploadAuthResponse)
async def get_receipt_upload_auth(
    _: User = Depends(get_current_user),
):
    try:
        return UploadAuthResponse(**get_upload_auth_params())
    except ImageKitConfigError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        )


@router.patch("/{expense_id}/receipt", response_model=ReceiptUrlResponse)
async def attach_receipt(
    expense_id: uuid.UUID,
    payload: ReceiptAttachRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    expense = await _get_expense_for_member(expense_id, current_user.id, db)

    expense.receipt_file_id = payload.receipt_file_id
    expense.receipt_path = payload.receipt_path
    await db.commit()

    expires_in = 300
    try:
        signed_url = generate_signed_receipt_url(expense.receipt_path, expire_seconds=expires_in)
    except ImageKitConfigError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        )

    return ReceiptUrlResponse(
        expense_id=expense.id,
        receipt_url=signed_url,
        expires_in_seconds=expires_in,
    )


@router.get("/{expense_id}/receipt", response_model=ReceiptUrlResponse)
async def get_expense_receipt(
    expense_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    expense = await _get_expense_for_member(expense_id, current_user.id, db)

    if not expense.receipt_path:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No receipt attached to this expense",
        )

    expires_in = 300
    try:
        signed_url = generate_signed_receipt_url(expense.receipt_path, expire_seconds=expires_in)
    except ImageKitConfigError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        )

    return ReceiptUrlResponse(
        expense_id=expense.id,
        receipt_url=signed_url,
        expires_in_seconds=expires_in,
    )