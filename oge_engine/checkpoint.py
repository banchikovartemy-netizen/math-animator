"""Remote ledger for small, authorized Actions runs on ephemeral machines."""

import os
import subprocess
import sqlite3
from contextlib import closing
from pathlib import Path
from .store import backup


def verify_history(previous, snapshot):
    """Reject lost or rewritten video identities and tasks returned to the queue."""
    with closing(sqlite3.connect(snapshot.as_uri() + "?mode=ro", uri=True)) as c:
        c.execute(
            "attach database ? as prior", (previous.as_uri() + "?mode=ro&immutable=1",)
        )
        if c.execute("pragma quick_check").fetchone()[0] != "ok":
            raise ValueError("Повреждён снимок истории")
        for query in (
            "select task,hash from prior.videos except select task,hash from main.videos",
            "select id from prior.tasks where status!='NEW' except select id from main.tasks where status!='NEW'",
            "select kind,hash,task from prior.task_fingerprints except select kind,hash,task from main.task_fingerprints",
            "select id from prior.production_batches except select id from main.production_batches",
        ):
            if c.execute(query).fetchone():
                raise ValueError("Снимок потерял ранее зарегистрированные задания")


def checkpoint(root):
    location = os.environ.get("OGE_STATE_CHECKOUT")
    if not location:
        return
    if root.resolve() != Path(os.environ["OGE_HOME"]).resolve():
        raise ValueError("Рабочая база не соответствует облачному хранилищу")
    state = Path(location).resolve()
    dbfile = state / "factory.sqlite"
    if not dbfile.is_file():
        raise RuntimeError("Отсутствует постоянный реестр")
    tmp = state / "snapshot.tmp"
    tmp.unlink(missing_ok=True)
    backup(root, tmp)
    verify_history(dbfile, tmp)
    tmp.replace(dbfile)

    def git(*args):
        return subprocess.run(
            ["git", "-C", str(state), *args], check=True, capture_output=True
        )

    git("add", "factory.sqlite")
    if git("diff", "--cached", "--numstat").stdout:
        git("commit", "-m", "Checkpoint OGE production ledger [skip ci]")
        git("push", "origin", "HEAD:refs/heads/factory-state")
