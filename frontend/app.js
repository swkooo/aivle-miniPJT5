// 구매자, 판매자, 관리자 화면을 나누는 테스트 스크립트
const ACCOUNTS = {
  buyer: { password: "buyer123", role: "buyer", label: "구매자", buyerId: "BUYER-001" },
  seller: { password: "seller123", role: "seller", label: "판매자", sellerId: "SELLER-001" },
  admin: { password: "admin123", role: "admin", label: "관리자" },
};

const STATUS_LABEL = {
  REQUESTED: "요청",
  AUTHENTICATED: "인증됨",
  AUTH_FAILED: "인증 실패",
  APPROVED: "승인",
  DECLINED: "거절",
  SETTLED: "정산 완료",
};

const SESSION_KEY = "payledger-session";

const state = {
  session: null,
  payments: [],
  selectedId: null,
  ledger: [],
  batches: [],
  account: null,
  report: null,
  reconciliation: null,
  busy: false,
};

const $ = (selector) => document.querySelector(selector);

function won(amount) {
  if (amount == null) return "-";
  return `${new Intl.NumberFormat("ko-KR").format(amount)}원`;
}

function statusTag(status) {
  return `<span class="status ${status}">${STATUS_LABEL[status] || status}</span>`;
}

function errorMessage(data, status) {
  const detail = data && data.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail.map((item) => item.msg).join(" ");
  }
  return `요청에 실패했습니다. (${status})`;
}

function notify(kind, message) {
  const notice = $("#notice");
  notice.hidden = !message;
  notice.className = kind === "error" ? "notice error" : "notice";
  notice.textContent = message || "";
}

async function api(path, options = {}) {
  const response = await fetch(path, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...(options.headers || {}),
    },
  });
  const text = await response.text();
  const data = text ? JSON.parse(text) : null;
  if (!response.ok) throw new Error(errorMessage(data, response.status));
  return data;
}

function selectedPayment() {
  return state.payments.find((payment) => payment.id === state.selectedId) || null;
}

function showLogin(message) {
  $("#app-view").hidden = true;
  $("#login-view").hidden = false;
  const error = $("#login-error");
  error.hidden = !message;
  error.textContent = message || "";
}

function showApp() {
  $("#login-view").hidden = true;
  $("#app-view").hidden = false;
  $("#role-label").textContent = `${state.session.label} · ${state.session.buyerId || state.session.sellerId || "전체"}`;
  $("#buyer-view").hidden = state.session.role !== "buyer";
  $("#seller-view").hidden = state.session.role !== "seller";
  $("#admin-view").hidden = state.session.role !== "admin";
  if (state.session.buyerId) $("#buyer-caption").textContent = `${state.session.buyerId} 계정으로 요청합니다.`;
  if (state.session.sellerId) $("#seller-caption").textContent = `${state.session.sellerId} 거래만 표시합니다.`;
}

async function loadHealth() {
  const health = $("#health");
  try {
    const data = await api("/health");
    health.textContent = data.storage === "postgresql" ? "DB 연결됨" : "연결됨";
    health.className = "pill ok";
  } catch (error) {
    health.textContent = "DB 연결 안 됨";
    health.className = "pill bad";
  }
}

async function loadRoleData() {
  const session = state.session;
  if (session.role === "buyer") {
    state.payments = await api(`/api/v1/payments?buyer_id=${encodeURIComponent(session.buyerId)}`);
    state.account = await api(`/api/v1/users/${encodeURIComponent(session.buyerId)}`);
    state.ledger = [];
    state.batches = [];
    state.report = null;
    state.reconciliation = null;
  } else if (session.role === "seller") {
    const sellerId = encodeURIComponent(session.sellerId);
    state.payments = await api(`/api/v1/payments?seller_id=${sellerId}`);
    state.batches = await api(`/api/v1/settlements/batches?seller_id=${sellerId}`);
    state.account = await api(`/api/v1/users/${sellerId}`);
    state.report = await api(`/api/v1/reports/payments?seller_id=${sellerId}`);
    state.ledger = [];
    state.reconciliation = null;
    state.selectedId = null;
  } else {
    const status = $("#admin-status").value;
    const query = status ? `?status=${encodeURIComponent(status)}` : "";
    state.payments = await api(`/api/v1/payments${query}`);
    state.batches = await api("/api/v1/settlements/batches");
    state.report = await api("/api/v1/reports/payments");
    state.reconciliation = await api("/api/v1/reports/reconciliation");
    state.account = null;
    if (state.selectedId && !selectedPayment()) state.selectedId = null;
    state.ledger = state.selectedId ? await api(`/api/v1/payments/${state.selectedId}/ledger`) : [];
  }
}

