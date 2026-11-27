# 사용자 보유 현금을 조회하는 라우터
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_session
from app.models import User
from app.schemas import UserOut

router = APIRouter(prefix="/api/v1/users", tags=["Users"])


@router.get("/{user_id}", response_model=UserOut, summary="사용자와 보유 현금 조회")
def get_user(user_id: str, session: Session = Depends(get_session)):
    user = session.get(User, user_id)
    if user is None:
        raise HTTPException(404, "user not found")
    return user
