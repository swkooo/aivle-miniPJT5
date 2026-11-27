"""PostgreSQL persistence layer for PayLedger.

A request-scoped SQLAlchemy Session is provided to the API routers. Payment
status changes and their ledger postings are committed in one DB transaction.
"""
import os
from pathlib import Path
from typing import Generator

from dotenv import load_dotenv
from sqlalchemy import create_engine, delete, func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.domain import (
    BUYER_OPENING_CASH,
    OPENING_BUYER_ID,
    PLATFORM_FEE_BPS,
    balanced,
    calculate_platform_fee,
    utc_now,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / ".env")

DATABASE_URL = os.getenv("DATABASE_URL", "").strip()
if not DATABASE_URL:
    raise RuntimeError(
        "DATABASE_URL is required. Copy .env.example to .env and run "
        "scripts/configure_database.py to configure PostgreSQL."
    )
if not DATABASE_URL.startswith(("postgresql+psycopg2://", "postgresql://")):
    raise RuntimeError(
        "This PayLedger edition requires PostgreSQL. "
        "Expected postgresql+psycopg2:// in DATABASE_URL."
    )

engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,
    hide_parameters=True,
    pool_size=5,
    max_overflow=10,
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
STORAGE_NAME = "postgresql"


class Base(DeclarativeBase):
    pass


class DuplicateIdempotencyKey(Exception):
    pass


class InvalidTransition(Exception):
    pass


class NoEligiblePayments(Exception):
    pass


class InsufficientFunds(Exception):
    pass


def reset_training_data(session: Session) -> dict:
    """Delete payments, ledger rows, and settlements, then restore opening cash."""
    from app.models import LedgerEntry, Payment, SettlementBatch, User

    counts = {
        "ledger_entries_deleted": session.scalar(select(func.count()).select_from(LedgerEntry)) or 0,
        "payments_deleted": session.scalar(select(func.count()).select_from(Payment)) or 0,
        "batches_deleted": session.scalar(select(func.count()).select_from(SettlementBatch)) or 0,
    }
    session.execute(delete(LedgerEntry))
    session.execute(delete(Payment))
    session.execute(delete(SettlementBatch))
    for user in session.scalars(select(User)).all():
        user.cash_balance = BUYER_OPENING_CASH if user.user_id == OPENING_BUYER_ID else 0
    session.commit()
    return counts


def check_connection() -> None:
    """Raise a database exception unless PostgreSQL is reachable."""
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))


def get_session() -> Generator[Session, None, None]:
    session = SessionLocal()
    try:
        yield session
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def get_store_dependency():
    session = SessionLocal()
    try:
        yield SqlStore(session)
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


