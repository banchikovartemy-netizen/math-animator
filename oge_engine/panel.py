"""Loopback-only production monitor. All mutations require a per-session token."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import html
import json
import secrets
import subprocess
import sys
import shutil
from urllib.parse import urlparse
from .store import db


def serve(root):
    token = secrets.token_urlsafe(32)

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            path = urlparse(self.path).path
            with db(root) as c:
                if path.startswith("/video/"):
                    tid = path.split("/")[-1]
                    row = c.execute(
                        "select path from videos where task=?", (tid,)
                    ).fetchone()
                    if not row:
                        return self.send_error(404)
                    from pathlib import Path

                    file = Path(row[0]) / "video.mp4"
                    self.send_response(200)
                    self.send_header("Content-Type", "video/mp4")
                    self.send_header("Content-Length", str(file.stat().st_size))
                    self.end_headers()
                    with file.open("rb") as f:
                        shutil.copyfileobj(f, self.wfile)
                    return
                if path != "/":
                    return self.send_error(404)
                data = dict(
                    status=dict(
                        c.execute("select status,count(*) from tasks group by status")
                    ),
                    batches=[
                        dict(r)
                        for r in c.execute(
                            "select * from production_batches order by created desc limit 15"
                        )
                    ],
                    seconds=dict(
                        c.execute(
                            "select stage,round(avg(seconds),2) from production_logs group by stage"
                        )
                    ),
                    errors=[
                        r[0]
                        for r in c.execute(
                            "select detail from production_logs where stage='FAILED' order by at desc limit 15"
                        )
                    ],
                    free_mb=shutil.disk_usage(root).free // 1048576,
                )
                videos = [
                    r[0]
                    for r in c.execute(
                        "select task from videos order by rowid desc limit 100"
                    )
                ]
            body = (
                "<meta charset=utf-8><title>Фабрика ОГЭ</title><h1>Фабрика ОГЭ</h1><pre>"
                + html.escape(json.dumps(data, ensure_ascii=False, indent=2))
                + "</pre>"
            )
            for action, label in [
                ("generate", "Создать один ролик"),
                ("pause", "Приостановить после текущих роликов"),
                ("resume", "Продолжить партию"),
            ]:
                body += f'<form method=post action="/{action}"><input type=hidden name=token value="{token}"><button>{label}</button></form>'
            for tid in videos:
                body += (
                    f'<p><a href="/video/{html.escape(tid)}">{html.escape(tid)}</a></p>'
                )
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("X-Frame-Options", "DENY")
            self.end_headers()
            self.wfile.write(body.encode())

        def do_POST(self):
            if (
                self.headers.get("Host") not in ("127.0.0.1:8765", "localhost:8765")
                or self.rfile.read(min(int(self.headers.get("Content-Length", 0)), 512))
                != ("token=" + token).encode()
            ):
                return self.send_error(403)
            action = self.path.strip("/")
            if action == "pause":
                (root / "pause").touch()
            elif action in ("resume", "generate"):
                (root / "pause").unlink(missing_ok=True)
                subprocess.Popen(
                    [sys.executable, "-m", "oge_engine", "--root", str(root), action],
                    start_new_session=True,
                )
            else:
                return self.send_error(404)
            self.send_response(303)
            self.send_header("Location", "/")
            self.end_headers()

    ThreadingHTTPServer(("127.0.0.1", 8765), Handler).serve_forever()
