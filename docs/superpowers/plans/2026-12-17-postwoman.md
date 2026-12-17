# Postwoman Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A lightweight Postman-like Ubuntu desktop app with collections, saved API calls and curl paste.

**Architecture:** Three pure-Python modules with no GTK imports (storage, curl parser, HTTP sender), plus a GTK3 window hosting one WebKit view that renders a static HTML/CSS/JS UI. JS talks to Python over a WebKit script message handler; Python does all network and disk work, so CORS never applies.

**Tech Stack:** Python 3.14 stdlib (`sqlite3`, `shlex`, `urllib`, `unittest`), python3-gi, Gtk 3.0, WebKit2 4.1, vanilla JS. No pip or npm packages.

**Spec:** `docs/superpowers/specs/2026-12-17-postwoman-design.md`

## Global Constraints

- Ubuntu 26.04; no packages to install.
- Methods: GET, POST, PUT, PATCH, DELETE, HEAD, OPTIONS.
- Data: SQLite at `~/.local/share/postwoman/postwoman.db` (path injectable for tests).
- No login, no telemetry, no external assets (fonts, CDNs).
- curl text is parsed, never run in a shell; unsupported input is reported.
- Not in v1: environment variables, file uploads, Postman import, history.
- Folder is not a git repo: no commit steps.

## Shared request shape

Used by every task, JSON-serializable:

```python
{"method": "GET", "url": "",
 "params":  [{"key": "", "value": "", "enabled": True}],
 "headers": [{"key": "", "value": "", "enabled": True}],
 "auth": {"type": "none"},  # | {"type":"bearer","token":str} | {"type":"basic","username":str,"password":str}
 "body": {"type": "none"},  # | {"type":"json"|"text","text":str} | {"type":"form","fields":[rows like headers]}
 "follow_redirects": True, "verify_tls": True}
```

`url` may already contain a query string; enabled `params` are appended to it.

## Review Focus

