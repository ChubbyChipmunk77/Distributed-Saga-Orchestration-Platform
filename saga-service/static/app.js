// Plain JavaScript, no build step. Text goes in with textContent only, never innerHTML,
// because error messages and payloads come from other people's services.
const $ = (selector) => document.querySelector(selector);
const state = { token: sessionStorage.getItem("token"), signup: false, tab: "sagas",
  saga: null, limit: 20 };

const EXAMPLE = {
  name: "my_flow", version: 1, saga_timeout_s: 120,
  steps: [{ name: "reserve", action: { url: "http://127.0.0.1:8101/flight/reserve" },
    compensation: { url: "http://127.0.0.1:8101/flight/release" } }],
};

async function api(path, options = {}) {
  const headers = { "Content-Type": "application/json", ...options.headers };
  if (state.token) headers.Authorization = `Bearer ${state.token}`;
  const response = await fetch(path, { ...options, headers,
    body: options.body && JSON.stringify(options.body) });
  if (response.status === 204) return null;
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    if (response.status === 401 && !path.startsWith("/auth/login")) logout();
    throw new Error(data?.error?.message || `Request failed (${response.status})`);
  }
  return data;
}

function showError(error) {
  $("#error").textContent = error ? error.message : "";
  $("#error").hidden = !error;
}

// every button and form goes through this, so errors always end up on screen
const safely = (action) => async (event) => {
  event?.preventDefault();
  try { showError(null); await action(event); } catch (error) { showError(error); }
};

function button(text, action) {
  const node = document.createElement("button");
  node.textContent = text;
  node.className = "quiet";
  node.type = "button";
  node.onclick = safely(async (event) => { event.stopPropagation(); await action(); });
  return node;
}

function table(selector, headings, rows, onClick) {
  const node = $(selector);
  node.replaceChildren();
  const head = node.insertRow();
  for (const heading of headings) head.appendChild(document.createElement("th")).textContent = heading;
  rows.forEach((row, index) => {
    const tr = node.insertRow();
    for (const value of row) {
      const td = tr.insertCell();
      if (value instanceof Node) { td.appendChild(value); continue; }
      td.textContent = value ?? "-";
      if (/^[A-Z_]+$/.test(value)) td.className = value;
    }
    if (onClick) {
      tr.className = "clickable";
      tr.tabIndex = 0;
      tr.onclick = safely(() => onClick(index));
      tr.onkeydown = (event) => { if (event.key === "Enter") tr.onclick(event); };
    }
  });
  if (!rows.length) node.insertRow().insertCell().textContent = "Nothing here yet.";
}

const time = (value) => (value ? new Date(value).toLocaleString() : "-");

function showSecrets(lines) {
  $("#secrets-text").textContent = lines.join("\n");
  $("#secrets").hidden = false;
}

const loaders = {
  async sagas() {
    const [page, definitions] = await Promise.all(
      [api(`/v1/sagas?limit=${state.limit}`), api("/v1/saga-definitions")]);
    table("#saga-table", ["Definition", "Status", "Started", "ID"],
      page.items.map((s) => [`${s.definition} v${s.version}`, s.status, time(s.created_at), s.id]),
      async (index) => { state.saga = page.items[index].id; await loadDetail(); });
    $("#more").hidden = !page.next_cursor || state.limit >= 100;

    const select = $("#saga-form select");
    const chosen = select.value;
    select.replaceChildren(...definitions.map(
      (d) => new Option(`${d.name} v${d.version}`, `${d.name}:${d.version}`)));
    if (chosen) select.value = chosen;
    if (state.saga) await loadDetail();
  },
  async definitions() {
    const rows = await api("/v1/saga-definitions");
    table("#definition-table", ["Name", "Version", "Steps", "Created"], rows.map((d) =>
      [d.name, d.version, d.spec.steps.map((s) => s.name).join(" → "), time(d.created_at)]));
  },
  async webhooks() {
    const [endpoints, deliveries] = await Promise.all(
      [api("/v1/webhook-endpoints"), api("/v1/webhook-deliveries")]);
    table("#webhook-table", ["URL", "Events", ""], endpoints.map((e) =>
      [e.url, e.event_types.join(", "), button("Remove", async () => {
        if (!confirm(`Remove ${e.url}?`)) return;
        await api(`/v1/webhook-endpoints/${e.id}`, { method: "DELETE" });
        await loaders.webhooks();
      })]));
    table("#delivery-table", ["Event", "Status", "Attempts", "Last error", "Created"],
      deliveries.map((d) => [d.event_id, d.status, d.attempts, d.last_error, time(d.created_at)]));
  },
  async keys() {
    const rows = await api("/v1/api-keys");
    table("#key-table", ["Key", "Created", "Last used", ""], rows.map((k) =>
      [`hm_live_${k.prefix}_…`, time(k.created_at), time(k.last_used_at),
        k.revoked_at ? "revoked" : button("Revoke", async () => {
          if (!confirm("Revoke this key? Services using it stop working.")) return;
          await api(`/v1/api-keys/${k.id}`, { method: "DELETE" });
          await loaders.keys();
        })]));
  },
};