function paymentRows(target, columns) {
  const body = $(target);
  if (!state.payments.length) {
    body.innerHTML = `<tr><td colspan="${columns}" class="empty">표시할 결제가 없습니다.</td></tr>`;
    return;
  }
  body.innerHTML = state.payments.map((payment) => {
    const selected = payment.id === state.selectedId ? "selected" : "";
    if (target === "#buyer-rows") {
      return `<tr data-id="${payment.id}" class="${selected}">
        <td>${escapeHtml(payment.order_id)}</td>
        <td>${escapeHtml(payment.seller_id)}</td>
        <td class="num">${won(payment.amount)}</td>
        <td>${statusTag(payment.status)}</td>
      </tr>`;
    }
    if (target === "#seller-rows") {
      return `<tr>
        <td>${escapeHtml(payment.order_id)}</td>
        <td>${escapeHtml(payment.buyer_id)}</td>
        <td class="num">${won(payment.amount)}</td>
        <td class="num">${won(payment.platform_fee_amount)}</td>
        <td class="num">${won(payment.seller_payout_amount)}</td>
        <td>${statusTag(payment.status)}</td>
      </tr>`;
    }
    return `<tr data-id="${payment.id}" class="${selected}">
      <td>${payment.id}</td>
      <td>${escapeHtml(payment.buyer_id)}</td>
      <td>${escapeHtml(payment.seller_id)}</td>
      <td class="num">${won(payment.amount)}</td>
      <td>${statusTag(payment.status)}</td>
    </tr>`;
  }).join("");
}

function reportMarkup(report) {
  if (!report) return "";
  const items = [
    ["총 결제액", report.gross_amount],
    ["승인액", report.approved_amount],
    ["거절액", report.declined_amount],
    ["인증 실패액", report.auth_failed_amount],
    ["플랫폼 수수료", report.platform_fee_amount],
    ["정산 예정", report.payout_pending_amount],
    ["정산 완료", report.payout_completed_amount],
  ];
  return items.map(([label, amount]) => `<div><dt>${label}</dt><dd>${won(amount)}</dd></div>`).join("");
}

function renderBuyerActions() {
  const box = $("#buyer-actions");
  const payment = selectedPayment();
  if (!payment) {
    box.innerHTML = "";
    return;
  }
  if (payment.status !== "REQUESTED") {
    box.innerHTML = `<p>이 결제는 ${STATUS_LABEL[payment.status]} 상태입니다.</p>`;
    return;
  }
  box.innerHTML = `
    <button type="button" data-action="auth-success" class="primary" ${state.busy ? "disabled" : ""}>인증 성공</button>
    <button type="button" data-action="auth-failure" class="danger" ${state.busy ? "disabled" : ""}>인증 실패</button>
  `;
}

function renderAdminActions() {
  const box = $("#admin-actions");
  const payment = selectedPayment();
  if (!payment) {
    box.innerHTML = "";
    return;
  }
  if (payment.status !== "AUTHENTICATED") {
    box.innerHTML = `<p>#${payment.id}는 ${STATUS_LABEL[payment.status]} 상태라 승인할 수 없습니다.</p>`;
    return;
  }
  box.innerHTML = `
    <button type="button" data-action="approve" class="primary" ${state.busy ? "disabled" : ""}>승인</button>
    <button type="button" data-action="decline" class="danger" ${state.busy ? "disabled" : ""}>거절</button>
  `;
}

function renderLedger() {
  const body = $("#ledger-rows");
  const balance = $("#ledger-balance");
  if (!state.selectedId) {
    body.innerHTML = `<tr><td colspan="4" class="empty">결제를 선택하세요.</td></tr>`;
    balance.textContent = "";
    return;
  }
  if (!state.ledger.length) {
    body.innerHTML = `<tr><td colspan="4" class="empty">아직 원장 기록이 없습니다.</td></tr>`;
    balance.textContent = "";
    return;
  }
  body.innerHTML = state.ledger.map((line) => `
    <tr>
      <td>${line.entry_type === "PAYMENT_APPROVED" ? "승인" : "정산"}</td>
      <td>${escapeHtml(line.account_code)}</td>
      <td>${line.side === "DEBIT" ? "차변" : "대변"}</td>
      <td class="num">${won(line.amount)}</td>
    </tr>
  `).join("");
  const debit = state.ledger.filter((line) => line.side === "DEBIT").reduce((sum, line) => sum + line.amount, 0);
  const credit = state.ledger.filter((line) => line.side === "CREDIT").reduce((sum, line) => sum + line.amount, 0);
  const matched = debit === credit && debit > 0;
  balance.className = matched ? "balance ok" : "balance bad";
  balance.textContent = `차변 ${won(debit)} · 대변 ${won(credit)} · ${matched ? "균형" : "불균형"}`;
}

