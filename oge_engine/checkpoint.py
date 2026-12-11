"""Remote ledger for small, authorized Actions runs on ephemeral machines."""

import os
import subprocess
from pathlib import Path
from .store import backup


def checkpoint(root):
    location = os.environ.get("OGE_STATE_CHECKOUT")
    if not location:
        return
    state = Path(location).resolve()
    dbfile = state / "factory.sqlite"
    if not dbfile.is_file():
        raise RuntimeError("Отсутствует постоянный реестр")
    tmp = state / "snapshot.tmp"
    tmp.unlink(missing_ok=True)
    backup(root, tmp)
    tmp.replace(dbfile)

    def git(*args):
        return subprocess.run(
            ["git", "-C", str(state), *args], check=True, capture_output=True
        )

    git("add", "factory.sqlite")
    if git("diff", "--cached", "--numstat").stdout:
        git("commit", "-m", "Checkpoint OGE production ledger [skip ci]")
        git("push", "origin", "HEAD:refs/heads/factory-state")
