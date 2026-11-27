# 테스트 결제·원장·정산을 처음 상태로 되돌리는 라우터
from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict
from typing import Literal
from sqlalchemy.orm import Session

from app.database import get_session, reset_training_data

router = APIRouter(prefix="/api/v1/admin", tags=["Admin"])


class ResetRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    confirm: Literal["RESET"]


class ResetResult(BaseModel):
    payments_deleted: int
    ledger_entries_deleted: int
    batches_deleted: int


@router.post("/reset", response_model=ResetResult, summary="테스트 데이터 초기화")
def reset_data(payload: ResetRequest, session: Session = Depends(get_session)):
    return reset_training_data(session)
