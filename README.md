# PayLedger v0.2 — PostgreSQL Edition

온라인 마켓플레이스의 결제 요청, 인증, 승인·거절, 거래 원장, 판매자 정산 흐름을 연습하는 FastAPI 교육용 프로젝트입니다.

> **주의:** 실제 PG사·카드 네트워크·은행과 연결되지 않는 Mock 결제 시스템입니다. 합성 데이터만 사용하고, 실제 결제정보나 개인정보를 입력하지 마세요.

## 1. 이번 버전에서 달라진 점

| 항목 | v0.1 Memory | v0.2 PostgreSQL |
|---|---|---|
| 저장소 | Python 메모리 | PostgreSQL 16 |
| 데이터 유지 | 프로세스 종료 시 초기화 | DB에 영구 저장 |
| ORM | 없음 | SQLAlchemy 2.0 |
| DB 스키마 생성/변경 | 메모리 객체 | Alembic 마이그레이션 |
| 중복 결제 방지 | 메모리 딕셔너리 | DB UNIQUE 제약 + API 검증 |
| 거래 처리 | 메모리 lock | DB 트랜잭션 + 행 잠금(SELECT FOR UPDATE) |

업로드된 Inspection API RDS 실습본의 `DATABASE_URL`, `.env`, `psycopg2`, SQLAlchemy 세션 패턴을 참고했습니다. 그 실습본은 `Base.metadata.create_all()`로 테이블을 생성하며 Alembic을 포함하지 않습니다. PayLedger는 학습한 Alembic을 추가해 테이블 생성 및 변경 이력을 버전으로 관리하도록 구성했습니다.

## 2. 구성

```text
payledger/
├── app/
│   ├── main.py
│   ├── database.py          # SQLAlchemy Engine / Session / SQLStore
│   ├── models.py            # Payment / LedgerEntry / SettlementBatch ORM
│   ├── domain.py            # 수수료 및 원장 균형 규칙
│   ├── schemas.py           # Pydantic 요청·응답 스키마
│   └── routers/
│       ├── payments.py
│       ├── settlements.py
│       └── ledger.py
├── migrations/
│   ├── env.py               # Alembic 설정과 SQLAlchemy metadata 연결
│   └── versions/
│       └── 0001_initial_payledger.py
├── scripts/
│   ├── configure_database.py
│   ├── verify_database.py
│   ├── verify_contract.py
│   └── verify_persistence.py
├── samples/
├── alembic.ini
├── requirements.txt
├── .env.example
├── commands.txt
└── curl.txt
```

## 3. 로컬 PostgreSQL 16 준비

### 3-1. PostgreSQL 설치 및 서비스 확인

Windows에 PostgreSQL 16이 설치되어 있고 서비스가 실행 중이어야 합니다. 기본 포트는 `5432`입니다. 설치 과정에서 만든 `postgres` 관리자 계정으로 데이터베이스와 전용 계정을 준비합니다.

PowerShell에서 `psql`을 실행합니다.

```powershell
psql -U postgres -h localhost -p 5432
```

접속 후 SQL을 한 줄씩 실행합니다.

```sql
CREATE ROLE payledger_admin WITH LOGIN;
\password payledger_admin
CREATE DATABASE payledger OWNER payledger_admin;
\q
```

`\password` 명령은 새 계정의 암호를 대화형으로 설정합니다. 조직 또는 개인 PC의 PostgreSQL 정책에 따라 이미 같은 계정/DB가 있다면 새로 만들지 말고 기존 계정 정보를 사용하세요.

Ubuntu에서는 동일하게 PostgreSQL 서버가 실행 중인지 확인한 뒤 다음과 같이 준비할 수 있습니다.

```bash
sudo -u postgres psql
```

```sql
CREATE ROLE payledger_admin WITH LOGIN;
\password payledger_admin
CREATE DATABASE payledger OWNER payledger_admin;
\q
```

### 3-2. Python 가상환경 및 패키지 설치

프로젝트 루트(`payledger`)에서 실행합니다.

**Windows PowerShell**

```powershell
py -3.12 -m venv venv
.\venv\Scripts\python.exe -m pip install --upgrade pip
.\venv\Scripts\python.exe -m pip install -r requirements.txt
```

**Ubuntu / macOS / EC2**

