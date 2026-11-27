# 결제 통계와 원장 대사를 계산한다
from collections import defaultdict

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import LedgerEntry, Payment, SettlementBatch

STATUSES = (
    "REQUESTED",
    "AUTHENTICATED",
    "AUTH_FAILED",
    "APPROVED",
    "DECLINED",
    "SETTLED",
)


def _amount(lines: list, side: str) -> int:
    return sum(line.amount for line in lines if line.side == side)


def payment_report(session: Session, seller_id: str | None = None) -> dict:
    stmt = select(Payment).order_by(Payment.id)
    if seller_id is not None:
        stmt = stmt.where(Payment.seller_id == seller_id)
    payments = list(session.scalars(stmt).all())
    counts = {status: 0 for status in STATUSES}
    gross = approved = declined = auth_failed = 0
    fee = pending = completed = 0
    for payment in payments:
        counts[payment.status] = counts.get(payment.status, 0) + 1
        gross += payment.amount
        if payment.status in ("APPROVED", "SETTLED"):
            approved += payment.amount
            fee += payment.platform_fee_amount or 0
        if payment.status == "DECLINED":
            declined += payment.amount
        if payment.status == "AUTH_FAILED":
            auth_failed += payment.amount
        if payment.status == "APPROVED":
            pending += payment.seller_payout_amount or 0
        if payment.status == "SETTLED":
            completed += payment.seller_payout_amount or 0
    return {
        "seller_id": seller_id,
        "count_by_status": counts,
        "gross_amount": gross,
        "approved_amount": approved,
        "declined_amount": declined,
        "auth_failed_amount": auth_failed,
        "platform_fee_amount": fee,
        "payout_pending_amount": pending,
        "payout_completed_amount": completed,
    }


def _reasons(payment: Payment, lines: list, batch: SettlementBatch | None) -> list[str]:
    reasons = []
    approved_lines = [line for line in lines if line.entry_type == "PAYMENT_APPROVED"]
    settlement_lines = [line for line in lines if line.entry_type == "SELLER_SETTLEMENT"]
    if payment.status in ("APPROVED", "SETTLED"):
        if not approved_lines:
            reasons.append("승인 원장이 없습니다.")
        else:
            debit = _amount(approved_lines, "DEBIT")
            credit = _amount(approved_lines, "CREDIT")
            if debit != credit:
                reasons.append("승인 원장의 차변과 대변이 다릅니다.")
            if debit != payment.amount:
                reasons.append("승인 원장 합계가 결제 금액과 다릅니다.")
    elif approved_lines:
        reasons.append("승인되지 않은 결제에 승인 원장이 있습니다.")

    if payment.status == "SETTLED":
        payout = payment.seller_payout_amount or 0
        if batch is None or batch.status != "COMPLETED":
            reasons.append("정산 완료 배치가 없습니다.")
        if not settlement_lines:
            reasons.append("정산 원장이 없습니다.")
        else:
            debit = _amount(settlement_lines, "DEBIT")
            credit = _amount(settlement_lines, "CREDIT")
            if debit != credit or debit != payout:
                reasons.append("정산 원장 금액이 판매자 지급액과 다릅니다.")
    elif settlement_lines:
        reasons.append("정산 전 결제에 정산 원장이 있습니다.")
    return reasons


def reconciliation_report(session: Session) -> dict:
    payments = list(session.scalars(select(Payment).order_by(Payment.id)).all())
    entries = list(session.scalars(select(LedgerEntry).order_by(LedgerEntry.id)).all())
    batches = {
        batch.id: batch
        for batch in session.scalars(select(SettlementBatch)).all()
    }
    grouped: dict[int, list] = defaultdict(list)
    for entry in entries:
        grouped[entry.payment_id].append(entry)

    mismatches = []
    for payment in payments:
        batch = batches.get(payment.settlement_batch_id) if payment.settlement_batch_id else None
        for reason in _reasons(payment, grouped.get(payment.id, []), batch):
            mismatches.append({"payment_id": payment.id, "reason": reason})
    return {
        "checked_payments": len(payments),
        "mismatch_count": len(mismatches),
        "mismatches": mismatches,
    }
