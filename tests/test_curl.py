import tempfile
import unittest
from pathlib import Path

from postwoman.curl import CurlError, parse_curl


class CurlTest(unittest.TestCase):
    def test_spec_example(self):
        r = parse_curl("""curl -X POST https://api.example.com/users \\
  -H 'Authorization: Bearer abc123' \\
  -d '{"name":"sahil"}'""")
        self.assertEqual(r["method"], "POST")
        self.assertEqual(r["url"], "https://api.example.com/users")
        self.assertEqual(r["auth"], {"type": "bearer", "token": "abc123"})
        self.assertEqual(r["body"], {"type": "json", "text": '{"name":"sahil"}'})
        self.assertEqual(r["headers"], [])

    def test_plain_get(self):
        r = parse_curl("curl http://x/y")
        self.assertEqual((r["method"], r["url"], r["body"]), ("GET", "http://x/y", {"type": "none"}))

    def test_basic_auth(self):
        r = parse_curl("curl -u a:b http://x")
        self.assertEqual(r["auth"], {"type": "basic", "username": "a", "password": "b"})

    def test_cookie(self):
        r = parse_curl("curl -b 'sid=1' http://x")
        self.assertEqual(r["headers"], [{"key": "Cookie", "value": "sid=1", "enabled": True}])

    def test_G(self):
        r = parse_curl("curl -G -d q=hi http://x/s")
        self.assertEqual((r["method"], r["url"], r["body"]), ("GET", "http://x/s?q=hi", {"type": "none"}))

    def test_form(self):
        r = parse_curl("curl -d a=1 -d b=two http://x")
        self.assertEqual(r["body"]["type"], "form")
        self.assertEqual([(f["key"], f["value"]) for f in r["body"]["fields"]], [("a", "1"), ("b", "two")])

    def test_L_and_k(self):
        r = parse_curl("curl http://x")
        self.assertEqual((r["follow_redirects"], r["verify_tls"]), (False, True))
        r = parse_curl("curl -sSLk http://x")
        self.assertEqual((r["follow_redirects"], r["verify_tls"]), (True, False))

    def test_head_json_and_equals(self):
        self.assertEqual(parse_curl("curl -I http://x")["method"], "HEAD")
        r = parse_curl("""curl --url=http://x --json '{"a":1}'""")
        self.assertEqual(r["body"]["type"], "json")
        self.assertIn({"key": "Content-Type", "value": "application/json", "enabled": True}, r["headers"])

    def test_chrome_ansi_c(self):
        r = parse_curl("curl 'http://x' \\\n  -H 'accept: */*' \\\n  --data-raw $'{\"a\":\"it\\'s\\\\nok\\u0021\"}' \\\n  --compressed")
        self.assertEqual(r["body"], {"type": "json", "text": '{"a":"it\'s\\nok!"}'})

    def test_raw_at_is_literal(self):
        r = parse_curl("curl --data-raw '@x' -H 'Content-Type: text/plain' http://x")
        self.assertEqual(r["body"], {"type": "text", "text": "@x"})

    def test_rejects(self):
        for cmd in ["curl -F f=@a http://x", "curl -d @file http://x", "curl -T a http://x",
                    "curl --bogus http://x", "wget x", "curl 'http://x", "curl -s",
                    "curl -b cookies.txt http://x", "curl http://x http://y", "curl http://x -H"]:
            with self.subTest(cmd=cmd), self.assertRaises(CurlError):
                parse_curl(cmd)

    def test_no_shell(self):
        with tempfile.TemporaryDirectory() as tmp:
            marker = Path(tmp) / "pwn"
            r = parse_curl(f'curl -H "X-A: $(touch {marker})" http://x')
            self.assertFalse(marker.exists())
            self.assertEqual(r["headers"][0]["value"], f"$(touch {marker})")


if __name__ == "__main__":
    unittest.main()
