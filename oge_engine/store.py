import hashlib
import json
import sqlite3
from contextlib import closing, contextmanager
from .catalog import TOPICS, task


def digest(data):
    return hashlib.sha256(data).hexdigest()


def dump(data):
    return json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2)


@contextmanager
def db(root):
    with closing(
        sqlite3.connect(
            (root / "factory.sqlite").as_uri() + "?mode=rw", uri=True, timeout=30
        )
    ) as con:
        con.row_factory = sqlite3.Row
        with con:
            yield con


def setup(root):
    root.mkdir(exist_ok=True, parents=True)
    file = root / "factory.sqlite"
    if not file.exists() and any(root.iterdir()):
        raise ValueError("История отсутствует в непустом хранилище")
    with closing(sqlite3.connect(file)) as c:
        c.executescript("""
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS tasks(id TEXT PRIMARY KEY, category TEXT, payload TEXT, status TEXT, batch TEXT);
        CREATE INDEX IF NOT EXISTS queue ON tasks(status,category);
        CREATE TABLE IF NOT EXISTS task_sources(id TEXT PRIMARY KEY,url TEXT);
        CREATE TABLE IF NOT EXISTS task_fingerprints(kind TEXT,hash TEXT,task TEXT,PRIMARY KEY(kind,hash));
        CREATE TABLE IF NOT EXISTS solutions(task TEXT PRIMARY KEY,payload TEXT);
        CREATE TABLE IF NOT EXISTS scripts(task TEXT PRIMARY KEY,hash TEXT UNIQUE,payload TEXT);
        CREATE TABLE IF NOT EXISTS audio_cache(hash TEXT PRIMARY KEY,uses INTEGER);
        CREATE TABLE IF NOT EXISTS render_cache(task TEXT PRIMARY KEY,hash TEXT);
        CREATE TABLE IF NOT EXISTS videos(task TEXT PRIMARY KEY,hash TEXT UNIQUE,path TEXT);
        CREATE TABLE IF NOT EXISTS production_batches(id TEXT PRIMARY KEY,options TEXT,created REAL);
        CREATE TABLE IF NOT EXISTS quality_reports(task TEXT PRIMARY KEY,payload TEXT);
        CREATE TABLE IF NOT EXISTS advertising_campaigns(id TEXT PRIMARY KEY,config TEXT);
        CREATE TABLE IF NOT EXISTS production_logs(task TEXT,stage TEXT,seconds REAL,detail TEXT,at REAL);
        """)
        existing = {row[0] for row in c.execute("select id from tasks")}
        for n in range(1, 201):
            for k in TOPICS:
                if f"{k}-{n}" not in existing:
                    insert(c, task(k, n))
        c.commit()


def insert(c, t):
    norm = " ".join(t["statement"].casefold().split())
    c.execute(
        "insert into tasks values(?,?,?,'NEW',NULL)", (t["id"], t["category"], dump(t))
    )
    c.execute(
        "insert or ignore into task_sources values(?,?)", (t["source"], t["source_url"])
    )
    for kind, key in [
        ("text", norm),
        ("parameters", dump([t["category"], t["index"]])),
    ]:
        c.execute(
            "insert into task_fingerprints values(?,?,?)",
            (kind, digest(key.encode()), t["id"]),
        )


def reserve(root, batch, category, source):
    with db(root) as c:
        c.execute("begin immediate")
        row = c.execute(
            """with counts as materialized (select category,count(*) used from tasks where status!='NEW' group by category)
        select t.* from tasks t left join counts using(category) where status='NEW' and (?='all' or category=?)
        and json_extract(payload,'$.source')=?
        order by coalesce(counts.used,0), t.rowid limit 1""",
            (category, category, source),
        ).fetchone()
        if row:
            c.execute(
                "update tasks set status='RESERVED',batch=? where id=?",
                (batch, row["id"]),
            )
            return json.loads(row["payload"])


def backup(root, dest):
    if dest.exists():
        raise FileExistsError(dest)
    with db(root) as c, closing(sqlite3.connect(dest)) as out:
        c.backup(out)
        # A git snapshot must open correctly without SQLite WAL sidecars.
        if out.execute("PRAGMA journal_mode=DELETE").fetchone()[0] != "delete":
            raise RuntimeError("Не удалось зафиксировать автономный снимок SQLite")
