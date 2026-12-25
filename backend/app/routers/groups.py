import uuid
import jwt
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import get_current_user, require_group_admin, require_group_member
from app.core.security import create_group_invite_token, decode_group_invite_token
from app.models.group import Group, GroupMember, GroupRole
from app.models.user import User
from app.schemas.group import (
    GroupCreate,
    GroupDetailResponse,
    GroupJoinRequest,
    GroupMemberResponse,
    GroupResponse,
    InviteTokenResponse,
)

router = APIRouter(prefix="/groups", tags=["Groups"])


@router.post("", response_model=GroupResponse, status_code=status.HTTP_201_CREATED)
async def create_group(
    payload: GroupCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    group = Group(name=payload.name, created_by=current_user.id)
    db.add(group)
    await db.flush()  # Populates group.id before inserting the membership row

    membership = GroupMember(
        group_id=group.id,
        user_id=current_user.id,
        role=GroupRole.ADMIN,
    )
    db.add(membership)
    await db.commit()
    await db.refresh(group)
    return group


@router.get("", response_model=list[GroupResponse])
async def list_my_groups(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Group)
        .join(GroupMember, GroupMember.group_id == Group.id)
        .where(GroupMember.user_id == current_user.id)
    )
    return result.scalars().all()


@router.get("/{group_id}", response_model=GroupDetailResponse)
async def get_group_detail(
    group_id: uuid.UUID,
    _: GroupMember = Depends(require_group_member),
    db: AsyncSession = Depends(get_db),
):
    group_res = await db.execute(select(Group).where(Group.id == group_id))
    group = group_res.scalar_one()

    members_res = await db.execute(
        select(GroupMember, User.email)
        .join(User, User.id == GroupMember.user_id)
        .where(GroupMember.group_id == group_id)
    )
    members = [
        GroupMemberResponse(
            user_id=gm.user_id,
            email=email,
            role=gm.role,
            joined_at=gm.joined_at,
        )
        for gm, email in members_res.all()
    ]

    return GroupDetailResponse(
        id=group.id,
        name=group.name,
        created_by=group.created_by,
        members=members,
    )


@router.post("/{group_id}/invite", response_model=InviteTokenResponse)
async def create_invite(
    group_id: uuid.UUID,
    _: GroupMember = Depends(require_group_admin),
):
    expires_hours = 48
    token = create_group_invite_token(group_id, expires_hours=expires_hours)
    return InviteTokenResponse(invite_token=token, expires_in_hours=expires_hours)


@router.post("/join", response_model=GroupResponse)
async def join_group(
    payload: GroupJoinRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        group_id = decode_group_invite_token(payload.invite_token)
    except (jwt.PyJWTError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired invite token",
        )

    group_res = await db.execute(select(Group).where(Group.id == group_id))
    group = group_res.scalar_one_or_none()
    if group is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Group no longer exists",
        )

    existing = await db.execute(
        select(GroupMember).where(
            GroupMember.group_id == group_id,
            GroupMember.user_id == current_user.id,
        )
    )
    if existing.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="You are already a member of this group",
        )

    db.add(GroupMember(group_id=group_id, user_id=current_user.id, role=GroupRole.MEMBER))
    await db.commit()
    return group