function batchCard(batch, canExecute) {
  const pending = batch.status === "PENDING";
  const action = canExecute
    ? `<button type="button" data-batch="${batch.id}" ${!pending || state.busy ? "disabled" : ""}>지급</button>`
    : "";
  const seller = state.session.role === "admin" ? `${escapeHtml(batch.seller_id)} · ` : "";
  return `
    <article class="batch">
      <div class="batch-top">
        <strong>${seller}#${batch.id} ${pending ? "대기" : "완료"}</strong>
        ${action}
      </div>
      <p>${batch.payment_ids.length}건 · 지급 ${won(batch.total_payout_amount)} · 수수료 ${won(batch.total_fee_amount)}</p>
    </article>
  `;
}

function renderSeller() {
  $("#seller-cash").textContent = state.account
    ? `보유 현금 ${won(state.account.cash_balance)}`
    : "보유 현금 확인 중";
  $("#seller-report").innerHTML = reportMarkup(state.report);
  paymentRows("#seller-rows", 6);
  const ready = state.payments.filter((payment) => payment.status === "APPROVED" && !payment.settlement_batch_id);
  const payout = ready.reduce((sum, payment) => sum + (payment.seller_payout_amount || 0), 0);
  $("#settle-ready").textContent = ready.length
    ? `정산 가능한 승인 ${ready.length}건, 지급 예정 ${won(payout)}`
    : "승인된 미정산 건이 없습니다.";
  $("#request-settlement").disabled = state.busy || ready.length === 0;
  const list = $("#seller-batches");
  list.innerHTML = state.batches.length
    ? state.batches.map((batch) => batchCard(batch, false)).join("")
    : `<p class="hint">아직 정산 요청이 없습니다.</p>`;
}

function render() {
  if (!state.session) return;
  if (state.session.role === "buyer") {
    $("#buyer-cash").textContent = state.account
      ? `보유 현금 ${won(state.account.cash_balance)}`
      : "보유 현금 확인 중";
    paymentRows("#buyer-rows", 4);
    renderBuyerActions();
  } else if (state.session.role === "seller") {
    renderSeller();
  } else {
    $("#admin-report").innerHTML = reportMarkup(state.report);
    const summary = $("#recon-summary");
    const list = $("#recon-list");
    const report = state.reconciliation;
    if (!report) {
      summary.textContent = "대사를 불러오는 중입니다.";
      list.innerHTML = "";
    } else if (report.mismatch_count === 0) {
      summary.textContent = `결제 ${report.checked_payments}건을 확인했고 불일치가 없습니다.`;
      list.innerHTML = "";
    } else {
      summary.textContent = `결제 ${report.checked_payments}건 중 불일치 ${report.mismatch_count}건입니다.`;
      list.innerHTML = report.mismatches.map((item) => (
        `<li>결제 #${item.payment_id} ${escapeHtml(item.reason)}</li>`
      )).join("");
    }
    paymentRows("#admin-rows", 5);
    renderAdminActions();
    renderLedger();
    const batches = $("#admin-batches");
    batches.innerHTML = state.batches.length
      ? state.batches.map((batch) => batchCard(batch, true)).join("")
      : `<p class="hint">정산 요청이 없습니다.</p>`;
  }
  document.querySelectorAll("#app-view button.primary, #buyer-reload, #seller-reload, #admin-reload, #reset-data").forEach((button) => {
    if (!button.dataset.action && button.id !== "request-settlement") button.disabled = state.busy;
  });
}

function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function newKey() {
  const stamp = new Date().toISOString().replace(/\D/g, "").slice(0, 14);
  return `DEMO-${stamp}-${Math.random().toString(36).slice(2, 6).toUpperCase()}`;
}

async function run(action) {
  if (state.busy) return;
  state.busy = true;
  render();
  try {
    await action();
  } catch (error) {
    notify("error", error.message);
  } finally {
    state.busy = false;
    render();
  }
}

async function enter(session) {
  state.session = session;
  state.selectedId = null;
  state.payments = [];
  state.ledger = [];
  state.batches = [];
  sessionStorage.setItem(SESSION_KEY, JSON.stringify(session));
  notify("", "");
  showApp();
  await loadHealth();
  await run(loadRoleData);
}

