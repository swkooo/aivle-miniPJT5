# 결제 통계와 거래 대사를 조회하는 라우터
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_session
from app.reporting import payment_report, reconciliation_report
from app.schemas import PaymentReport, ReconciliationReport

router = APIRouter(prefix="/api/v1/reports", tags=["Reports"])


@router.get("/payments", response_model=PaymentReport, summary="결제 통계 조회")
def get_payment_report(
    seller_id: str | None = Query(None, min_length=1, max_length=50),
    session: Session = Depends(get_session),
):
    return payment_report(session, seller_id)


@router.get("/reconciliation", response_model=ReconciliationReport, summary="거래 대사 조회")
def get_reconciliation_report(session: Session = Depends(get_session)):
    return reconciliation_report(session)