```bash
python3 -m venv venv
source venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

### 3-3. DATABASE_URL 설정

대화형 설정 스크립트가 `.env`를 생성합니다. DB 비밀번호는 입력 화면에 표시하지 않으며, URL 안에 필요한 특수문자는 자동 인코딩합니다.

**Windows PowerShell**

```powershell
.\venv\Scripts\python.exe scripts/configure_database.py
```

**Ubuntu / macOS / EC2**

```bash
venv/bin/python scripts/configure_database.py
```

로컬 PostgreSQL을 사용할 때의 입력 예시는 다음과 같습니다.

| 프롬프트 | 입력값 |
|---|---|
| PostgreSQL host | `localhost` |
| PostgreSQL port | `5432` |
| DB username | `payledger_admin` |
| DB name | `payledger` |
| SSL mode | `prefer` |
| DB password | 앞서 설정한 계정 비밀번호 |

RDS 등 TLS가 필요한 원격 PostgreSQL을 사용할 때는 SSL mode에 `require`를 입력합니다. RDS 네트워크 연결은 VPC, 보안 그룹, 라우팅도 별도로 맞아야 합니다.

`.env`가 이미 있으면 스크립트는 덮어쓰지 않습니다. 기존 설정을 보존하고 편집하려면 프로젝트 루트에서 `notepad .env`(Windows) 또는 `nano .env`(Ubuntu)를 사용하세요. `.env`는 `.gitignore`에 포함되어 있으므로 GitHub에 올리지 마세요.

### 3-4. DB 연결 확인 및 테이블 마이그레이션

**DB 연결 확인**

Windows:

```powershell
.\venv\Scripts\python.exe scripts/verify_database.py
```

Ubuntu:

```bash
venv/bin/python scripts/verify_database.py
```

**Alembic으로 테이블 생성**

Windows:

```powershell
.\venv\Scripts\python.exe -m alembic upgrade head
```

Ubuntu:

```bash
venv/bin/python -m alembic upgrade head
```

정상 실행되면 `payments`, `ledger_entries`, `settlement_batches`, `alembic_version` 테이블이 생성됩니다. 애플리케이션 실행 시 자동으로 테이블을 생성하지 않습니다. 새 DB나 새 마이그레이션을 적용할 때 먼저 `alembic upgrade head`를 실행하세요.

## 4. 서버 실행

**Windows PowerShell**

```powershell
.\venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

**Ubuntu / macOS / EC2**

```bash
venv/bin/python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

서버 실행 후 다음 주소로 확인합니다.

- Health: `http://127.0.0.1:8000/health`
- Swagger: `http://127.0.0.1:8000/docs`
- OpenAPI JSON: `http://127.0.0.1:8000/openapi.json`

Health 응답은 `{"status":"ok","storage":"postgresql"}`입니다. DB 연결이 되지 않으면 `/health`는 HTTP 503을 반환합니다.

## 5. API 목록

| Method | Endpoint | 설명 | 정상 응답 |
|---|---|---|---|
| POST | `/api/v1/payments` | 결제 요청 생성 | 201 |
| GET | `/api/v1/payments` | 결제 목록/상태·판매자·주문 필터 | 200 |
| GET | `/api/v1/payments/{id}` | 결제 상세 | 200 |
| POST | `/api/v1/payments/{id}/authenticate` | 모의 인증 성공/실패 | 200 |
| POST | `/api/v1/payments/{id}/authorize` | 모의 승인/거절 | 200 |
| GET | `/api/v1/payments/{id}/ledger` | 결제별 원장 조회 | 200 |
| GET | `/api/v1/ledger` | 전체 원장/결제 ID 필터 | 200 |
| POST | `/api/v1/settlements/batches` | 판매자 정산 배치 생성 | 201 |
| GET | `/api/v1/settlements/batches` | 정산 배치 목록 | 200 |
| GET | `/api/v1/settlements/batches/{id}` | 정산 배치 상세 | 200 |
| POST | `/api/v1/settlements/batches/{id}/execute` | 정산 실행 | 200 |

### 결제 상태

`REQUESTED → AUTHENTICATED → APPROVED → SETTLED`

예외 경로는 인증 실패 `AUTH_FAILED`, 승인 거절 `DECLINED`입니다. 허용되지 않는 상태 전이는 HTTP 400, 없는 ID는 404, 중복 `idempotency_key`는 409, 입력 스키마 위반은 422로 응답합니다.

## 6. 원장 기록 규칙

교육용 가정으로 플랫폼 수수료를 3%로 고정합니다. 100,000원 결제 승인 시 다음과 같이 기록합니다.

| 계정 | 차변 | 대변 |
|---|---:|---:|
| PG 정산예정금 (`PG_CLEARING`) | 100,000 | - |
| 판매자 정산예정금 (`SELLER_PAYABLE`) | - | 97,000 |
| 플랫폼 수수료 수익 (`PLATFORM_FEE_REVENUE`) | - | 3,000 |
| 합계 | 100,000 | 100,000 |

