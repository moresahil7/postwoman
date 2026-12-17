"use strict";
const $ = id => document.getElementById(id);
const METHODS = ["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"];

const pending = new Map();
let nextId = 1;
window.__reply = (id, result) => {
  const p = pending.get(id);
  pending.delete(id);
  if (result.ok) p.resolve(result.data); else p.reject(new Error(result.error));
};
function call(action, payload = {}) {
  return new Promise((resolve, reject) => {
    const id = nextId++;
    pending.set(id, { resolve, reject });
    webkit.messageHandlers.bridge.postMessage(JSON.stringify({ id, action, payload }));
  });
}

const blank = () => ({ method: "GET", url: "", params: [], headers: [], auth: { type: "none" },
  body: { type: "none" }, follow_redirects: true, verify_tls: true });

let collections = [];
let req = blank();
let saved = null;            // {id, collection_id, name} when editing a saved call
let clean = JSON.stringify(req);
let sendToken = 0;
const collapsed = new Set();

function el(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children);
  return node;
}

// ---- dialog ----
function dialog({ title, text = "", name = null, pickCollection = false, ok = "OK" }) {
  const d = $("dialog");
  $("dialog-title").textContent = title;
  $("dialog-text").textContent = text;
  $("dialog-text").hidden = !text;
  $("dialog-ok").textContent = ok;
  const nameBox = $("dialog-name"), select = $("dialog-collection"), newBox = $("dialog-new-collection");
  nameBox.hidden = nameBox.disabled = name === null;
  nameBox.required = name !== null;
  nameBox.value = name ?? "";
  nameBox.placeholder = "Name";
  select.hidden = !pickCollection;
  select.replaceChildren();
  if (pickCollection) {
    for (const c of collections) select.append(el("option", { value: c.id, textContent: c.name }));
    select.append(el("option", { value: "new", textContent: "+ New collection…" }));
    if (saved) select.value = saved.collection_id;
  }
  const sync = () => {
    const show = pickCollection && select.value === "new";
    newBox.hidden = newBox.disabled = !show;
    newBox.required = show;
  };
  newBox.value = "";
  select.onchange = sync;
  sync();
  d.returnValue = "cancel";
  d.showModal();
  if (name !== null) nameBox.select();
  return new Promise(resolve => {
    d.addEventListener("close", () => resolve(d.returnValue === "ok"
      ? { name: nameBox.value.trim(), collection: select.value, newCollection: newBox.value.trim() }
      : null), { once: true });
  });
}

function showError(message) {
  $("status").className = "status bad";
  $("status").textContent = message;
}

// ---- request editor ----
function kvEditor(box, rows) {
  box.replaceChildren();
  rows.forEach((row, i) => {
    const on = el("input", { type: "checkbox", checked: row.enabled, title: "Enabled" });
    const key = el("input", { type: "text", value: row.key, placeholder: "Key", spellcheck: false });
    const value = el("input", { type: "text", value: row.value, placeholder: "Value", spellcheck: false });
    const del = el("button", { textContent: "✕", title: "Remove" });
    on.onchange = () => { row.enabled = on.checked; changed(); };
    key.oninput = () => { row.key = key.value; changed(); };
    value.oninput = () => { row.value = value.value; changed(); };
    del.onclick = () => { rows.splice(i, 1); kvEditor(box, rows); changed(); };
    box.append(el("div", { className: "kv" }, on, key, value, del));
  });
  const add = el("button", { textContent: "+ Add" });
  add.onclick = () => { rows.push({ key: "", value: "", enabled: true }); kvEditor(box, rows); changed(); };
  box.append(add);
}

function changed() {
  $("dirty").hidden = JSON.stringify(req) === clean;
}

function render() {
  $("title").textContent = saved
    ? `${collections.find(c => c.id === saved.collection_id)?.name ?? ""} / ${saved.name}` : "New request";
  $("method").replaceChildren(...[...new Set([...METHODS, req.method])].map(m => el("option", { textContent: m })));
  $("method").value = req.method;
  $("url").value = req.url;
  kvEditor($("params"), req.params);
  kvEditor($("headers"), req.headers);
  $("auth-type").value = req.auth.type;
  $("token").value = req.auth.token ?? "";
  $("username").value = req.auth.username ?? "";
  $("password").value = req.auth.password ?? "";
  $("auth-bearer").hidden = req.auth.type !== "bearer";
  $("auth-basic").hidden = req.auth.type !== "basic";
  $("body-type").value = req.body.type;
  $("body-text").value = req.body.text ?? "";
  $("body-text").hidden = !["json", "text"].includes(req.body.type);
  $("form").hidden = req.body.type !== "form";
  if (req.body.type === "form") kvEditor($("form"), req.body.fields);
  $("follow").checked = req.follow_redirects;
  $("verify").checked = req.verify_tls;
  changed();
}

