from typing import Annotated
from fastapi import APIRouter, Depends, HTTPException, Path, Query
from app.database import (DuplicateIdempotencyKey, InsufficientFunds, InvalidTransition, get_store_dependency)
from app.schemas import (AuthenticationRequest, AuthorizationRequest, PaymentCreate,
                         PaymentOut, PaymentStatus, LedgerEntryOut)

router = APIRouter(prefix="/api/v1/payments", tags=["Payments"])
PaymentId = Annotated[int, Path(ge=1)]


def found(item):
    if item is None:
        raise HTTPException(404, "payment not found")
    return item


@router.post("", response_model=PaymentOut, status_code=201, summary="결제 요청 생성")
def create_payment(payload: PaymentCreate, store=Depends(get_store_dependency)):
    try:
        return store.create_payment(payload.model_dump())
    except DuplicateIdempotencyKey as exc:
        raise HTTPException(409, "idempotency_key already exists") from exc


@router.get("", response_model=list[PaymentOut], summary="결제 목록 및 필터 조회")
def list_payments(status: PaymentStatus | None = None,
                  buyer_id: str | None = Query(None, min_length=1, max_length=50),
                  seller_id: str | None = Query(None, min_length=1, max_length=50),
                  order_id: str | None = Query(None, min_length=1, max_length=50),
                  store=Depends(get_store_dependency)):
    return store.list_payments(status=status, buyer_id=buyer_id, seller_id=seller_id, order_id=order_id)


@router.get("/{payment_id}", response_model=PaymentOut, summary="결제 상세 조회")
def get_payment(payment_id: PaymentId, store=Depends(get_store_dependency)):
    return found(store.get_payment(payment_id))


@router.post("/{payment_id}/authenticate", response_model=PaymentOut,
             responses={400: {"description": "잘못된 상태 전이"}, 404: {"description": "미존재"}},
             summary="모의 사용자 인증")
def authenticate_payment(payment_id: PaymentId, payload: AuthenticationRequest,
                         store=Depends(get_store_dependency)):
    try:
        return found(store.authenticate(payment_id, payload.result, payload.note))
    except InvalidTransition as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/{payment_id}/authorize", response_model=PaymentOut,
             responses={400: {"description": "인증 전 승인 불가"}, 404: {"description": "미존재"}},
             summary="모의 PG 승인 또는 거절")
def authorize_payment(payment_id: PaymentId, payload: AuthorizationRequest,
                      store=Depends(get_store_dependency)):
    try:
        return found(store.authorize(payment_id, payload.decision, payload.note))
    except InvalidTransition as exc:
        raise HTTPException(400, str(exc)) from exc
    except InsufficientFunds as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/{payment_id}/ledger", response_model=list[LedgerEntryOut], summary="거래별 원장 조회")
def get_payment_ledger(payment_id: PaymentId, store=Depends(get_store_dependency)):
    found(store.get_payment(payment_id))
    return store.get_payment_ledger(payment_id)