$("#login-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const id = $("#login-id").value.trim();
  const password = $("#login-password").value;
  const account = ACCOUNTS[id];
  if (!account || account.password !== password) {
    showLogin("아이디 또는 비밀번호가 올바르지 않습니다.");
    return;
  }
  enter({
    id,
    role: account.role,
    label: account.label,
    buyerId: account.buyerId,
    sellerId: account.sellerId,
  });
});

$("#logout").addEventListener("click", () => {
  sessionStorage.removeItem(SESSION_KEY);
  state.session = null;
  $("#login-password").value = "";
  showLogin("");
});

$("#create-form").addEventListener("submit", (event) => {
  event.preventDefault();
  run(async () => {
    const created = await api("/api/v1/payments", {
      method: "POST",
      body: JSON.stringify({
        idempotency_key: newKey(),
        order_id: $("#order-id").value.trim(),
        buyer_id: state.session.buyerId,
        seller_id: $("#seller-id").value.trim(),
        amount: Number.parseInt($("#amount").value, 10),
        currency: "KRW",
      }),
    });
    state.selectedId = created.id;
    await loadRoleData();
    notify("ok", `${created.order_id} 결제를 요청했습니다.`);
  });
});

$("#buyer-rows").addEventListener("click", (event) => {
  const row = event.target.closest("tr[data-id]");
  if (!row || state.busy) return;
  state.selectedId = Number(row.dataset.id);
  render();
});

$("#buyer-actions").addEventListener("click", (event) => {
  const button = event.target.closest("[data-action]");
  if (!button || !state.selectedId) return;
  const id = state.selectedId;
  const success = button.dataset.action === "auth-success";
  run(async () => {
    await api(`/api/v1/payments/${id}/authenticate`, {
      method: "POST",
      body: JSON.stringify({ result: success ? "success" : "failure", note: null }),
    });
    await loadRoleData();
    notify("ok", success ? "인증에 성공했습니다." : "인증에 실패했습니다.");
  });
});

$("#seller-reload").addEventListener("click", () => run(loadRoleData));
$("#buyer-reload").addEventListener("click", () => run(loadRoleData));
$("#admin-reload").addEventListener("click", () => run(loadRoleData));
$("#admin-status").addEventListener("change", () => run(loadRoleData));

$("#request-settlement").addEventListener("click", () => {
  run(async () => {
    const batch = await api("/api/v1/settlements/batches", {
      method: "POST",
      body: JSON.stringify({ seller_id: state.session.sellerId }),
    });
    await loadRoleData();
    notify("ok", `정산 #${batch.id}를 요청했습니다. 관리자 지급을 기다립니다.`);
  });
});

$("#admin-rows").addEventListener("click", (event) => {
  const row = event.target.closest("tr[data-id]");
  if (!row || state.busy) return;
  state.selectedId = Number(row.dataset.id);
  run(async () => {
    state.ledger = await api(`/api/v1/payments/${state.selectedId}/ledger`);
    render();
  });
});

$("#admin-actions").addEventListener("click", (event) => {
  const button = event.target.closest("[data-action]");
  if (!button || !state.selectedId) return;
  const id = state.selectedId;
  const approve = button.dataset.action === "approve";
  run(async () => {
    await api(`/api/v1/payments/${id}/authorize`, {
      method: "POST",
      body: JSON.stringify({ decision: approve ? "approve" : "decline", note: null }),
    });
    await loadRoleData();
    notify("ok", approve ? `결제 #${id}를 승인했습니다.` : `결제 #${id}를 거절했습니다.`);
  });
});

$("#reset-data").addEventListener("click", () => {
  if (!window.confirm("결제, 원장, 정산 기록을 모두 지울까요? 사용자 계정은 유지됩니다.")) return;
  run(async () => {
    const result = await api("/api/v1/admin/reset", {
      method: "POST",
      body: JSON.stringify({ confirm: "RESET" }),
    });
    state.selectedId = null;
    await loadRoleData();
    notify("ok", `결제 ${result.payments_deleted}건을 지우고 현금을 초기화했습니다.`);
  });
});

$("#admin-batches").addEventListener("click", (event) => {
  const button = event.target.closest("[data-batch]");
  if (!button) return;
  const id = Number(button.dataset.batch);
  run(async () => {
    await api(`/api/v1/settlements/batches/${id}/execute`, { method: "POST" });
    await loadRoleData();
    notify("ok", `정산 #${id}를 지급했습니다.`);
  });
});

const saved = sessionStorage.getItem(SESSION_KEY);
if (saved) {
  enter(JSON.parse(saved)).catch(() => showLogin(""));
} else {
  showLogin("");
}
