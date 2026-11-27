from typing import Annotated
from fastapi import APIRouter, Depends, HTTPException, Path, Query
from app.database import InvalidTransition, NoEligiblePayments, get_store_dependency
from app.schemas import SettlementBatchCreate, SettlementBatchOut

router = APIRouter(prefix="/api/v1/settlements/batches", tags=["Settlements"])
BatchId = Annotated[int, Path(ge=1)]


def found(item):
    if item is None:
        raise HTTPException(404, "settlement batch not found")
    return item


@router.post("", response_model=SettlementBatchOut, status_code=201,
             responses={400: {"description": "정산 대상 거래 없음"}}, summary="판매자 정산 배치 생성")
def create_batch(payload: SettlementBatchCreate, store=Depends(get_store_dependency)):
    try:
        return store.create_settlement_batch(payload.seller_id)
    except NoEligiblePayments as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("", response_model=list[SettlementBatchOut], summary="정산 배치 목록 조회")
def list_batches(seller_id: str | None = Query(None, min_length=1, max_length=50),
                 store=Depends(get_store_dependency)):
    return store.list_batches(seller_id=seller_id)


@router.get("/{batch_id}", response_model=SettlementBatchOut, summary="정산 배치 상세 조회")
def get_batch(batch_id: BatchId, store=Depends(get_store_dependency)):
    return found(store.get_batch(batch_id))


@router.post("/{batch_id}/execute", response_model=SettlementBatchOut,
             responses={400: {"description": "정산 상태 오류"}, 404: {"description": "미존재"}},
             summary="정산 배치 실행")
def execute_batch(batch_id: BatchId, store=Depends(get_store_dependency)):
    try:
        return found(store.execute_settlement_batch(batch_id))
    except InvalidTransition as exc:
        raise HTTPException(400, str(exc)) from exc
