import concurrent.futures
import fcntl
import json
import os
import shutil
import statistics
import tempfile
import time
import uuid
import zipfile
from contextlib import contextmanager
from pathlib import Path
from .resources import worker_limit
from .checkpoint import checkpoint
from .catalog import solve
from .media import PROFILES, script, timeline, render, qc
from .store import db, digest, dump, reserve
from .voice import GoogleRussian, clip

FILES = "video.mp4 cover.png description.txt hashtags.txt subtitles.srt task.json solution.json metadata.json quality_report.json".split()


def save(path, data):
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(dump(data))
    temp.replace(path)


@contextmanager
def stage(root, task, name):
    start = time.monotonic()
    with db(root) as c:
        c.execute("update tasks set status=? where id=?", (name, task))
    try:
        yield
    finally:
        with db(root) as c:
            c.execute(
                "insert into production_logs values(?,?,?,?,?)",
                (task, name, time.monotonic() - start, "", time.time()),
            )


def worker(root, t, opt, cfg):
    tid = t["id"]
    start = time.monotonic()
    export = root / "videos" / tid
    tmp = root / "work" / tid
    tmp.mkdir(parents=True, exist_ok=True)
    (root / "audio").mkdir(exist_ok=True)
    if cfg["voice"] == "recordings":
        from .recordings import RecordedVoice

        provider = RecordedVoice(cfg["recordings_manifest"])
    elif cfg["voice"] == "silero-v5-ru-eugene":
        from .neural import Silero

        provider = Silero()
    else:
        provider = GoogleRussian()
    if (
        cfg["voice"] not in ("recordings", "silero-v5-ru-eugene")
        and cfg["voice"] != provider.name
    ):
        raise ValueError("Неизвестный голос")

    def record(table, payload):
        with db(root) as c:
            c.execute(
                f"insert or replace into {table} values(?,?)", (tid, dump(payload))
            )

    with stage(root, tid, "SOLVING"):
        with db(root) as c:
            cached = c.execute(
                "select payload from solutions where task=?", (tid,)
            ).fetchone()
        s = json.loads(cached[0]) if cached else solve(t)
    with stage(root, tid, "VALIDATING"):
        verified = solve(t)
        if cached and s != verified:
            s = verified  # Supersede an obsolete derived cache after a schema upgrade.
        if s != verified:
            raise ValueError("Изменилось решение")
        record("solutions", s)
    quality = opt["quality"]
    fps = PROFILES[quality][-1]
    for short in (False, True):
        with stage(root, tid, "SCRIPTING"):
            rows = script(t, s, short)
            from jsonschema import validate

            validate(
                rows,
                json.loads(
                    Path(__file__).with_name("storyboard.schema.json").read_text()
                ),
            )
            with db(root) as c:
                c.execute(
                    "insert into scripts values(?,?,?) on conflict(task) do update set hash=excluded.hash,payload=excluded.payload",
                    (tid, digest(dump(rows).encode()), dump(rows)),
                )
        with stage(root, tid, "SYNTHESIZING"):
            clips = []
            for row in rows:
                p, hit = clip(
                    root / "audio", row["speech"], provider, cfg["tts_spacing"]
                )
                clips.append(p)
                with db(root) as c:
                    c.execute(
                        "insert into audio_cache values(?,1) on conflict(hash) do update set uses=uses+1",
                        (p.stem,),
                    )
        with stage(root, tid, "PREPARING_SCENES"):
            frames, lengths = timeline(clips, fps)
        if sum(frames) / fps <= 60:
            break
    else:
        raise ValueError("Объяснение длиннее минуты")
    versions = [
        digest(Path(__file__).with_name(f).read_bytes())
        for f in (
            "media.py",
            "voice.py",
            "scene.py",
            "motion.py",
            "lesson.py",
            "neural.py",
        )
    ]
    key = digest(
        dump(
            [
                rows,
                cfg,
                quality,
                frames,
                versions,
                [digest(p.read_bytes()) for p in clips],
            ]
        ).encode()
    )
    with stage(root, tid, "RENDERING"):
        meta = tmp / "render.json"
        if not (
            meta.exists()
            and all(
                (tmp / f).exists() for f in ["video.mp4", "cover.png", "subtitles.srt"]
            )
            and json.loads(meta.read_text())
            == [key, digest((tmp / "video.mp4").read_bytes())]
        ):
            render(t, rows, clips, frames, lengths, quality, cfg, tmp)
            save(meta, [key, digest((tmp / "video.mp4").read_bytes())])
        record("render_cache", key)
    with stage(root, tid, "QUALITY_CHECK"):
        report = qc(tmp / "video.mp4", quality)
        report.update(math_checks=s["checks"], wall_seconds=time.monotonic() - start)
    with stage(root, tid, "EXPORTING"):
        title = f"ОГЭ № {t['number']} · {t['topic']} · {tid}"
        tags = f"#ОГЭ{t['exam_year']} #математика #ОГЭ #решение #школа"
        desc = (
            f"{t['statement']} Разбираем решение по действиям. {t['topic']}. Авторский аналог."
            if t["source"] == "author"
            else t["statement"]
        )
        for name, obj in [
            ("task", t),
            ("solution", s),
            ("quality_report", report),
            (
                "metadata",
                dict(
                    title=title,
                    description=desc,
                    hashtags=tags.split(),
                    hook=t["statement"],
                    answer=s["answer"],
                    id=tid,
                    number=t["number"],
                    topic=t["topic"],
                    source=t["source_url"],
                    voice=provider.name,
                ),
            ),
        ]:
            save(tmp / (name + ".json"), obj)
        (tmp / "description.txt").write_text(desc)
        (tmp / "hashtags.txt").write_text(tags)
        h = digest((tmp / "video.mp4").read_bytes())
        export.parent.mkdir(exist_ok=True)
        if not export.exists():
            with tempfile.TemporaryDirectory(dir=export.parent) as temp:
                staging = Path(temp) / "video"
                staging.mkdir()
                for name in FILES:
                    shutil.copyfile(tmp / name, staging / name)
                staging.rename(export)
        elif any(
            digest((export / name).read_bytes()) != digest((tmp / name).read_bytes())
            for name in FILES
            if name != "quality_report.json"
        ):
            raise ValueError("Конфликт экспорта")
        with db(root) as c:
            c.execute("insert into videos values(?,?,?)", (tid, h, str(export)))
            c.execute(
                "insert or replace into quality_reports values(?,?)",
                (tid, (export / "quality_report.json").read_text()),
            )
            c.execute("update tasks set status='READY' where id=?", (tid,))


