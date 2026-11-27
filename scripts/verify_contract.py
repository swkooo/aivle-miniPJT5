"""Exercise the PayLedger PostgreSQL HTTP contract using synthetic records.

Financial and ledger records are retained as an audit trail. This script
intentionally leaves its synthetic records in the dedicated training database.
"""
import json
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from uuid import uuid4

BASE = sys.argv[1].rstrip("/") if len(sys.argv) > 1 else "http://127.0.0.1:8000"
checks = 0
suffix = uuid4().hex[:10].upper()


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def call(method, path, body=None):
    raw = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
    request = Request(
        BASE + path,
        data=raw,
        method=method,
        headers={"Content-Type": "application/json"},
    )
    try:
        response = urlopen(request, timeout=15)
    except HTTPError as error:
        response = error
    with response:
        raw_response = response.read()
        parsed = json.loads(raw_response) if raw_response else None
        return response.status, parsed, len(raw_response)


def expect(method, path, status, body=None):
    global checks
    actual_status, parsed, byte_count = call(method, path, body)
    checks += 1
    require(
        actual_status == status,
        f"{method} {path}: expected HTTP {status}, received HTTP {actual_status}; body={parsed}",
    )
    return parsed, byte_count


def create_payment(key, order, seller, amount):
    payload = {
        "idempotency_key": key,
        "order_id": order,
        "buyer_id": "BUYER-" + suffix,
        "seller_id": seller,
        "amount": amount,
        "currency": "KRW",
    }
    response, _ = expect("POST", "/api/v1/payments", 201, payload)
    require(type(response.get("id")) is int and response["id"] > 0, "POST must return a positive integer ID")
    require(response["status"] == "REQUESTED", "New payments must start as REQUESTED")
    return response


def assert_balanced(entries, label):
    debit = sum(row["amount"] for row in entries if row["side"] == "DEBIT")
    credit = sum(row["amount"] for row in entries if row["side"] == "CREDIT")
    require(debit == credit and debit > 0, f"{label} journal is not balanced: debit={debit}, credit={credit}")


