# PayLedger PostgreSQL Edition — 학습 산출물

- PostgreSQL 16 데이터베이스 연결 및 접속 확인
- SQLAlchemy ORM 모델: payments, ledger_entries, settlement_batches
- Alembic 초기 revision 및 스키마 업그레이드 절차
- 결제 요청 / 인증 성공·실패 / 승인·거절 API
- 결제 승인 원장 3줄 및 판매자 정산 원장 2줄 생성
- 차변·대변 균형 검증
- DB UNIQUE 제약을 통한 멱등성 키 중복 방지
- 결제 상태 변경과 원장 기록의 단일 DB 트랜잭션 처리
- 정산 배치의 중복 실행 방지
- Swagger 및 자동 HTTP 계약 검증
- API 프로세스 재시작 전후 DB 영속성 검증

범위 외: 실 PG사 연동, 실제 송금, 로그인·권한, 카드정보 저장, 환불·부분취소, 웹훅 서명 검증, 운영 수준의 회계 정책.
