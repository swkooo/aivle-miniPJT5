from datetime import datetime
from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Text50 = Annotated[str, StringConstraints(strict=True, strip_whitespace=True, min_length=1, max_length=50)]
Text100 = Annotated[str, StringConstraints(strict=True, strip_whitespace=True, min_length=1, max_length=100)]
Text200 = Annotated[str, StringConstraints(strict=True, strip_whitespace=True, min_length=1, max_length=200)]
Text300 = Annotated[str, StringConstraints(strict=True, strip_whitespace=True, min_length=1, max_length=300)]
PaymentStatus = Literal[
    "REQUESTED", "AUTHENTICATED", "AUTH_FAILED", "APPROVED", "DECLINED", "SETTLED"
]
AuthResult = Literal["success", "failure"]
AuthorizationDecision = Literal["approve", "decline"]
BatchStatus = Literal["PENDING", "COMPLETED"]
LedgerSide = Literal["DEBIT", "CREDIT"]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, from_attributes=True)


class PaymentCreate(StrictModel):
    idempotency_key: Text100
    order_id: Text50
    buyer_id: Text50
    seller_id: Text50
    amount: Annotated[int, Field(strict=True, ge=1, le=100_000_000)]
    currency: Literal["KRW"] = "KRW"


class AuthenticationRequest(StrictModel):
    result: AuthResult
    note: Annotated[str, StringConstraints(strict=True, max_length=300)] | None = None


class AuthorizationRequest(StrictModel):
    decision: AuthorizationDecision
    note: Annotated[str, StringConstraints(strict=True, max_length=300)] | None = None


class PaymentOut(PaymentCreate):
    id: int
    status: PaymentStatus
    platform_fee_bps: int
    platform_fee_amount: int | None
    seller_payout_amount: int | None
    settlement_batch_id: int | None
    note: str | None
    created_at: datetime
    updated_at: datetime


class SettlementBatchCreate(StrictModel):
    seller_id: Text50


class SettlementBatchOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    seller_id: str
    payment_ids: list[int]
    total_gross_amount: int
    total_fee_amount: int
    total_payout_amount: int
    status: BatchStatus
    created_at: datetime
    updated_at: datetime
    executed_at: datetime | None


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    user_id: str
    role: Literal["buyer", "seller", "admin"]
    cash_balance: int


class PaymentReport(BaseModel):
    seller_id: str | None
    count_by_status: dict[str, int]
    gross_amount: int
    approved_amount: int
    declined_amount: int
    auth_failed_amount: int
    platform_fee_amount: int
    payout_pending_amount: int
    payout_completed_amount: int


class ReconciliationMismatch(BaseModel):
    payment_id: int
    reason: str


class ReconciliationReport(BaseModel):
    checked_payments: int
    mismatch_count: int
    mismatches: list[ReconciliationMismatch]


class LedgerEntryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    payment_id: int
    settlement_batch_id: int | None
    entry_type: Literal["PAYMENT_APPROVED", "SELLER_SETTLEMENT"]
    account_code: str
    side: LedgerSide
    amount: int
    currency: Literal["KRW"]
    created_at: datetime