async function loadDetail() {
  const id = state.saga;
  const [saga, timeline] = await Promise.all(
    [api(`/v1/sagas/${id}`), api(`/v1/sagas/${id}/timeline`)]);
  if (id !== state.saga) return;
  $("#saga-detail").hidden = false;
  $("#detail-title").textContent = `${saga.definition} · ${saga.status}`;
  $("#detail-reason").textContent = saga.failure_reason || "";
  $("#retry").hidden = saga.status !== "COMPENSATION_FAILED";
  table("#step-table", ["Step", "Phase", "Status", "Attempts", "Last error"], saga.steps.map(
    (s) => [s.step_name, s.phase, s.status, s.attempts, s.last_error]));
  table("#timeline-table", ["Time", "Step", "Phase", "Attempt", "HTTP", "Error", "ms"],
    timeline.map((a) => [time(a.created_at), a.step_name, a.phase, a.attempt_no, a.http_status,
      a.error, a.duration_ms]));
}

async function openTab(name) {
  state.tab = name;
  document.querySelectorAll("[data-panel]").forEach((p) => { p.hidden = p.dataset.panel !== name; });
  document.querySelectorAll("[data-tab]").forEach(
    (b) => b.classList.toggle("active", b.dataset.tab === name));
  await loaders[name]();
}

async function render() {
  const loggedIn = Boolean(state.token);
  $("#auth").hidden = loggedIn;
  $("#dashboard").hidden = !loggedIn;
  $("#account").hidden = !loggedIn;
  if (!loggedIn) return;
  $("#tenant-name").textContent = (await api("/auth/me")).name;
  await openTab(state.tab);
}

function logout() {
  sessionStorage.removeItem("token");
  Object.assign(state, { token: null, saga: null });
  $("#saga-detail").hidden = true;
  $("#secrets").hidden = true;
  $("#secrets-text").textContent = "";
  render();
}

$("#auth-switch").onclick = () => {
  state.signup = !state.signup;
  $("#auth-title").textContent = state.signup ? "Create account" : "Log in";
  $("#auth-switch").textContent = state.signup ? "I already have an account" : "New here? Create an account";
  $("#name-field").hidden = !state.signup;
  $("#name-field input").required = state.signup;
};

$("#auth-form").onsubmit = safely(async (event) => {
  const body = Object.fromEntries(new FormData(event.target));
  const data = await api(state.signup ? "/auth/signup" : "/auth/login", { method: "POST", body });
  state.token = data.access_token;
  sessionStorage.setItem("token", state.token);
  event.target.reset();
  if (data.api_key) showSecrets(
    [`API key:        ${data.api_key}`, `Signing secret: ${data.signing_secret}`]);
  await render();
});

$("#saga-form").onsubmit = safely(async (event) => {
  const form = new FormData(event.target);
  const [definition, version] = form.get("definition").split(":");
  const saga = await api("/v1/sagas", { method: "POST",
    headers: { "Idempotency-Key": crypto.randomUUID() },
    body: { definition, version: Number(version), payload: JSON.parse(form.get("payload") || "{}") } });
  state.saga = saga.id;
  await loaders.sagas();
});

$("#definition-form").onsubmit = safely(async (event) => {
  const body = JSON.parse(new FormData(event.target).get("spec"));
  await api("/v1/saga-definitions", { method: "POST", body });
  await loaders.definitions();
});

$("#webhook-form").onsubmit = safely(async (event) => {
  const body = Object.fromEntries(new FormData(event.target));
  const data = await api("/v1/webhook-endpoints", { method: "POST", body });
  showSecrets([`Webhook secret: ${data.secret}`]);
  event.target.reset();
  await loaders.webhooks();
});

$("#new-key").onclick = safely(async () => {
  const data = await api("/v1/api-keys", { method: "POST" });
  showSecrets([`API key: ${data.api_key}`]);
  await loaders.keys();
});

$("#retry").onclick = safely(async () => {
  await api(`/v1/sagas/${state.saga}/retry`, { method: "POST" });
  await loaders.sagas();
});
$("#more").onclick = safely(async () => { state.limit += 20; await loaders.sagas(); });
$("#logout").onclick = logout;
$("#secrets-close").onclick = () => { $("#secrets").hidden = true; $("#secrets-text").textContent = ""; };
document.querySelectorAll("[data-tab]").forEach(
  (b) => { b.onclick = safely(() => openTab(b.dataset.tab)); });
$("#definition-form textarea").value = JSON.stringify(EXAMPLE, null, 2);

// live view: refresh the saga screen while it is open
setInterval(() => {
  if (state.token && state.tab === "sagas" && !document.hidden) loaders.sagas().catch(showError);
}, 2000);

safely(render)();