class SqlStore:
    def __init__(self, session: Session):
        self.session = session

    @staticmethod
    def _batch_payload(batch, payment_ids: list[int]) -> dict:
        return {
            "id": batch.id,
            "seller_id": batch.seller_id,
            "payment_ids": payment_ids,
            "total_gross_amount": batch.total_gross_amount,
            "total_fee_amount": batch.total_fee_amount,
            "total_payout_amount": batch.total_payout_amount,
            "status": batch.status,
            "created_at": batch.created_at,
            "updated_at": batch.updated_at,
            "executed_at": batch.executed_at,
        }

    def _payment_ids_for_batch(self, batch_id: int) -> list[int]:
        from app.models import Payment
        return list(self.session.scalars(
            select(Payment.id)
            .where(Payment.settlement_batch_id == batch_id)
            .order_by(Payment.id.asc())
        ).all())

    def _get_batch_payload(self, batch):
        if batch is None:
            return None
        return self._batch_payload(batch, self._payment_ids_for_batch(batch.id))

    def _add_ledger_entries(self, payment_id: int, batch_id: int | None,
                            entry_type: str, lines: list[dict]) -> None:
        from app.models import LedgerEntry
        lines = [line for line in lines if line["amount"] > 0]
        if not balanced(lines):
            raise RuntimeError("Unbalanced ledger transaction; operation was not recorded")
        now = utc_now()
        self.session.add_all([
            LedgerEntry(
                payment_id=payment_id,
                settlement_batch_id=batch_id,
                entry_type=entry_type,
                account_code=line["account_code"],
                side=line["side"],
                amount=line["amount"],
                currency="KRW",
                created_at=now,
            )
            for line in lines
        ])
        self.session.flush()

    def create_payment(self, data: dict):
        from app.models import Payment
        now = utc_now()
        row = Payment(
            **data,
            status="REQUESTED",
            platform_fee_bps=PLATFORM_FEE_BPS,
            platform_fee_amount=None,
            seller_payout_amount=None,
            settlement_batch_id=None,
            note=None,
            created_at=now,
            updated_at=now,
        )
        self.session.add(row)
        try:
            self.session.commit()
        except IntegrityError as exc:
            self.session.rollback()
            # The unique idempotency_key constraint is the final guard against
            # concurrent duplicate requests, beyond any pre-check in the API.
            raise DuplicateIdempotencyKey(data["idempotency_key"]) from exc
        self.session.refresh(row)
        return row

    def list_payments(self, status=None, buyer_id=None, seller_id=None, order_id=None):
        from app.models import Payment
        stmt = select(Payment).order_by(Payment.created_at.desc(), Payment.id.desc())
        if status is not None:
            stmt = stmt.where(Payment.status == status)
        if buyer_id is not None:
            stmt = stmt.where(Payment.buyer_id == buyer_id)
        if seller_id is not None:
            stmt = stmt.where(Payment.seller_id == seller_id)
        if order_id is not None:
            stmt = stmt.where(Payment.order_id == order_id)
        return list(self.session.scalars(stmt).all())

    def get_payment(self, payment_id: int):
        from app.models import Payment
        return self.session.get(Payment, payment_id)

    def authenticate(self, payment_id: int, result: str, note: str | None):
        from app.models import Payment
        row = self.session.scalar(
            select(Payment).where(Payment.id == payment_id).with_for_update()
        )
        if row is None:
            return None
        if row.status != "REQUESTED":
            raise InvalidTransition("authentication is allowed only for REQUESTED payments")
        row.status = "AUTHENTICATED" if result == "success" else "AUTH_FAILED"
        row.note = note
        row.updated_at = utc_now()
        self.session.commit()
        self.session.refresh(row)
        return row

    def authorize(self, payment_id: int, decision: str, note: str | None):
        from app.models import Payment
        row = self.session.scalar(
            select(Payment).where(Payment.id == payment_id).with_for_update()
        )
        if row is None:
            return None
        if row.status != "AUTHENTICATED":
            raise InvalidTransition("authorization is allowed only for AUTHENTICATED payments")

        now = utc_now()
        if decision == "decline":
            row.status = "DECLINED"
            row.note = note or "Mock PG declined the payment"
            row.updated_at = now
            self.session.commit()
            self.session.refresh(row)
            return row

        self._apply_cash(row.buyer_id, "buyer", -row.amount)
        fee = calculate_platform_fee(row.amount, row.platform_fee_bps)
        payout = row.amount - fee
        lines = [
            {"account_code": "PG_CLEARING", "side": "DEBIT", "amount": row.amount},
            {"account_code": "SELLER_PAYABLE", "side": "CREDIT", "amount": payout},
            {"account_code": "PLATFORM_FEE_REVENUE", "side": "CREDIT", "amount": fee},
        ]
        # The approved state and all journal lines share one DB transaction.
        self._add_ledger_entries(row.id, None, "PAYMENT_APPROVED", lines)
        row.status = "APPROVED"
        row.platform_fee_amount = fee
        row.seller_payout_amount = payout
        row.note = note
        row.updated_at = now
        self.session.commit()
        self.session.refresh(row)
        return row

    def get_payment_ledger(self, payment_id: int):
        from app.models import LedgerEntry
        stmt = select(LedgerEntry).where(LedgerEntry.payment_id == payment_id).order_by(LedgerEntry.id)
        return list(self.session.scalars(stmt).all())

    def list_ledger(self, payment_id: int | None = None):
        from app.models import LedgerEntry
        stmt = select(LedgerEntry).order_by(LedgerEntry.id)
        if payment_id is not None:
            stmt = stmt.where(LedgerEntry.payment_id == payment_id)
        return list(self.session.scalars(stmt).all())

    def create_settlement_batch(self, seller_id: str):
        from app.models import Payment, SettlementBatch
        eligible = list(self.session.scalars(
            select(Payment)
            .where(
                Payment.seller_id == seller_id,
                Payment.status == "APPROVED",
                Payment.settlement_batch_id.is_(None),
            )
            .order_by(Payment.id.asc())
            .with_for_update()
        ).all())
        if not eligible:
            raise NoEligiblePayments("no approved and unbatched payments for this seller")

        now = utc_now()
        batch = SettlementBatch(
            seller_id=seller_id,
            total_gross_amount=sum(payment.amount for payment in eligible),
            total_fee_amount=sum(payment.platform_fee_amount or 0 for payment in eligible),
            total_payout_amount=sum(payment.seller_payout_amount or 0 for payment in eligible),
            status="PENDING",
            created_at=now,
            updated_at=now,
            executed_at=None,
        )
        self.session.add(batch)
        self.session.flush()
        for payment in eligible:
            payment.settlement_batch_id = batch.id
            payment.updated_at = now
        self.session.commit()
        self.session.refresh(batch)
        return self._get_batch_payload(batch)

    def execute_settlement_batch(self, batch_id: int):
        from app.models import Payment, SettlementBatch
        batch = self.session.scalar(
            select(SettlementBatch).where(SettlementBatch.id == batch_id).with_for_update()
        )
        if batch is None:
            return None
        if batch.status == "COMPLETED":
            return self._get_batch_payload(batch)

        payments = list(self.session.scalars(
            select(Payment)
            .where(Payment.settlement_batch_id == batch_id)
            .order_by(Payment.id.asc())
            .with_for_update()
        ).all())
        if not payments or any(payment.status != "APPROVED" for payment in payments):
            raise InvalidTransition("all batch payments must remain APPROVED before execution")

        payout_total = sum(payment.seller_payout_amount or 0 for payment in payments)
        self._apply_cash(batch.seller_id, "seller", payout_total)
        now = utc_now()
        for payment in payments:
            payout = payment.seller_payout_amount or 0
            lines = [
                {"account_code": "SELLER_PAYABLE", "side": "DEBIT", "amount": payout},
                {"account_code": "BANK_CASH", "side": "CREDIT", "amount": payout},
            ]
            self._add_ledger_entries(payment.id, batch_id, "SELLER_SETTLEMENT", lines)
            payment.status = "SETTLED"
            payment.updated_at = now

        batch.status = "COMPLETED"
        batch.updated_at = now
        batch.executed_at = now
        self.session.commit()
        self.session.refresh(batch)
        return self._get_batch_payload(batch)

    def get_batch(self, batch_id: int):
        from app.models import SettlementBatch
        return self._get_batch_payload(self.session.get(SettlementBatch, batch_id))

    def list_batches(self, seller_id: str | None = None):
        from app.models import SettlementBatch
        stmt = select(SettlementBatch).order_by(SettlementBatch.created_at.desc(), SettlementBatch.id.desc())
        if seller_id is not None:
            stmt = stmt.where(SettlementBatch.seller_id == seller_id)
        batches = list(self.session.scalars(stmt).all())
        return [self._get_batch_payload(batch) for batch in batches]

    def _apply_cash(self, user_id: str, role: str, delta: int) -> None:
        from app.models import User
        if delta == 0:
            return
        user = self.session.scalar(
            select(User).where(User.user_id == user_id, User.role == role).with_for_update()
        )
        if user is None:
            return
        if delta < 0 and user.cash_balance < -delta:
            raise InsufficientFunds("buyer cash balance is insufficient")
        user.cash_balance += delta
