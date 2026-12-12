"""Rebuild already registered lessons as an independent, resumable edition."""

import json
from pathlib import Path
import re
from .store import db, setup
from .production import worker, FILES
import zipfile
import os
import fcntl
import shutil
import hashlib


def reissue(root, edition, cfg):
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,40}", edition):
        raise ValueError("Недопустимое имя версии")
    with db(root) as c:
        tasks = [
            json.loads(r[0])
            for r in c.execute(
                "select payload from tasks where status='READY' order by id"
            )
        ]
    if not tasks:
        raise ValueError("Нет готовых заданий")
    dest = root / "editions" / edition
    setup(dest)
    with (dest / "producer.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        for t in tasks:
            tid = t["id"]
            with db(dest) as c:
                stored = c.execute(
                    "select hash from videos where task=?", (tid,)
                ).fetchone()
                if stored:
                    movie = dest / "videos" / tid / "video.mp4"
                    if hashlib.sha256(movie.read_bytes()).hexdigest() != stored[0]:
                        raise ValueError("Повреждён мастер " + tid)
                    continue
                c.execute(
                    "insert into tasks values(?,?,?,'RESERVED',NULL) on conflict(id) do update set payload=excluded.payload,status='RESERVED'",
                    (tid, t["category"], json.dumps(t, ensure_ascii=False)),
                )
            if shutil.disk_usage(dest).free < cfg["min_disk_mb"] * 1048576:
                raise OSError("Недостаточно места")
            worker(dest, t, dict(quality=cfg["quality"]), cfg)
            print("READY", tid, flush=True)
        with zipfile.ZipFile(dest / "edition.tmp", "w") as archive:
            for t in tasks:
                for name in FILES:
                    archive.write(
                        dest / "videos" / t["id"] / name, t["id"] + "/" + name
                    )
        os.replace(dest / "edition.tmp", dest / "edition.zip")
        print(dest / "edition.zip")
