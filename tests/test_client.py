import base64
import gzip
import json
import socket
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from postwoman.client import RequestError, send


class Echo(BaseHTTPRequestHandler):
    seen = None

    def log_message(self, *args):
        pass

    def handle_one(self):
        n = int(self.headers.get("Content-Length") or 0)
        Echo.seen = {"method": self.command, "path": self.path,
                     "headers": {k.lower(): v for k, v in self.headers.items()},
                     "body": self.rfile.read(n)}
        status, body, extra = 200, b"ok", []
        if self.path in ("/404", "/500"):
            status, body = int(self.path[1:]), b"nope"
        elif self.path == "/redirect":
            status, extra = 302, [("Location", "/landed")]
        elif self.path == "/elsewhere":
            status, extra = 302, [("Location", f"http://localhost:{self.server.server_address[1]}/landed")]
        elif self.path == "/gzip":
            body, extra = gzip.compress(b"squeezed"), [("Content-Encoding", "gzip")]
        elif self.path == "/slow":
            time.sleep(1)
        self.send_response(status)
        for k, v in extra:
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            try:
                self.wfile.write(body)
            except BrokenPipeError:
                pass

    do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = do_HEAD = do_OPTIONS = handle_one


def row(k, v, enabled=True):
    return {"key": k, "value": v, "enabled": enabled}


class ClientTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Echo)
        cls.server.handle_error = lambda *a: None
        cls.port = cls.server.server_address[1]
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def go(self, path="/", timeout=5, **kw):
        req = {"method": "GET", "url": f"http://127.0.0.1:{self.port}{path}", "params": [], "headers": [],
               "auth": {"type": "none"}, "body": {"type": "none"},
               "follow_redirects": True, "verify_tls": True}
        req.update(kw)
        return send(req, timeout=timeout)

    def test_all_methods(self):
        for m in ["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"]:
            with self.subTest(m):
                self.assertEqual(self.go(method=m)["status"], 200)
                self.assertEqual(Echo.seen["method"], m)

    def test_params_headers(self):
        self.go("/s?a=1", params=[row("q", "hi there"), row("off", "x", False)],
                headers=[row("X-Yes", "1"), row("X-No", "1", False)])
        self.assertEqual(Echo.seen["path"], "/s?a=1&q=hi+there")
        self.assertEqual(Echo.seen["headers"]["x-yes"], "1")
        self.assertNotIn("x-no", Echo.seen["headers"])

    def test_bearer(self):
        self.go(auth={"type": "bearer", "token": "abc"})
        self.assertEqual(Echo.seen["headers"]["authorization"], "Bearer abc")

    def test_basic(self):
        self.go(auth={"type": "basic", "username": "a", "password": "b"})
        self.assertEqual(Echo.seen["headers"]["authorization"], "Basic " + base64.b64encode(b"a:b").decode())

    def test_json_body(self):
        self.go(method="POST", body={"type": "json", "text": '{"a":1}'})
        self.assertEqual(Echo.seen["body"], b'{"a":1}')
        self.assertEqual(Echo.seen["headers"]["content-type"], "application/json")

    def test_text_body(self):
        self.go(method="PUT", body={"type": "text", "text": "héllo"})
        self.assertEqual(Echo.seen["body"], "héllo".encode())
        self.assertEqual(Echo.seen["headers"]["content-type"], "text/plain; charset=utf-8")

    def test_form_body(self):
        self.go(method="PATCH", body={"type": "form", "fields": [row("a", "1 2"), row("b", "x", False)]})
        self.assertEqual(Echo.seen["body"], b"a=1+2")
        self.assertEqual(Echo.seen["headers"]["content-type"], "application/x-www-form-urlencoded")

    def test_user_content_type_wins(self):
        self.go(method="POST", headers=[row("content-type", "application/x-custom")],
                body={"type": "json", "text": "{}"})
        self.assertEqual(Echo.seen["headers"]["content-type"], "application/x-custom")

    def test_error_status_is_response(self):
        for code in (404, 500):
            with self.subTest(code):
                r = self.go(f"/{code}")
                self.assertEqual((r["status"], r["body"]), (code, "nope"))

    def test_no_scheme(self):
        r = self.go(url=f"127.0.0.1:{self.port}/x")
        self.assertEqual((r["status"], Echo.seen["path"]), (200, "/x"))

    def test_redirect_toggle(self):
        self.assertEqual(self.go("/redirect", follow_redirects=False)["status"], 302)
        self.assertEqual(self.go("/redirect", follow_redirects=True)["status"], 200)
        self.assertEqual(Echo.seen["path"], "/landed")

    def test_gzip(self):
        self.assertEqual(self.go("/gzip")["body"], "squeezed")

    def test_credentials_not_forwarded_to_another_host(self):
        self.go("/elsewhere", auth={"type": "bearer", "token": "abc"}, headers=[row("Cookie", "sid=1")])
        self.assertEqual(Echo.seen["path"], "/landed")
        self.assertNotIn("authorization", Echo.seen["headers"])
        self.assertNotIn("cookie", Echo.seen["headers"])

    def test_only_decodable_encodings_are_requested(self):
        self.go(headers=[row("accept-encoding", "gzip, deflate, br, zstd")])
        self.assertEqual(Echo.seen["headers"]["accept-encoding"], "gzip, deflate")

    def test_refused(self):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            with self.assertRaisesRegex(RequestError, "refused"):
                self.go(url=f"http://127.0.0.1:{s.getsockname()[1]}")

    def test_timeout(self):
        with self.assertRaisesRegex(RequestError, "(?i)timed out"):
            self.go("/slow", timeout=0.2)

    def test_empty_url(self):
        with self.assertRaises(RequestError):
            self.go(url="  ")

    def test_non_http_scheme(self):
        with self.assertRaises(RequestError):
            self.go(url="file:///etc/hostname")


if __name__ == "__main__":
    unittest.main()
