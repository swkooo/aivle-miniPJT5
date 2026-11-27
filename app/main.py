from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.database import STORAGE_NAME, check_connection
from app.routers.payments import router as payments_router
from app.routers.settlements import router as settlements_router
from app.routers.ledger import router as ledger_router
from app.routers.users import router as users_router
from app.routers.reports import router as reports_router
from app.routers.admin import router as admin_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Schema is managed explicitly by Alembic: `alembic upgrade head`.
    # Startup checks DB connectivity but never mutates the schema implicitly.
    check_connection()
    yield


app = FastAPI(
    title="PayLedger 결제 거래 원장 API",
    version="0.2.0",
    lifespan=lifespan,
    description=(
        "교육용 가상 결제·정산 API입니다. PostgreSQL에 결제, 원장, 정산 데이터를 영구 저장합니다. "
        "실제 PG사, 카드 네트워크, 은행과 연결되지 않습니다. 테스트 데이터만 사용하세요."
    ),
)


@app.exception_handler(RequestValidationError)
async def invalid_request(request, exc):
    return JSONResponse(status_code=422, content={"detail": [
        {"loc": list(error["loc"]), "msg": error["msg"], "type": error["type"]}
        for error in exc.errors()
    ]})


app.include_router(payments_router)
app.include_router(settlements_router)
app.include_router(ledger_router)
app.include_router(users_router)
app.include_router(reports_router)
app.include_router(admin_router)

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"


@app.get("/", include_in_schema=False)
def frontend_index():
    return FileResponse(FRONTEND_DIR / "index.html")


app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


@app.get("/health", tags=["Health"], summary="서버 및 DB 연결 상태 확인")
def health():
    try:
        check_connection()
    except Exception as exc:
        raise HTTPException(status_code=503, detail="database unavailable") from exc
    return {"status": "ok", "storage": STORAGE_NAME}
