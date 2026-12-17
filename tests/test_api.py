import tempfile
import unittest
from pathlib import Path

from postwoman.api import handle
from postwoman.store import Store


class ApiTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.s = Store(Path(tmp.name) / "t.db")

    def test_collection_roundtrip(self):
        cid = handle(self.s, "create_collection", {"name": "A"})["data"]
        rid = handle(self.s, "save_request", {"collection_id": cid, "name": "one", "request": {}})["data"]
        self.assertEqual(handle(self.s, "list", {}), {"ok": True, "data": [
            {"id": cid, "name": "A", "requests": [{"id": rid, "name": "one", "request": {}}]}]})

    def test_curl_error_is_message(self):
        r = handle(self.s, "parse_curl", {"command": "curl -F f=@a http://x"})
        self.assertFalse(r["ok"])
        self.assertIn("-F", r["error"])

    def test_unexpected_exception_is_message(self):
        r = handle(self.s, "nonsense", {})
        self.assertFalse(r["ok"])
        self.assertTrue(r["error"])


if __name__ == "__main__":
    unittest.main()
