# Postwoman: design (approved 2026-12-17)

**Intent.** A lightweight Postman as an Ubuntu desktop app. All data on this machine's SSD, no login.

**Goals**
- Send GET, POST, PUT, PATCH, DELETE, HEAD, OPTIONS with query params, headers, Bearer/Basic auth, and a JSON, text or form body.
- Show response status, time, size, headers, body (JSON formatted).
- Collections: create, rename, delete. API calls inside them: save, edit, delete.
- Paste a curl command into the URL bar and it fills in the request. Support `-X`, `-H`, `-d`/`--data-raw`, `-u`, `-b`, `-G`, `-L`, `-k`, and Chrome's "Copy as cURL" output. Unsupported input (e.g. file uploads) is reported, never silently dropped. curl text is parsed, never run in a shell.
- Opens from the Ubuntu app menu.

**Non-goals (v1).** Environment variables, file uploads, Postman import, history.

**Anti-goals.** Heavy runtime, accounts, anything leaving the machine other than the requests the user sends.

**Constraints.** Ubuntu 26.04, Python 3.14, python3-gi and WebKit2GTK 4.1 already present. Data in SQLite under `~/.local/share/postwoman/`.

**Approaches**
- Python + GTK + WebKit with an HTML/CSS UI: tiny, uses what is installed. **Picked.**
- Electron: familiar, but ~200 MB for the same result.
- Tauri: small binary, but needs a Rust compile toolchain for little gain at this size.

**Layout.** Left sidebar: collections with their calls. Right: method + URL + Send; tabs Params / Headers / Auth / Body with Save; response below with Body / Headers.

**Left to the builder.** Module layout, schema, styling, launcher and icon details.
