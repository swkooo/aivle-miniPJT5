"""Domain constants and pure business rules for the PayLedger domain rules."""
from datetime import datetime, timezone

PLATFORM_FEE_BPS = 300  # 3.00%; training assumption, not a real merchant contract.
BPS_DENOMINATOR = 10_000
BUYER_OPENING_CASH = 10_000_000
OPENING_BUYER_ID = "BUYER-001"


def utc_now() -> datetime:
    """Return a UTC timestamp without tzinfo, matching the starter training API."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def calculate_platform_fee(amount: int, fee_bps: int = PLATFORM_FEE_BPS) -> int:
    """Calculate a KRW fee rounded to the nearest won (half-up)."""
    return (amount * fee_bps + BPS_DENOMINATOR // 2) // BPS_DENOMINATOR


def balanced(lines: list[dict]) -> bool:
    debit = sum(line["amount"] for line in lines if line["side"] == "DEBIT")
    credit = sum(line["amount"] for line in lines if line["side"] == "CREDIT")
    return debit == credit and debit > 0
