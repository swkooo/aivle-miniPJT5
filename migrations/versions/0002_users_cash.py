# 구매자, 판매자, 관리자와 보유 현금을 추가하는 마이그레이션
"""Add users and opening cash balances.

Revision ID: 0002_users_cash
Revises: 0001_initial
Create Date: 2026-11-27
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0002_users_cash"
down_revision: Union[str, None] = "0001_initial"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

BUYER_OPENING_CASH = 10_000_000


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("user_id", sa.String(length=50), nullable=False),
        sa.Column("role", sa.String(length=20), nullable=False),
        sa.Column("cash_balance", sa.BigInteger(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=False), nullable=False),
        sa.CheckConstraint("role IN ('buyer', 'seller', 'admin')", name="ck_user_role"),
        sa.CheckConstraint("cash_balance >= 0", name="ck_user_cash_nonnegative"),
        sa.PrimaryKeyConstraint("user_id"),
    )
    op.execute(
        f"""
        INSERT INTO users (user_id, role, cash_balance, created_at) VALUES
        ('BUYER-001', 'buyer', {BUYER_OPENING_CASH}, CURRENT_TIMESTAMP),
        ('SELLER-001', 'seller', 0, CURRENT_TIMESTAMP),
        ('admin', 'admin', 0, CURRENT_TIMESTAMP)
        """
    )
    op.execute(
        f"""
        UPDATE users AS account
        SET cash_balance = {BUYER_OPENING_CASH} - COALESCE((
            SELECT SUM(payment.amount)
            FROM payments AS payment
            WHERE payment.buyer_id = account.user_id
              AND payment.status IN ('APPROVED', 'SETTLED')
        ), 0)
        WHERE account.user_id = 'BUYER-001'
        """
    )
    op.execute(
        sa.text(
            """
            UPDATE users AS account
            SET cash_balance = COALESCE((
                SELECT SUM(payment.seller_payout_amount)
                FROM payments AS payment
                WHERE payment.seller_id = account.user_id
                  AND payment.status = 'SETTLED'
            ), 0)
            WHERE account.role = 'seller'
            """
        )
    )


def downgrade() -> None:
    op.drop_table("users")
