import uuid
from decimal import Decimal, ROUND_FLOOR

from app.schemas.expense import SplitInput, SplitType


class SplitCalculationError(ValueError):
    """Raised when split inputs are invalid or do not reconcile with total_paise."""


def calculate_splits(
    total_paise: int,
    split_type: SplitType,
    splits: list[SplitInput],
) -> dict[uuid.UUID, int]:
    """
    Computes exact owed_paise per user_id.
    Guarantees: sum(result.values()) == total_paise and every value >= 0.
    """
    if total_paise <= 0:
        raise SplitCalculationError("total_paise must be greater than 0")
    if not splits:
        raise SplitCalculationError("At least one split participant is required")

    user_ids = [s.user_id for s in splits]
    if len(user_ids) != len(set(user_ids)):
        raise SplitCalculationError("Duplicate user_id found in splits")

    if split_type == SplitType.EQUAL:
        return _split_equal(total_paise, user_ids)

    if split_type == SplitType.EXACT:
        return _split_exact(total_paise, splits)

    if split_type == SplitType.PERCENTAGE:
        return _split_percentage(total_paise, splits)

    raise SplitCalculationError(f"Unsupported split_type: {split_type}")


def _split_equal(total_paise: int, user_ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
    # Sort UUIDs so remainder distribution is 100% deterministic regardless of input order
    sorted_ids = sorted(user_ids)
    base_share, remainder = divmod(total_paise, len(sorted_ids))

    result: dict[uuid.UUID, int] = {}
    for idx, uid in enumerate(sorted_ids):
        result[uid] = base_share + (1 if idx < remainder else 0)
    return result


def _split_exact(total_paise: int, splits: list[SplitInput]) -> dict[uuid.UUID, int]:
    result: dict[uuid.UUID, int] = {}
    for s in splits:
        if s.owed_paise is None:
            raise SplitCalculationError("owed_paise is required for EXACT splits")
        if s.owed_paise < 0:
            raise SplitCalculationError("owed_paise cannot be negative")
        result[s.user_id] = s.owed_paise

    if sum(result.values()) != total_paise:
        raise SplitCalculationError(
            f"Exact splits sum ({sum(result.values())}) does not equal total_paise ({total_paise})"
        )
    return result


def _split_percentage(total_paise: int, splits: list[SplitInput]) -> dict[uuid.UUID, int]:
    total_pct = Decimal("0")
    for s in splits:
        if s.percentage is None:
            raise SplitCalculationError("percentage is required for PERCENTAGE splits")
        if s.percentage < 0:
            raise SplitCalculationError("percentage cannot be negative")
        total_pct += s.percentage

    if total_pct != Decimal("100"):
        raise SplitCalculationError(f"Percentages must sum to 100, got {total_pct}")

    # Largest Remainder Method (Hamilton's method) using Decimal to avoid float drift
    floors: dict[uuid.UUID, int] = {}
    remainders: list[tuple[Decimal, uuid.UUID]] = []

    for s in splits:
        exact_share = (Decimal(total_paise) * s.percentage) / Decimal("100")
        floored = int(exact_share.to_integral_value(rounding=ROUND_FLOOR))
        floors[s.user_id] = floored
        remainders.append((exact_share - Decimal(floored), s.user_id))

    leftover_paise = total_paise - sum(floors.values())

    # Award +1 paise to users with the largest fractional remainder (tie-break by UUID)
    remainders.sort(key=lambda item: (-item[0], item[1]))
    for _, uid in remainders[:leftover_paise]:
        floors[uid] += 1

    return floors