def run(root, opt, cfg, resume=False):
    with db(root) as c:
        if c.execute("pragma quick_check").fetchone()[0] != "ok":
            raise ValueError("Повреждение базы")
    with (root / "producer.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if resume:
            with db(root) as c:
                row = c.execute(
                    "select * from production_batches order by created desc limit 1"
                ).fetchone()
                if not row:
                    raise ValueError("Нет партии")
                batch = row["id"]
                opt = json.loads(row["options"])
        else:
            batch = uuid.uuid4().hex[:12]
            with db(root) as c:
                c.execute(
                    "insert into production_batches values(?,?,?)",
                    (batch, dump(opt), time.time()),
                )
        dest = root / "batches" / batch
        dest.mkdir(exist_ok=True, parents=True)
        with db(root) as c:
            pending = [
                json.loads(r[0])
                for r in c.execute(
                    "select payload from tasks where batch=? and status not in ('READY','FAILED')",
                    (batch,),
                )
            ]
        end = time.monotonic() + 60 * opt["max_runtime_minutes"]
        workers = min(
            worker_limit(cfg),
            int(opt["workers"]) if opt["workers"] != "auto" else cfg["max_workers"],
        )

        def totals():
            with db(root) as c:
                return c.execute(
                    "select count(*),count(case when status='READY' then 1 end) from tasks where batch=?",
                    (batch,),
                ).fetchone()

        with concurrent.futures.ThreadPoolExecutor(workers) as pool:
            active = {}
            while True:
                tries, ready = totals()
                while (
                    len(active) < min(workers, opt["count"] - ready)
                    and time.monotonic() < end
                    and not (root / "pause").exists()
                    and shutil.disk_usage(root).free > cfg["min_disk_mb"] * 1048576
                ):
                    t = (
                        pending.pop(0)
                        if pending
                        else reserve(root, batch, opt["category"], opt["source"])
                        if tries < opt["max_attempts"]
                        else None
                    )
                    if not t:
                        break
                    checkpoint(root)
                    tries += 1
                    active[pool.submit(worker, root, t, opt, cfg)] = t["id"]
                if not active:
                    break
                done, _ = concurrent.futures.wait(
                    active, return_when=concurrent.futures.FIRST_COMPLETED
                )
                for f in done:
                    tid = active.pop(f)
                    if f.exception():
                        err = str(f.exception())[:1500]
                        print(tid, err, flush=True)
                        with db(root) as c:
                            c.execute(
                                "update tasks set status='FAILED' where id=?", (tid,)
                            )
                            c.execute(
                                "insert into production_logs values(?,'FAILED',0,?,?)",
                                (tid, err, time.time()),
                            )
                checkpoint(root)
        checkpoint(root)
        with db(root) as c:
            videos = [
                dict(r)
                for r in c.execute(
                    "select v.* from videos v join tasks t on v.task=t.id where batch=? order by task",
                    (batch,),
                )
            ]
            times = [
                r[0]
                for r in c.execute(
                    "select json_extract(q.payload,'$.wall_seconds') from quality_reports q join tasks t on t.id=q.task where batch=?",
                    (batch,),
                )
            ]
            stages = dict(
                c.execute(
                    "select stage,sum(seconds) from production_logs l join tasks t on t.id=l.task where batch=? group by stage",
                    (batch,),
                )
            )
        report = dict(
            id=batch,
            requested=opt["count"],
            ready=len(videos),
            attempts=totals()[0],
            mean_seconds=statistics.mean(times) if times else None,
            median_seconds=statistics.median(times) if times else None,
            worker_stage_seconds=stages,
        )
        save(dest / "batch_report.json", report)
        save(
            dest / "manifest.json",
            [dict(id=v["task"], sha256=v["hash"]) for v in videos],
        )
        (dest / "batch_report.md").write_text(
            f"# Партия {batch}\n\nГотово {len(videos)} из {opt['count']}.\n"
        )
        archive = dest / "batch.zip.tmp"
        with zipfile.ZipFile(archive, "w") as z:
            for v in videos:
                for name in FILES:
                    z.write(Path(v["path"]) / name, v["task"] + "/" + name)
            for name in ("batch_report.json", "batch_report.md", "manifest.json"):
                z.write(dest / name, name)
        archive.replace(dest / "batch.zip")
        if os.getenv("OGE_RECEIPT"):
            Path(os.environ["OGE_RECEIPT"]).write_text(str(dest))
        print(dump(report), flush=True)
        return len(videos) == opt["count"]