function clearResponse() {
  sendToken++;
  $("send").disabled = false;
  $("status").className = "status";
  $("status").textContent = "Press Send to see the response";
  $("res-body").textContent = $("res-headers").textContent = "";
}

async function mayDiscard() {
  if ($("dirty").hidden) return true;
  return !!await dialog({ title: "Discard unsaved changes?", ok: "Discard" });
}

function open_(request, meta) {
  req = structuredClone(request);
  saved = meta;
  clean = JSON.stringify(req);
  clearResponse();
  render();
  renderSidebar();
}

// ---- sidebar ----
function iconButton(text, title, action) {
  const b = el("button", { textContent: text, title });
  b.onclick = e => { e.stopPropagation(); action().catch(err => showError(err.message)); };
  return b;
}

function renderSidebar() {
  const box = $("collections");
  box.replaceChildren();
  if (!collections.length)
    box.append(el("div", { className: "empty", textContent: "No collections yet. Create one, or press Save on a request." }));
  for (const c of collections) {
    const head = el("div", { className: "row collection-row" },
      el("span", { textContent: collapsed.has(c.id) ? "▸" : "▾" }),
      el("span", { className: "name", textContent: c.name, title: c.name }),
      iconButton("✎", "Rename collection", async () => {
        const a = await dialog({ title: "Rename collection", name: c.name });
        if (!a) return;
        await call("rename_collection", { id: c.id, name: a.name });
        await refresh();
      }),
      iconButton("✕", "Delete collection", async () => {
        const n = c.requests.length;
        if (!await dialog({ title: `Delete "${c.name}"?`, ok: "Delete",
          text: `This also deletes its ${n} saved API call${n === 1 ? "" : "s"}. It can't be undone.` })) return;
        await call("delete_collection", { id: c.id });
        if (saved?.collection_id === c.id) detach();
        await refresh();
      }));
    head.onclick = () => { collapsed.has(c.id) ? collapsed.delete(c.id) : collapsed.add(c.id); renderSidebar(); };
    box.append(head);
    if (collapsed.has(c.id)) continue;
    for (const r of c.requests) {
      const row = el("div", { className: "row request-row" + (saved?.id === r.id ? " current" : "") },
        el("span", { className: "badge", textContent: r.request.method }),
        el("span", { className: "name", textContent: r.name, title: r.name }),
        iconButton("✕", "Delete API call", async () => {
          if (!await dialog({ title: `Delete "${r.name}"?`, text: "It can't be undone.", ok: "Delete" })) return;
          await call("delete_request", { id: r.id });
          if (saved?.id === r.id) detach();
          await refresh();
        }));
      row.onclick = async () => {
        if (!await mayDiscard()) return;
        open_(r.request, { id: r.id, collection_id: c.id, name: r.name });
      };
      box.append(row);
    }
  }
}

// The open call was deleted: keep what's on screen, as an unsaved request.
function detach() {
  saved = null;
  clean = JSON.stringify(blank());
  render();
}

async function refresh() {
  collections = await call("list");
  renderSidebar();
  if (saved) $("title").textContent = `${collections.find(c => c.id === saved.collection_id)?.name ?? ""} / ${saved.name}`;
}

async function save(asNew) {
  let target = saved;
  if (asNew || !saved) {
    const a = await dialog({ title: "Save API call", name: saved?.name ?? "", pickCollection: true, ok: "Save" });
    if (!a) return;
    if (!a.name) throw new Error("Name cannot be empty");
    let cid = Number(a.collection);
    if (a.collection === "new") cid = await call("create_collection", { name: a.newCollection });
    target = { id: null, collection_id: cid, name: a.name };
  }
  const snapshot = JSON.stringify(req);
  const id = await call("save_request", { ...target, request: JSON.parse(snapshot) });
  saved = { ...target, id };
  clean = snapshot;
  collapsed.delete(saved.collection_id);
  await refresh();
  changed();
}

