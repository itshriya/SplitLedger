import heapq
import uuid


def simplify_debts(balances: list[dict]) -> list[dict]:
    """
    Takes a list of {"user_id": UUID, "email": str, "net_balance_paise": int}
    and returns the minimum-ish list of settlement transfers using a greedy max-heap.
    """
    emails: dict[uuid.UUID, str] = {b["user_id"]: b["email"] for b in balances}

    # Python's heapq is a min-heap, so store (-amount, user_id) to get a max-heap.
    # Including user_id as tie-breaker keeps output deterministic.
    creditors: list[tuple[int, uuid.UUID]] = []
    debtors: list[tuple[int, uuid.UUID]] = []

    for b in balances:
        amount = b["net_balance_paise"]
        uid = b["user_id"]
        if amount > 0:
            heapq.heappush(creditors, (-amount, uid))
        elif amount < 0:
            heapq.heappush(debtors, (amount, uid))  # already negative, so most negative pops first

    transfers: list[dict] = []

    while creditors and debtors:
        neg_credit, creditor_id = heapq.heappop(creditors)
        neg_debt, debtor_id = heapq.heappop(debtors)

        credit = -neg_credit
        debt = -neg_debt
        settled = min(credit, debt)

        transfers.append(
            {
                "from_user_id": debtor_id,
                "from_email": emails[debtor_id],
                "to_user_id": creditor_id,
                "to_email": emails[creditor_id],
                "amount_paise": settled,
            }
        )

        if credit > settled:
            heapq.heappush(creditors, (-(credit - settled), creditor_id))
        if debt > settled:
            heapq.heappush(debtors, (-(debt - settled), debtor_id))

    return transfers