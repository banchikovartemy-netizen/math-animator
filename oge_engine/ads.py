"""Explicitly approved, labelled end card; never overwrites the editorial master."""

import json
import tempfile
from pathlib import Path
from .media import PROFILES, command, qc
from .store import db, dump
from PIL import Image, ImageDraw, ImageFont


def variant(root, tid, config):
    if not all(
        config.get(k) is True
        for k in (
            "approved",
            "legal_review",
            "platform_review",
            "minor_audience_review",
        )
    ):
        raise ValueError("Кампания требует согласования")
    duration = config["seconds"]
    if not 3 <= duration <= 10:
        raise ValueError("Вставка должна длиться от 3 до 10 секунд")
    with db(root) as c:
        row = c.execute(
            "select path,payload from videos join quality_reports using(task) where task=?",
            (tid,),
        ).fetchone()
        if not row:
            raise ValueError("Видео отсутствует")
        original = Path(row[0]) / "video.mp4"
        report = json.loads(row[1])
        quality = report["profile"]
        if report["duration"] + duration > 60:
            raise ValueError("Превышена длительность")
        import hashlib

        code = hashlib.sha256(dump(config).encode()).hexdigest()[:16]
        folder = root / "ads" / code / tid
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / "video.mp4"
        if target.exists():
            return target
        w, h, fps = PROFILES[quality]
        with tempfile.TemporaryDirectory(dir=folder) as temp:
            path = Path(temp)
            im = Image.new("RGB", (w, h))
            dr = ImageDraw.Draw(im)
            lines = ["Реклама", config["advertiser"], config["message"]] + [
                str(config[k]) for k in ("promo", "erid") if config.get(k)
            ]
            for index, line in enumerate(lines):
                font = ImageFont.truetype("DejaVuSans.ttf", int(w * 0.04))
                if dr.textlength(line, font=font) > 0.8 * w:
                    raise ValueError("Текст рекламы слишком длинный")
                dr.text(
                    (w * 0.46, h * (0.30 + index * 0.08)),
                    line,
                    font=font,
                    anchor="mm",
                    fill="white",
                )
            im.save(path / "card.png")
            command(
                "ffmpeg",
                "-v",
                "error",
                "-loop",
                "1",
                "-framerate",
                fps,
                "-i",
                path / "card.png",
                "-f",
                "lavfi",
                "-i",
                "anullsrc=r=24000:cl=mono",
                "-t",
                duration,
                "-threads",
                2,
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                path / "ad.mp4",
            )
            # Concatenate compressed video; normalize AAC sampling at the join.
            command(
                "ffmpeg",
                "-v",
                "error",
                "-i",
                original,
                "-i",
                path / "ad.mp4",
                "-filter_complex",
                "[0:v][0:a][1:v][1:a]concat=n=2:v=1:a=1[v][a]",
                "-map",
                "[v]",
                "-map",
                "[a]",
                "-threads",
                2,
                "-c:v",
                "libx264",
                "-c:a",
                "aac",
                path / "video.mp4",
            )
            qc(path / "video.mp4", quality)
            (path / "video.mp4").replace(target)
        c.execute(
            "insert or ignore into advertising_campaigns values(?,?)",
            (code, dump(config)),
        )
        c.execute(
            "create table if not exists integrations(campaign text,task text,primary key(campaign,task))"
        )
        c.execute("insert or ignore into integrations values(?,?)", (code, tid))
        return target