// ---- response ----
// Re-indents JSON text without parsing values, so large numbers stay exact.
function prettyJson(text) {
  try { JSON.parse(text); } catch { return text; }
  let out = "", depth = 0;
  const nl = () => "\n" + "  ".repeat(depth);
  for (const [t] of text.matchAll(/"(?:[^"\\]|\\.)*"|\{\s*\}|\[\s*\]|[{}\[\],:]|[^\s{}\[\],:"]+/g)) {
    if (/^(\{\s*\}|\[\s*\])$/.test(t)) out += t[0] + t.at(-1);
    else if (t === "{" || t === "[") { depth++; out += t + nl(); }
    else if (t === "}" || t === "]") { depth--; out += nl() + t; }
    else if (t === ",") out += t + nl();
    else if (t === ":") out += ": ";
    else out += t;
  }
  return out;
}

function fmtSize(n) {
  return n < 1024 ? `${n} B` : n < 1048576 ? `${(n / 1024).toFixed(1)} KB` : `${(n / 1048576).toFixed(1)} MB`;
}

async function sendRequest() {
  if ($("send").disabled) return;
  clearResponse();
  const token = sendToken;
  $("send").disabled = true;
  $("status").textContent = "Sending…";
  try {
    const r = await call("send", { request: req });
    if (token !== sendToken) return;
    $("status").className = "status " + (r.status < 400 ? "ok" : "bad");
    $("status").textContent = `${r.status} ${r.reason} · ${r.time_ms} ms · ${fmtSize(r.size)}`;
    $("res-body").textContent = prettyJson(r.body);
    $("res-headers").textContent = r.headers.map(([k, v]) => `${k}: ${v}`).join("\n");
  } catch (e) {
    if (token === sendToken) showError(e.message);
  } finally {
    if (token === sendToken) $("send").disabled = false;
  }
}

async function importCurl(text) {
  try {
    const parsed = await call("parse_curl", { command: text });
    if (!await mayDiscard()) return;
    // A pasted curl is a new request: Save must never overwrite the call that was open.
    open_(parsed, null);
    clean = JSON.stringify(blank());
    changed();
  } catch (e) {
    showError("Couldn't import that curl: " + e.message);
  }
}

// ---- wiring ----
// Enter would otherwise press the dialog's first button, which is Cancel.
for (const id of ["dialog-name", "dialog-new-collection"])
  $(id).addEventListener("keydown", e => {
    if (e.key !== "Enter" || e.isComposing) return;
    e.preventDefault();
    $("dialog-ok").click();
  });
$("method").onchange = e => { req.method = e.target.value; changed(); };
$("url").oninput = e => { req.url = e.target.value; changed(); };
$("url").addEventListener("paste", e => {
  const text = e.clipboardData.getData("text/plain");
  if (!/^\s*curl\s/.test(text)) return;
  e.preventDefault();               // the input would strip the newlines
  importCurl(text);
});
$("auth-type").onchange = e => {
  req.auth = { none: { type: "none" }, bearer: { type: "bearer", token: "" },
               basic: { type: "basic", username: "", password: "" } }[e.target.value];
  render();
};
for (const k of ["token", "username", "password"])
  $(k).oninput = e => { req.auth[k] = e.target.value; changed(); };
$("body-type").onchange = e => {
  const t = e.target.value;
  req.body = t === "none" ? { type: t }
    : t === "form" ? { type: t, fields: req.body.fields ?? [] } : { type: t, text: req.body.text ?? "" };
  render();
};
$("body-text").oninput = e => { req.body.text = e.target.value; changed(); };
$("follow").onchange = e => { req.follow_redirects = e.target.checked; changed(); };
$("verify").onchange = e => { req.verify_tls = e.target.checked; changed(); };
$("send").onclick = sendRequest;
const report = p => p.catch(e => showError(e.message));
$("save").onclick = () => report(save(false));
$("save-as").onclick = () => report(save(true));
$("new-request").onclick = async () => { if (await mayDiscard()) open_(blank(), null); };
$("new-collection").onclick = () => report((async () => {
  const a = await dialog({ title: "New collection", name: "", ok: "Create" });
  if (!a) return;
  await call("create_collection", { name: a.name });
  await refresh();
})());
document.addEventListener("keydown", e => {
  if (!e.ctrlKey || $("dialog").open) return;
  if (e.key === "Enter") { e.preventDefault(); sendRequest(); }
  if (e.key.toLowerCase() === "s") { e.preventDefault(); report(save(false)); }
});
for (const nav of document.querySelectorAll(".tabs"))
  nav.onclick = e => {
    const tab = e.target.dataset.tab;
    if (!tab) return;
    for (const b of nav.children) {
      b.classList.toggle("active", b.dataset.tab === tab);
      document.querySelector(`[data-pane="${b.dataset.tab}"]`).hidden = b.dataset.tab !== tab;
    }
  };

render();
report(refresh());
