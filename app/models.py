"""SQLAlchemy ORM models for the PostgreSQL edition of PayLedger."""
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("role IN ('buyer', 'seller', 'admin')", name="ck_user_role"),
        CheckConstraint("cash_balance >= 0", name="ck_user_cash_nonnegative"),
    )

    user_id: Mapped[str] = mapped_column(String(50), primary_key=True)
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    cash_balance: Mapped[int] = mapped_column(BigInteger, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=False), nullable=False)


class SettlementBatch(Base):
    __tablename__ = "settlement_batches"
    __table_args__ = (
        CheckConstraint("total_gross_amount >= 0", name="ck_settlement_gross_nonnegative"),
        CheckConstraint("total_fee_amount >= 0", name="ck_settlement_fee_nonnegative"),
        CheckConstraint("total_payout_amount >= 0", name="ck_settlement_payout_nonnegative"),
        CheckConstraint("status IN ('PENDING', 'COMPLETED')", name="ck_settlement_status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    seller_id: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    total_gross_amount: Mapped[int] = mapped_column(BigInteger, nullable=False)
    total_fee_amount: Mapped[int] = mapped_column(BigInteger, nullable=False)
    total_payout_amount: Mapped[int] = mapped_column(BigInteger, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="PENDING")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=False), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=False), nullable=False)
    executed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=False), nullable=True)


class Payment(Base):
    __tablename__ = "payments"
    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_payment_amount_positive"),
        CheckConstraint("platform_fee_bps >= 0", name="ck_payment_fee_bps_nonnegative"),
        CheckConstraint("status IN ('REQUESTED', 'AUTHENTICATED', 'AUTH_FAILED', 'APPROVED', 'DECLINED', 'SETTLED')", name="ck_payment_status"),
        CheckConstraint("currency = 'KRW'", name="ck_payment_currency_krw"),
        UniqueConstraint("idempotency_key", name="uq_payments_idempotency_key"),
        Index("ix_payments_seller_status_batch", "seller_id", "status", "settlement_batch_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    idempotency_key: Mapped[str] = mapped_column(String(100), nullable=False)
    order_id: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    buyer_id: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    seller_id: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    amount: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="KRW")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="REQUESTED")
    platform_fee_bps: Mapped[int] = mapped_column(Integer, nullable=False, default=300)
    platform_fee_amount: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    seller_payout_amount: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    settlement_batch_id: Mapped[int | None] = mapped_column(
        ForeignKey("settlement_batches.id", ondelete="RESTRICT"), nullable=True
    )
    note: Mapped[str | None] = mapped_column(String(300), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=False), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=False), nullable=False)


class LedgerEntry(Base):
    __tablename__ = "ledger_entries"
    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_ledger_amount_positive"),
        CheckConstraint("side IN ('DEBIT', 'CREDIT')", name="ck_ledger_side"),
        CheckConstraint("entry_type IN ('PAYMENT_APPROVED', 'SELLER_SETTLEMENT')", name="ck_ledger_entry_type"),
        CheckConstraint("currency = 'KRW'", name="ck_ledger_currency_krw"),
        UniqueConstraint("payment_id", "entry_type", "account_code", name="uq_ledger_payment_type_account"),
        Index("ix_ledger_payment_created", "payment_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    payment_id: Mapped[int] = mapped_column(
        ForeignKey("payments.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    settlement_batch_id: Mapped[int | None] = mapped_column(
        ForeignKey("settlement_batches.id", ondelete="RESTRICT"), nullable=True
    )
    entry_type: Mapped[str] = mapped_column(String(30), nullable=False)
    account_code: Mapped[str] = mapped_column(String(50), nullable=False)
    side: Mapped[str] = mapped_column(String(10), nullable=False)
    amount: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="KRW")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=False), nullable=False)