try:
    health, _ = expect("GET", "/health", 200)
    require(health == {"status": "ok", "storage": "postgresql"}, "Unexpected health response")

    # Happy path: create -> authenticate -> authorize -> ledger -> settle.
    payment = create_payment("TEST-" + suffix + "-1", "ORDER-" + suffix + "-1", "SELLER-" + suffix, 100000)
    payment_id = payment["id"]
    detail, _ = expect("GET", f"/api/v1/payments/{payment_id}", 200)
    require(detail == payment, "Payment detail must preserve the created fields")

    listing, _ = expect(
        "GET",
        "/api/v1/payments?" + urlencode({"status": "REQUESTED", "seller_id": "SELLER-" + suffix}),
        200,
    )
    require([row["id"] for row in listing] == [payment_id], "Payment filters must return the matching payment")
    duplicate_payload = {
        "idempotency_key": "TEST-" + suffix + "-1",
        "order_id": "ORDER-DUPLICATE",
        "buyer_id": "BUYER-DUPLICATE",
        "seller_id": "SELLER-" + suffix,
        "amount": 100000,
        "currency": "KRW",
    }
    expect("POST", "/api/v1/payments", 409, duplicate_payload)
    expect("POST", "/api/v1/payments", 422, {"order_id": "MISSING-KEY"})
    expect("POST", "/api/v1/payments", 422, {
        "idempotency_key": "BAD-" + suffix, "order_id": "O-1", "buyer_id": "B-1",
        "seller_id": "S-1", "amount": "1000", "currency": "KRW",
    })
    expect("POST", "/api/v1/payments", 422, {
        "idempotency_key": "BAD-EXTRA-" + suffix, "order_id": "O-1", "buyer_id": "B-1",
        "seller_id": "S-1", "amount": 1000, "currency": "KRW", "unexpected": True,
    })

    auth, _ = expect("POST", f"/api/v1/payments/{payment_id}/authenticate", 200, {"result": "success"})
    require(auth["status"] == "AUTHENTICATED", "Authentication success must move to AUTHENTICATED")
    expect("POST", f"/api/v1/payments/{payment_id}/authenticate", 400, {"result": "success"})
    approved, _ = expect("POST", f"/api/v1/payments/{payment_id}/authorize", 200, {"decision": "approve"})
    require(approved["status"] == "APPROVED", "Approval must move payment to APPROVED")
    require(approved["platform_fee_amount"] == 3000, "3% fee on 100,000 KRW must be 3,000 KRW")
    require(approved["seller_payout_amount"] == 97000, "Seller payout should be 97,000 KRW")
    payment_entries, _ = expect("GET", f"/api/v1/payments/{payment_id}/ledger", 200)
    require(len(payment_entries) == 3, "Approved payment must create three journal lines")
    assert_balanced(payment_entries, "payment approval")

    # Authentication failure path.
    failed_auth = create_payment(
        "TEST-" + suffix + "-2", "ORDER-" + suffix + "-2", "SELLER-" + suffix, 30000
    )
    failed_auth_id = failed_auth["id"]
    auth_failed, _ = expect(
        "POST", f"/api/v1/payments/{failed_auth_id}/authenticate", 200, {"result": "failure"}
    )
    require(auth_failed["status"] == "AUTH_FAILED", "Failed authentication must move to AUTH_FAILED")
    expect("POST", f"/api/v1/payments/{failed_auth_id}/authorize", 400, {"decision": "approve"})
    failed_ledger, _ = expect("GET", f"/api/v1/payments/{failed_auth_id}/ledger", 200)
    require(failed_ledger == [], "Authentication failure must not create ledger entries")

    # Authorization decline path.
    declined = create_payment(
        "TEST-" + suffix + "-3", "ORDER-" + suffix + "-3", "SELLER-" + suffix, 55000
    )
    declined_id = declined["id"]
    expect("POST", f"/api/v1/payments/{declined_id}/authenticate", 200, {"result": "success"})
    declined_result, _ = expect(
        "POST", f"/api/v1/payments/{declined_id}/authorize", 200, {"decision": "decline"}
    )
    require(declined_result["status"] == "DECLINED", "Declined authorization must move to DECLINED")
    declined_ledger, _ = expect("GET", f"/api/v1/payments/{declined_id}/ledger", 200)
    require(declined_ledger == [], "Declined payment must not create ledger entries")

    # Settlement batch: includes only the approved and unbatched payment.
    seller_id = "SELLER-" + suffix
    batch, _ = expect("POST", "/api/v1/settlements/batches", 201, {"seller_id": seller_id})
    batch_id = batch["id"]
    require(batch["payment_ids"] == [payment_id], "Only approved, unbatched payment should enter the batch")
    require(batch["total_gross_amount"] == 100000, "Unexpected settlement gross amount")
    require(batch["total_fee_amount"] == 3000, "Unexpected settlement fee amount")
    require(batch["total_payout_amount"] == 97000, "Unexpected settlement payout amount")
    expect("POST", "/api/v1/settlements/batches", 400, {"seller_id": seller_id})
    batch_detail, _ = expect("GET", f"/api/v1/settlements/batches/{batch_id}", 200)
    require(batch_detail == batch, "Settlement batch detail must preserve created fields")
    completed, _ = expect("POST", f"/api/v1/settlements/batches/{batch_id}/execute", 200)
    require(completed["status"] == "COMPLETED", "Executed batch must be COMPLETED")
    completed_again, _ = expect("POST", f"/api/v1/settlements/batches/{batch_id}/execute", 200)
    require(completed_again == completed, "Repeated settlement execution must be idempotent")

    settled_payment, _ = expect("GET", f"/api/v1/payments/{payment_id}", 200)
    require(settled_payment["status"] == "SETTLED", "Payment should be SETTLED after batch execution")
    final_entries, _ = expect("GET", f"/api/v1/payments/{payment_id}/ledger", 200)
    require(len(final_entries) == 5, "Settled payment must have three approval and two settlement journal lines")
    assert_balanced([e for e in final_entries if e["entry_type"] == "PAYMENT_APPROVED"], "payment approval")
    assert_balanced([e for e in final_entries if e["entry_type"] == "SELLER_SETTLEMENT"], "seller settlement")
    all_entries, _ = expect("GET", "/api/v1/ledger?payment_id=" + str(payment_id), 200)
    require(len(all_entries) == 5, "Global ledger filter must return the five expected lines")
    batch_list, _ = expect("GET", "/api/v1/settlements/batches?seller_id=" + seller_id, 200)
    require([row["id"] for row in batch_list] == [batch_id], "Settlement batch filter failed")

    # Error and terminal-state checks.
    expect("POST", f"/api/v1/payments/{payment_id}/authorize", 400, {"decision": "approve"})
    expect("GET", "/api/v1/payments/999999", 404)
    expect("GET", "/api/v1/payments/0", 422)
    expect("GET", "/api/v1/settlements/batches/999999", 404)
    expect("POST", "/api/v1/settlements/batches/999999/execute", 404)
    expect("POST", "/api/v1/settlements/batches", 400, {"seller_id": "SELLER-NO-APPROVAL"})
    expect("POST", f"/api/v1/payments/{declined_id}/authenticate", 400, {"result": "success"})

except (URLError, TimeoutError) as exc:
    raise SystemExit(f"Cannot reach API at {BASE}: {exc}. Start Uvicorn first.") from exc

print(
    f"PASS: {checks} HTTP checks; payment CRUD/read/filter/idempotency/authentication/"
    "approval/decline/double-entry-ledger/settlement/idempotent-execution/422/400/404."
)
print("NOTE: synthetic payment, settlement, and ledger records remain in PostgreSQL by design.")
print("Use a dedicated training database; do not point this script at production data.")
