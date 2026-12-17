"""Send one HTTP request described by a request dict."""
import base64
import gzip
import http.client
import re
import ssl
import time
import urllib.error
import urllib.request
import zlib
from urllib.parse import urlencode, urlsplit, urlunsplit


class RequestError(Exception):
    pass


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class _SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new is not None and urlsplit(newurl).netloc.split(":")[0] != urlsplit(req.full_url).netloc.split(":")[0]:
            for name in ("Authorization", "Cookie"):
                new.remove_header(name)
        return new


def _enabled(rows):
    return [(r["key"], r["value"]) for r in rows if r.get("enabled", True) and r["key"].strip()]


def _url(request):
    url = request["url"].strip()
    if not url:
        raise RequestError("Enter a URL first")
    if not re.match(r"[a-zA-Z][a-zA-Z0-9+.-]*://", url):
        url = "http://" + url
    parts = urlsplit(url)
    if parts.scheme.lower() not in ("http", "https"):
        raise RequestError(f"Only http and https URLs can be sent, not {parts.scheme}://")
    query = "&".join(q for q in (parts.query, urlencode(_enabled(request.get("params", [])))) if q)
    return urlunsplit((parts.scheme, parts.netloc, parts.path, query, ""))


def _body(body):
    kind = body.get("type", "none")
    if kind == "json":
        return body["text"].encode(), "application/json"
    if kind == "text":
        return body["text"].encode(), "text/plain; charset=utf-8"
    if kind == "form":
        return urlencode(_enabled(body["fields"])).encode(), "application/x-www-form-urlencoded"
    return None, None


def _decode(raw, headers):
    encoding = (headers.get("Content-Encoding") or "").lower()
    try:
        if raw and encoding == "gzip":
            raw = gzip.decompress(raw)
        elif raw and encoding == "deflate":
            raw = zlib.decompress(raw)
    except (OSError, EOFError, zlib.error):
        pass
    try:
        return raw.decode(headers.get_content_charset() or "utf-8", "replace")
    except LookupError:
        return raw.decode("utf-8", "replace")


def send(request: dict, timeout: float = 30) -> dict:
    try:
        data, content_type = _body(request.get("body", {}))
        headers = {}
        for key, value in _enabled(request.get("headers", [])):
            if not key.startswith(":"):  # HTTP/2 pseudo-headers from browser copies
                headers[key.strip().capitalize()] = value
        if "Accept-encoding" in headers:
            headers["Accept-encoding"] = "gzip, deflate"
        headers.pop("Content-length", None)
        headers.setdefault("User-agent", "Postwoman/1.0")
        if content_type:
            headers.setdefault("Content-type", content_type)
        auth = request.get("auth", {})
        if auth.get("type") == "bearer":
            headers["Authorization"] = "Bearer " + auth["token"]
        elif auth.get("type") == "basic":
            pair = f"{auth['username']}:{auth['password']}".encode()
            headers["Authorization"] = "Basic " + base64.b64encode(pair).decode()

        req = urllib.request.Request(_url(request), data=data, headers=headers, method=request["method"])
        context = ssl.create_default_context()
        if not request.get("verify_tls", True):
            context.check_hostname = False
            context.verify_mode = ssl.CERT_NONE
        opener = urllib.request.build_opener(
            urllib.request.HTTPSHandler(context=context),
            _SafeRedirect if request.get("follow_redirects", True) else _NoRedirect,
        )

        start = time.perf_counter()
        try:
            resp = opener.open(req, timeout=timeout)
        except urllib.error.HTTPError as e:
            resp = e
        with resp:
            raw = resp.read()
            elapsed = time.perf_counter() - start
            return {"status": resp.status, "reason": resp.reason or "",
                    "time_ms": round(elapsed * 1000), "size": len(raw),
                    "headers": [[k, v] for k, v in resp.headers.items()],
                    "body": _decode(raw, resp.headers)}
    except TimeoutError:
        raise RequestError(f"Request timed out after {timeout:g} s") from None
    except urllib.error.URLError as e:
        if isinstance(e.reason, TimeoutError):
            raise RequestError(f"Request timed out after {timeout:g} s") from None
        if isinstance(e.reason, ssl.SSLCertVerificationError):
            raise RequestError(f"TLS certificate problem: {e.reason.verify_message}. "
                               "Untick 'Verify TLS' if you trust this server.") from None
        reason = getattr(e.reason, "strerror", None) or e.reason
        raise RequestError(f"Could not connect: {reason}") from None
    except (http.client.HTTPException, OSError, ValueError) as e:
        raise RequestError(f"Request failed: {e or type(e).__name__}") from None
