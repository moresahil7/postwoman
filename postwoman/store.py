"""Collections and saved API calls, kept in one SQLite file."""
import json
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

SCHEMA = """
create table if not exists collections (
    id integer primary key autoincrement,
    name text not null
);
create table if not exists requests (
    id integer primary key autoincrement,
    collection_id integer not null references collections(id) on delete cascade,
    name text not null,
    request text not null
);
"""


def _name(name):
    name = name.strip()
    if not name:
        raise ValueError("Name cannot be empty")
    return name


class Store:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # Saved calls can hold tokens and passwords: owner-only from the start.
        os.close(os.open(self.path, os.O_CREAT | os.O_RDWR, 0o600))
        with self._db() as db:
            db.executescript(SCHEMA)

    @contextmanager
    def _db(self):
        db = sqlite3.connect(self.path)
        db.execute("pragma foreign_keys=on")
        try:
            with db:
                yield db
        finally:
            db.close()

    def list_collections(self):
        with self._db() as db:
            out = {
                id_: {"id": id_, "name": name, "requests": []}
                for id_, name in db.execute("select id, name from collections order by id")
            }
            rows = db.execute("select id, collection_id, name, request from requests order by id")
            for id_, cid, name, request in rows:
                out[cid]["requests"].append({"id": id_, "name": name, "request": json.loads(request)})
        return list(out.values())

    def create_collection(self, name: str) -> int:
        with self._db() as db:
            return db.execute("insert into collections(name) values (?)", (_name(name),)).lastrowid

    def rename_collection(self, id: int, name: str) -> None:
        with self._db() as db:
            db.execute("update collections set name=? where id=?", (_name(name), id))

    def delete_collection(self, id: int) -> None:
        with self._db() as db:
            db.execute("delete from collections where id=?", (id,))

    def save_request(self, collection_id: int, name: str, request: dict, id: int | None = None) -> int:
        values = (collection_id, _name(name), json.dumps(request))
        with self._db() as db:
            if id is None:
                return db.execute(
                    "insert into requests(collection_id, name, request) values (?,?,?)", values
                ).lastrowid
            cur = db.execute("update requests set collection_id=?, name=?, request=? where id=?", (*values, id))
            if cur.rowcount == 0:
                raise ValueError("That saved call no longer exists")
            return id

    def delete_request(self, id: int) -> None:
        with self._db() as db:
            db.execute("delete from requests where id=?", (id,))
