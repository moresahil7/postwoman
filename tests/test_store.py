import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from postwoman.store import Store


class StoreTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "nested" / "test.db"
        self.s = Store(self.path)

    def test_persists_across_instances(self):
        c = self.s.create_collection("Users")
        r = {"method": "GET", "url": "http://x"}
        rid = self.s.save_request(c, "List", r)
        self.assertEqual(
            Store(self.path).list_collections(),
            [{"id": c, "name": "Users", "requests": [{"id": rid, "name": "List", "request": r}]}],
        )

    def test_update_in_place(self):
        c = self.s.create_collection("Users")
        rid = self.s.save_request(c, "A", {"url": "1"})
        self.assertEqual(self.s.save_request(c, "B", {"url": "2"}, id=rid), rid)
        self.assertEqual(
            self.s.list_collections()[0]["requests"],
            [{"id": rid, "name": "B", "request": {"url": "2"}}],
        )

    def test_delete_collection_cascades(self):
        c = self.s.create_collection("Users")
        self.s.save_request(c, "A", {})
        self.s.delete_collection(c)
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("select count(*) from requests").fetchone()[0], 0)

    def test_rename_and_delete_request(self):
        c = self.s.create_collection("Users")
        rid = self.s.save_request(c, "A", {})
        self.s.rename_collection(c, "People")
        self.s.delete_request(rid)
        self.assertEqual(self.s.list_collections(), [{"id": c, "name": "People", "requests": []}])

    def test_blank_name_rejected(self):
        with self.assertRaises(ValueError):
            self.s.create_collection("  ")


if __name__ == "__main__":
    unittest.main()
