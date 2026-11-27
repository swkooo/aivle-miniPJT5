"""Create PayLedger payment, settlement, and ledger tables.

Revision ID: 0001_initial
Revises:
Create Date: 2026-11-27
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0001_initial"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "settlement_batches",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("seller_id", sa.String(length=50), nullable=False),
        sa.Column("total_gross_amount", sa.BigInteger(), nullable=False),
        sa.Column("total_fee_amount", sa.BigInteger(), nullable=False),
        sa.Column("total_payout_amount", sa.BigInteger(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=False), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=False), nullable=False),
        sa.Column("executed_at", sa.DateTime(timezone=False), nullable=True),
        sa.CheckConstraint("total_gross_amount >= 0", name="ck_settlement_gross_nonnegative"),
        sa.CheckConstraint("total_fee_amount >= 0", name="ck_settlement_fee_nonnegative"),
        sa.CheckConstraint("total_payout_amount >= 0", name="ck_settlement_payout_nonnegative"),
        sa.CheckConstraint("status IN ('PENDING', 'COMPLETED')", name="ck_settlement_status"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_settlement_batches_seller_id", "settlement_batches", ["seller_id"])

    op.create_table(
        "payments",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("idempotency_key", sa.String(length=100), nullable=False),
        sa.Column("order_id", sa.String(length=50), nullable=False),
        sa.Column("buyer_id", sa.String(length=50), nullable=False),
        sa.Column("seller_id", sa.String(length=50), nullable=False),
        sa.Column("amount", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("platform_fee_bps", sa.Integer(), nullable=False),
        sa.Column("platform_fee_amount", sa.BigInteger(), nullable=True),
        sa.Column("seller_payout_amount", sa.BigInteger(), nullable=True),
        sa.Column("settlement_batch_id", sa.Integer(), nullable=True),
        sa.Column("note", sa.String(length=300), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=False), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=False), nullable=False),
        sa.CheckConstraint("amount > 0", name="ck_payment_amount_positive"),
        sa.CheckConstraint("platform_fee_bps >= 0", name="ck_payment_fee_bps_nonnegative"),
        sa.CheckConstraint("status IN ('REQUESTED', 'AUTHENTICATED', 'AUTH_FAILED', 'APPROVED', 'DECLINED', 'SETTLED')", name="ck_payment_status"),
        sa.CheckConstraint("currency = 'KRW'", name="ck_payment_currency_krw"),
        sa.ForeignKeyConstraint(["settlement_batch_id"], ["settlement_batches.id"], name="fk_payments_settlement_batch_id_settlement_batches", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("idempotency_key", name="uq_payments_idempotency_key"),
    )
    op.create_index("ix_payments_order_id", "payments", ["order_id"])
    op.create_index("ix_payments_buyer_id", "payments", ["buyer_id"])
    op.create_index("ix_payments_seller_id", "payments", ["seller_id"])
    op.create_index("ix_payments_seller_status_batch", "payments", ["seller_id", "status", "settlement_batch_id"])

    op.create_table(
        "ledger_entries",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("payment_id", sa.Integer(), nullable=False),
        sa.Column("settlement_batch_id", sa.Integer(), nullable=True),
        sa.Column("entry_type", sa.String(length=30), nullable=False),
        sa.Column("account_code", sa.String(length=50), nullable=False),
        sa.Column("side", sa.String(length=10), nullable=False),
        sa.Column("amount", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=False), nullable=False),
        sa.CheckConstraint("amount > 0", name="ck_ledger_amount_positive"),
        sa.CheckConstraint("side IN ('DEBIT', 'CREDIT')", name="ck_ledger_side"),
        sa.CheckConstraint("entry_type IN ('PAYMENT_APPROVED', 'SELLER_SETTLEMENT')", name="ck_ledger_entry_type"),
        sa.CheckConstraint("currency = 'KRW'", name="ck_ledger_currency_krw"),
        sa.ForeignKeyConstraint(["payment_id"], ["payments.id"], name="fk_ledger_entries_payment_id_payments", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["settlement_batch_id"], ["settlement_batches.id"], name="fk_ledger_entries_settlement_batch_id_settlement_batches", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("payment_id", "entry_type", "account_code", name="uq_ledger_payment_type_account"),
    )
    op.create_index("ix_ledger_entries_payment_id", "ledger_entries", ["payment_id"])
    op.create_index("ix_ledger_payment_created", "ledger_entries", ["payment_id", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_ledger_payment_created", table_name="ledger_entries")
    op.drop_index("ix_ledger_entries_payment_id", table_name="ledger_entries")
    op.drop_table("ledger_entries")
    op.drop_index("ix_payments_seller_status_batch", table_name="payments")
    op.drop_index("ix_payments_seller_id", table_name="payments")
    op.drop_index("ix_payments_buyer_id", table_name="payments")
    op.drop_index("ix_payments_order_id", table_name="payments")
    op.drop_table("payments")
    op.drop_index("ix_settlement_batches_seller_id", table_name="settlement_batches")
    op.drop_table("settlement_batches")
