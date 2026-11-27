"""Verify payment, settlement, and ledger rows survive an API process restart.

Usage:
  python scripts/verify_persistence.py prepare http://127.0.0.1:8000 persistence.json
  # Restart Uvicorn, then:
  python scripts/verify_persistence.py check http://127.0.0.1:8000 persistence.json

The generated synthetic records are intentionally retained as an audit trail.
Use a dedicated training database, never production.
"""
import json
import sys
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from uuid import uuid4


def call(base: str, method: str, path: str, body=None):
    raw = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
    request = Request(
        base.rstrip("/") + path,
        data=raw,
        method=method,
        headers={"Content-Type": "application/json"},
    )
    try:
        response = urlopen(request, timeout=20)
    except HTTPError as exc:
        payload = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {exc.code} {method} {path}: {payload}") from exc
    with response:
        data = response.read()
        return json.loads(data) if data else None


def snapshot(base: str, payment_id: int, batch_id: int):
    payment = call(base, "GET", f"/api/v1/payments/{payment_id}")
    batch = call(base, "GET", f"/api/v1/settlements/batches/{batch_id}")
    ledger = call(base, "GET", f"/api/v1/payments/{payment_id}/ledger")
    return {"payment": payment, "batch": batch, "ledger": ledger}


def main():
    if len(sys.argv) != 4 or sys.argv[1] not in {"prepare", "check"}:
        raise SystemExit(
            "Usage: python scripts/verify_persistence.py prepare|check BASE_URL evidence.json"
        )
    mode, base, evidence_name = sys.argv[1:]
    evidence = Path(evidence_name).resolve()

    try:
        if mode == "prepare":
            if evidence.exists():
                raise SystemExit(f"Evidence file already exists; choose a new filename: {evidence}")
            suffix = uuid4().hex[:10].upper()
            seller_id = "PERSIST-SELLER-" + suffix
            payment = call(base, "POST", "/api/v1/payments", {
                "idempotency_key": "PERSIST-" + suffix,
                "order_id": "PERSIST-ORDER-" + suffix,
                "buyer_id": "PERSIST-BUYER-" + suffix,
                "seller_id": seller_id,
                "amount": 123456,
                "currency": "KRW",
            })
            payment_id = payment["id"]
            call(base, "POST", f"/api/v1/payments/{payment_id}/authenticate", {"result": "success"})
            call(base, "POST", f"/api/v1/payments/{payment_id}/authorize", {"decision": "approve"})
            batch = call(base, "POST", "/api/v1/settlements/batches", {"seller_id": seller_id})
            batch_id = batch["id"]
            call(base, "POST", f"/api/v1/settlements/batches/{batch_id}/execute")
            data = snapshot(base, payment_id, batch_id)
            evidence.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
            print(f"PASS: created persistence evidence for payment={payment_id}, batch={batch_id}")
            print(f"Evidence saved: {evidence}")
            print("Now restart the FastAPI process, then run this script with 'check'.")
        else:
            if not evidence.is_file():
                raise SystemExit(f"Evidence file not found: {evidence}")
            before = json.loads(evidence.read_text(encoding="utf-8"))
            payment_id = before["payment"]["id"]
            batch_id = before["batch"]["id"]
            after = snapshot(base, payment_id, batch_id)
            if after != before:
                raise SystemExit("FAIL: payment, batch, or ledger data changed or disappeared after restart")
            if after["payment"]["status"] != "SETTLED" or after["batch"]["status"] != "COMPLETED":
                raise SystemExit("FAIL: evidence does not contain a completed settlement")
            if len(after["ledger"]) != 5:
                raise SystemExit("FAIL: expected 5 ledger lines (3 approval + 2 settlement)")
            print(f"PASS: payment={payment_id}, batch={batch_id}, and all 5 ledger lines survived restart")
    except (URLError, TimeoutError) as exc:
        raise SystemExit(f"Cannot reach API at {base}: {exc}. Start Uvicorn first.") from exc


if __name__ == "__main__":
    main()
