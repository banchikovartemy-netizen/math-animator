import argparse
import csv
import json
import os
import shutil
import sqlite3
import time
import tomllib
from pathlib import Path
from .catalog import TOPICS, task, solve
from .store import db, setup, backup, insert


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--root", type=Path, default=Path(os.getenv("OGE_HOME", ".factory"))
    )
    parser.add_argument(
        "--config", type=Path, default=Path(__file__).with_name("settings.toml")
    )
    sub = parser.add_subparsers(dest="cmd", required=True)
    for name in (
        "setup",
        "doctor",
        "status",
        "backup",
        "validate",
        "resume",
        "benchmark",
        "dashboard",
        "pause",
        "continue",
        "sync-spec",
    ):
        sub.add_parser(name)
    edition = sub.add_parser("reissue")
    edition.add_argument("edition")
    ad = sub.add_parser("ad-version")
    ad.add_argument("task")
    ad.add_argument("campaign", type=Path)
    imp = sub.add_parser("import")
    imp.add_argument("file", type=Path)
    p = sub.add_parser("generate")
    p.add_argument("--count", type=int)
    p.add_argument("--quality", choices=["standard", "high", "preview"])
    p.add_argument("--category", choices=["all", *TOPICS], default="all")
    p.add_argument("--workers", default="auto")
    p.add_argument("--max-attempts", type=int)
    p.add_argument("--max-runtime-minutes", type=int, default=120)
    p.add_argument("--source", default="author")
    p.add_argument("--difficulty", choices=["basic"], default="basic")
    args = parser.parse_args()
    root = args.root.resolve()
    cfg = tomllib.loads(args.config.read_text())
    if args.cmd == "reissue":
        from .reissue import reissue

        reissue(root, args.edition, cfg)
        return
    if args.cmd == "ad-version":
        from .ads import variant

        print(variant(root, args.task, json.loads(args.campaign.read_text())))
        return
    if args.cmd == "setup":
        setup(root)
        return
    if args.cmd == "sync-spec":
        from .source import refresh

        with db(root):
            print(refresh(root))
        return
    if args.cmd == "doctor":
        for name in ["ffmpeg", "ffprobe", "fc-match", "manim", "nvidia-smi"]:
            print(name, shutil.which(name))
        print("database", (root / "factory.sqlite").is_file())
        return
    if args.cmd in ("generate", "resume"):
        from .production import run

        opt = vars(args).copy()
        if args.cmd == "generate":
            opt.update(
                count=args.count if args.count is not None else cfg["count"],
                quality=args.quality or cfg["quality"],
            )
            opt["max_attempts"] = (
                args.max_attempts if args.max_attempts is not None else opt["count"] * 3
            )
            if min(
                opt["count"], opt["max_attempts"], opt["max_runtime_minutes"]
            ) < 1 or (args.workers != "auto" and int(args.workers) < 1):
                parser.error("Ожидается положительное число")
        for key in ("cmd", "root", "config"):
            opt.pop(key)
        raise SystemExit(0 if run(root, opt, cfg, args.cmd == "resume") else 2)
    if args.cmd == "backup":
        dst = root / f"backup-{time.time_ns()}.sqlite"
        backup(root, dst)
        print(dst)
        return
    if args.cmd in ("pause", "continue"):
        if args.cmd == "pause":
            (root / "pause").touch()
        else:
            (root / "pause").unlink(missing_ok=True)
        return
    if args.cmd == "dashboard":
        from .panel import serve

        serve(root)
        return
    with db(root) as c:
        if args.cmd == "benchmark":
            for r in c.execute(
                "select stage,count(*),round(avg(seconds),3),round(max(seconds),3) from production_logs group by stage"
            ):
                print(*r)
        elif args.cmd == "status":
            print(dict(c.execute("select status,count(*) from tasks group by status")))
        elif args.cmd == "validate":
            from .media import qc
            from .store import digest

            for r in c.execute(
                "select v.*,q.payload from videos v join quality_reports q on q.task=v.task"
            ):
                video = Path(r["path"]) / "video.mp4"
                if digest(video.read_bytes()) != r["hash"]:
                    raise ValueError(video)
                qc(video, json.loads(r["payload"])["profile"])
                print("OK", r["task"])
        elif args.cmd == "import":
            with args.file.open() as f:
                rows = (
                    list(csv.DictReader(f))
                    if args.file.suffix == ".csv"
                    else json.load(f)
                )
            import re

            for row in rows:
                try:
                    t = task(row["category"], int(row["index"]))
                    if (
                        row["statement"] != t["statement"]
                        or str(row["answer"]) != solve(t)["answer"]
                        or not row["permission"].strip()
                        or not re.fullmatch("[a-zA-Z0-9_-]{1,80}", row["id"])
                    ):
                        raise ValueError("Не подтверждены условие, права или ответ")
                    t.update(
                        {
                            k: row[k]
                            for k in ("id", "source", "source_url", "permission")
                        }
                    )
                    c.execute("savepoint item")
                    try:
                        insert(c, t)
                    except sqlite3.IntegrityError:
                        c.execute("rollback to item")
                        print("duplicate", t["id"])
                    c.execute("release item")
                except (ValueError, KeyError) as e:
                    print("skipped", e)


if __name__ == "__main__":
    main()