1. URL typed without a scheme (`localhost:3000/users`): sent as `http://...`, not a crash. (Task 3)
2. 4xx/5xx responses: shown with status and body like any response, not as an app error. (Task 3)
3. Server down, DNS failure, or hang: readable error, window stays responsive; 30 s timeout, request runs off the GTK thread. (Tasks 3, 4)
4. Chrome curl with `$'...'` quoting and `\` line continuations: parsed correctly. (Task 2)
5. Response containing HTML/`<script>`: displayed as text, never executed in the app's webview, which holds the bridge. (Task 4)

---

### Task 1: Storage

**Files:** Create `postwoman/__init__.py`, `postwoman/store.py`; Test `tests/__init__.py`, `tests/test_store.py`

**Interfaces — Produces:** `Store(path: Path)` with
`list_collections() -> list[{"id": int, "name": str, "requests": [{"id": int, "name": str, "request": dict}]}]`,
`create_collection(name: str) -> int`, `rename_collection(id: int, name: str) -> None`, `delete_collection(id: int) -> None`,
`save_request(collection_id: int, name: str, request: dict, id: int | None = None) -> int`, `delete_request(id: int) -> None`.

- [ ] **Step 1: Write failing tests** against a temp dir:
  - `test_persists_across_instances`: create + save, new `Store` on same path lists identical data
  - `test_update_in_place`: `save_request(c, "B", r2, id=rid) == rid`, one request listed, name `"B"`
  - `test_delete_collection_cascades`: after delete, `requests` table row count is 0
  - `test_rename_and_delete_request`
  - `test_blank_name_rejected`: `create_collection("  ")` raises `ValueError`
- [ ] **Step 2:** Run `python3 -m unittest tests.test_store -v`; expect import failure.
- [ ] **Step 3:** Implement. Two tables, `PRAGMA foreign_keys=ON`, `ON DELETE CASCADE`, request stored as JSON text, parent dirs created.
- [ ] **Step 4:** Rerun; expect all PASS.

### Task 2: curl parser

**Files:** Create `postwoman/curl.py`; Test `tests/test_curl.py`

**Interfaces — Produces:** `parse_curl(command: str) -> dict` (shared request shape); raises `CurlError(ValueError)` with a user-facing message.

Rules: method defaults to GET, or POST when data is present; `-G` moves data into the URL query. `Authorization: Bearer x` header and `-u a:b` become `auth`. `-b` becomes a `Cookie` header. Body is `json` if it parses as a JSON object/array, `form` if urlencoded pairs with no JSON content type, else `text`. `-L` sets `follow_redirects` true (otherwise false, as in curl); `-k` sets `verify_tls` false. `-I` is HEAD. `--json` is data plus JSON headers. `--compressed`, `-s`, `-S`, `-v`, `-i` are ignored. `-F`, `-T`, `@file` data, cookie files, and any unknown flag raise `CurlError` naming the flag.

- [ ] **Step 1: Write failing tests:**
  - `test_spec_example`: POST, url `https://api.example.com/users`, auth `{"type":"bearer","token":"abc123"}`, body `{"type":"json","text":'{"name":"sahil"}'}`
  - `test_plain_get`, `test_basic_auth` (`-u a:b`), `test_cookie` (`-b 'sid=1'`), `test_G` (`-G -d q=hi` gives GET, url ends `?q=hi`)
  - `test_L_and_k`: flags map to the two booleans
  - `test_chrome_ansi_c`: `--data-raw $'{"a":"it\'s\\nok"}'` over `\`-continued lines gives the unescaped text
  - `test_raw_at_is_literal`: `--data-raw '@x'` is text `@x`
  - `test_rejects`: subTests for `-F f=@a`, `-d @file`, `-T a`, `--bogus`, `wget x`, unclosed quote, missing URL; each raises `CurlError`
  - `test_no_shell`: `$(touch <tmp>/pwn)` inside a header value leaves no file and is kept literal
- [ ] **Step 2:** Run `python3 -m unittest tests.test_curl -v`; expect import failure.
- [ ] **Step 3:** Implement with a small POSIX-style tokenizer that also understands `$'...'` (`shlex` alone does not), then a flag loop supporting `--flag=value` and combined short flags (`-sSL`).
- [ ] **Step 4:** Rerun; expect all PASS.

### Task 3: HTTP sender

**Files:** Create `postwoman/client.py`; Test `tests/test_client.py`

**Interfaces — Produces:** `send(request: dict, timeout: float = 30) -> {"status": int, "reason": str, "time_ms": int, "size": int, "headers": [[str, str]], "body": str}`; raises `RequestError(Exception)` with a readable message for anything that yields no HTTP response.

- [ ] **Step 1: Write failing tests** against a local `ThreadingHTTPServer` echo fixture:
  - `test_all_methods`: subTest per method, server saw that method
  - `test_params_headers` (disabled rows omitted), `test_bearer`, `test_basic`
  - `test_json_body` / `test_text_body` / `test_form_body`: bytes and default `Content-Type`; a user-set `Content-Type` wins
  - `test_error_status_is_response`: 404 and 500 return status + body
  - `test_no_scheme`: `127.0.0.1:<port>/x` reaches the server
  - `test_redirect_toggle`: 302 returned as-is when `follow_redirects` false, 200 when true
  - `test_refused`, `test_timeout` (`timeout=0.2`), `test_empty_url`: `RequestError`
  - `test_gzip`: gzipped response body is decoded
- [ ] **Step 2:** Run `python3 -m unittest tests.test_client -v`; expect import failure.
- [ ] **Step 3:** Implement on `urllib.request` with a custom opener (no-redirect handler when off, unverified `ssl` context when `verify_tls` false).
- [ ] **Step 4:** Rerun; expect all PASS.

### Task 4: Desktop window + UI

**Files:** Create `postwoman/app.py`, `postwoman/__main__.py`, `postwoman/ui/index.html`, `postwoman/ui/style.css`, `postwoman/ui/app.js`; Test `tests/test_api.py`

**Interfaces:**
- Consumes: `Store`, `parse_curl`, `send` as above.
- Produces: `postwoman/api.py` with `handle(store: Store, action: str, payload: dict) -> {"ok": True, "data": ...} | {"ok": False, "error": str}`; actions `list`, `create_collection`, `rename_collection`, `delete_collection`, `save_request`, `delete_request`, `parse_curl`, `send`. `python3 -m postwoman` opens the app.

- [ ] **Step 1: Write failing tests:** `test_collection_roundtrip`, `test_curl_error_is_message` (`ok` false, error names `-F`), `test_unexpected_exception_is_message` (unknown action gives `ok` false).
- [ ] **Step 2:** Run `python3 -m unittest tests.test_api -v`; expect import failure.
- [ ] **Step 3:** Implement `api.py`; rerun; expect PASS.
- [ ] **Step 4:** Implement window and UI per the spec's layout. `handle` runs in a worker thread with its own `Store`; replies return through `GLib.idle_add`. The webview refuses navigation away from the bundled UI and sets a CSP of `default-src 'self'`. All response and stored text enters the DOM via `textContent`/`value`, never `innerHTML`. In-page dialogs for naming and delete confirmation. Ctrl+Enter sends, Ctrl+S saves. Checkboxes for Follow redirects and Verify TLS. Pasting text starting with `curl ` into the URL bar calls `parse_curl`.
- [ ] **Step 5:** Run the real app against a local test server with a temporary data dir and click through: each method, create/rename/delete collection, save/edit/delete a call, paste curl, restart and confirm data is still there, send to a dead port, receive a body containing `<script>` and confirm it shows as text.

### Task 5: App-menu launcher

**Files:** Create `install.sh`, `uninstall.sh`, `postwoman/ui/icon.svg`, `README.md`

**Interfaces — Consumes:** `python3 -m postwoman`.

- [ ] **Step 1:** `install.sh` writes `~/.local/share/applications/postwoman.desktop` pointing at this folder, with the icon; `uninstall.sh` removes only that file and leaves the database. README: run, install, uninstall, where data lives, backup.
- [ ] **Step 2:** Run `./install.sh`, then `desktop-file-validate ~/.local/share/applications/postwoman.desktop`; expect no errors. Launch with `gtk-launch postwoman`; expect the window to open.
- [ ] **Step 3:** Run `python3 -m unittest discover -v`; expect all PASS.
