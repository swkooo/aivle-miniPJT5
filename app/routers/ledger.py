from fastapi import APIRouter, Depends, Query
from app.database import get_store_dependency
from app.schemas import LedgerEntryOut

router = APIRouter(prefix="/api/v1/ledger", tags=["Ledger"])


@router.get("", response_model=list[LedgerEntryOut], summary="전체 원장 조회")
def list_ledger(payment_id: int | None = Query(None, ge=1), store=Depends(get_store_dependency)):
    return store.list_ledger(payment_id=payment_id)