정산 실행 시 판매자 정산예정금 97,000원을 차변, 은행 현금 97,000원을 대변으로 추가 기록합니다. 각 거래의 차변 합계와 대변 합계가 같은지 검사합니다. 실제 회계처리는 계약과 회계정책에 따라 달라질 수 있으므로 이 분개는 교육용 단순 모델입니다.

결제 승인 상태 변경과 승인 원장 3줄 기록은 하나의 DB 트랜잭션에서 처리합니다. 정산 실행도 원장 2줄 기록, 결제 상태 변경, 배치 완료 처리를 하나의 트랜잭션으로 처리합니다. 원장에는 DELETE API를 제공하지 않습니다.

## 7. 자동 계약 테스트

서버를 켜 둔 상태에서 두 번째 터미널을 열고 실행합니다.

Windows:

```powershell
.\venv\Scripts\python.exe scripts/verify_contract.py http://127.0.0.1:8000
```

Ubuntu:

```bash
venv/bin/python scripts/verify_contract.py http://127.0.0.1:8000
```

36개 HTTP 검증을 수행합니다. 결제 생성/조회/필터, 멱등성 중복, 인증 성공·실패, 승인·거절, 이중 분개 균형, 정산 배치 생성/실행, 중복 실행, 400/404/409/422 오류 등을 확인합니다.

**중요:** 이 스크립트는 합성 결제·정산·원장 데이터를 PostgreSQL에 남깁니다. 원장 이력 보존 모델이므로 자동 삭제하지 않습니다. 반드시 학습 전용 데이터베이스에서 실행하세요. 반복 실행 시에도 고유 테스트 키를 사용하므로 기존 거래를 덮어쓰지 않습니다.

## 8. 재시작 후 데이터 영속성 확인

1) 서버가 켜진 상태에서 테스트 레코드를 생성하고 상태·원장 스냅샷을 저장합니다.

Windows:

```powershell
.\venv\Scripts\python.exe scripts/verify_persistence.py prepare http://127.0.0.1:8000 persistence-evidence.json
```

Ubuntu:

```bash
venv/bin/python scripts/verify_persistence.py prepare http://127.0.0.1:8000 persistence-evidence.json
```

2) Uvicorn을 `Ctrl+C`로 종료한 뒤 같은 명령으로 다시 실행합니다.

3) 다시 켜진 서버에 대해 확인합니다.

Windows:

```powershell
.\venv\Scripts\python.exe scripts/verify_persistence.py check http://127.0.0.1:8000 persistence-evidence.json
```

Ubuntu:

```bash
venv/bin/python scripts/verify_persistence.py check http://127.0.0.1:8000 persistence-evidence.json
```

결제 1건, 정산 배치 1건, 원장 5줄이 재시작 이후에도 동일한지 확인합니다. 증거 파일과 합성 데이터는 필요할 때까지 보관하세요.

## 9. Alembic 사용법

ORM 모델을 변경한 뒤에는 마이그레이션 파일을 생성하고 검토한 다음 적용합니다.

```bash
# 모델 변경사항을 기준으로 후보 마이그레이션 생성
python -m alembic revision --autogenerate -m "add payment memo"

# 생성된 migrations/versions/*.py 파일을 열어 upgrade/downgrade 내용을 검토

# DB에 적용
python -m alembic upgrade head

# 현재 적용 버전 확인
python -m alembic current

# 이전 revision 하나로 되돌리기 (개발 DB에서만 신중히 사용)
python -m alembic downgrade -1
```

Autogenerate는 변경 후보를 생성하는 기능이며 모든 변경을 완벽하게 판단하지는 않습니다. 공식 문서도 생성된 마이그레이션을 사람이 검토해야 한다고 안내합니다. 운영 데이터가 있는 DB에서 downgrade를 실행하기 전에는 백업과 데이터 영향 확인이 필요합니다.

## 10. 구현 범위 및 제한

- PostgreSQL 16 + SQLAlchemy 2.0 동기 세션 + psycopg2 드라이버 기반입니다.
- Alembic 초기 마이그레이션을 포함합니다.
- PG 인증·승인은 Mock으로 동작합니다. 실제 카드번호, PG API Key, 은행 이체를 처리하지 않습니다.
- 수수료 3%와 KRW 단일 통화는 교육용 고정값입니다.
- 로그인, 역할 기반 권한, 실제 정산 송금, 환불·부분취소, PG Webhook 검증, 비밀관리 서비스 연동은 후속 범위입니다.
- 이 코드는 교육·프로토타입 목적이며 실제 금융 서비스 운영에 사용해서는 안 됩니다.
