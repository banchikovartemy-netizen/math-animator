"""Generate timed teaching cards, measured speech cues and a single H.264 encode."""

import json
import math
import subprocess
import wave
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from .voice import speak

PROFILES = {
    "standard": (1080, 1920, 30),
    "preview": (540, 960, 24),
    "high": (1080, 1920, 60),
}


def command(*args, timeout=240):
    return subprocess.run(
        list(map(str, args)), check=True, capture_output=True, timeout=timeout
    ).stdout


def script(t, s, short=False):
    end = s["answer"] + " " + s["unit"]
    check = "Запомните этот порядок действий. Сначала определяем, что известно, затем выполняем преобразования и проверяем полученный ответ по условию."
    rows = [
        ("Условие", t["statement"], "", speak(t["statement"])),
        ("Как решать", s["steps"][0]["explanation"], "", s["steps"][0]["speech"]),
        (
            "Шаг 1",
            s["steps"][0]["explanation"],
            s["steps"][0]["result"],
            "Получаем следующее равенство. " + speak(s["steps"][0]["result"]),
        ),
        (
            "Шаг 2",
            s["steps"][1]["explanation"],
            s["steps"][1]["result"],
            s["steps"][1]["speech"],
        ),
        ("Ответ", t["statement"], end, "Ответ. " + speak(end) + ". " + check),
    ]
    if short:
        rows[2] = (*rows[2][:3], speak(rows[2][2]))
        rows[-1] = (*rows[-1][:3], "Ответ. " + speak(end) + ".")
    return [
        dict(label=l, caption=c, formula=f, speech=v.strip()) for l, c, f, v in rows
    ]


def timeline(paths, fps):
    lengths = []
    for p in paths:
        with wave.open(str(p)) as f:
            lengths.append(f.getnframes() / f.getframerate())
    # Screen reading time after each spoken cue, bounded to keep the pace natural.
    gap = max(0.28, (40.2 - sum(lengths)) / len(paths))
    if gap > 2.7:
        raise ValueError("Слишком короткий сценарий")
    frames = [math.ceil((d + gap) * fps) for d in lengths]
    return frames, lengths


def join_audio(paths, frames, fps, dest):
    with wave.open(str(dest), "wb") as out:
        out.setparams((1, 2, 24000, 0, "NONE", ""))
        for p, count in zip(paths, frames):
            with wave.open(str(p)) as src:
                raw = src.readframes(src.getnframes())
            out.writeframes(raw + b"\0" * (2 * round(count * 24000 / fps) - len(raw)))


def stamp(sec):
    ms = round(sec * 1000)
    return (
        f"{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02},{ms % 1000:03}"
    )


def card(t, row, style):
    im = Image.new("RGB", (1080, 1920), style["background"])
    draw = ImageDraw.Draw(im)
    face = command("fc-match", "-f", "%{file}", style["font"]).decode()

    def block(txt, y, size, color, limit):
        while size >= 30:
            font = ImageFont.truetype(face, size)
            lines = [""]
            for word in txt.split():
                line = (lines[-1] + " " + word).strip()
                if lines[-1] and font.getlength(line) > 810:
                    lines.append(word)
                else:
                    lines[-1] = line
            if (
                len(lines) * (size + 14) <= limit
                and max(map(font.getlength, lines)) <= 810
            ):
                break
            size -= 2
        else:
            raise ValueError("Текст не помещается в безопасную зону")
        for line in lines:
            draw.text((485, y), line, font=font, fill=color, anchor="mt")
            y += size + 14

    cyan, gold = style["accent"], style["gold"]
    block(f"ОГЭ   •   № {t['number']}", 180, 54, cyan, 82)
    block(t["topic"], 285, 55, "white", 180)
    block("АВТОРСКИЙ АНАЛОГ", 480, 31, cyan, 65)
    block(t["statement"], 610, 56, "white", 340)
    draw.line((84, 1030, 886, 1030), fill=cyan, width=3)
    block(row["label"], 1095, 44, cyan, 90)
    if row["label"] != "Условие":
        if row["label"] != "Ответ":
            block(row["caption"], 1200, 40, "white", 230)
        block(row["formula"], 1460, 72, gold, 170)
    else:
        block("Что известно и что нужно найти?", 1210, 48, gold, 200)
    if row["label"] == "Как решать":
        # Place scaled diagrams in the reserved lower band below the explanation.
        if t["category"] == "geometry":
            draw.line(
                [(340, 1470), (340, 1590), (500, 1590), (340, 1470)], fill=gold, width=5
            )
            draw.line([(340, 1572), (358, 1572), (358, 1590)], fill=cyan, width=3)
        if t["category"] == "graphs":
            a = t["index"] + 2
            # x in [0,2a], y in [-ab,ab]; midpoint of x axis is the root.
            draw.line((275, 1530, 700, 1530), fill="white", width=2)
            draw.line((275, 1440, 275, 1620), fill="white", width=2)
            draw.line((275, 1610, 675, 1450), fill=cyan, width=5)
            draw.ellipse((469, 1524, 481, 1536), fill=gold)
            draw.text((470, 1540), str(a), font=ImageFont.truetype(face, 30), fill=gold)
    return im


def render(t, rows, clips, frames, lengths, quality, style, tmp):
    w, h, fps = PROFILES[quality]
    entries = []
    subs = []
    now = 0
    for i, (r, count, spoken) in enumerate(zip(rows, frames, lengths)):
        im = card(t, r, style)
        if i == 0:
            im.save(tmp / "cover.png")
        img = tmp / f"card{i}.png"
        im.resize((w, h), Image.Resampling.LANCZOS).save(img)
        entries.extend(
            [
                f"file '{img.name}'",
                f"option framerate {fps}",
                f"duration {count / fps:.9f}",
            ]
        )
        subs.append(f"{i + 1}\n{stamp(now)} --> {stamp(now + spoken)}\n{r['speech']}\n")
        now += count / fps
    (tmp / "subtitles.srt").write_text("\n".join(subs))
    (tmp / "slides.txt").write_text(
        "\n".join(entries + [f"file '{img.name}'", f"option framerate {fps}"])
    )
    join_audio(clips, frames, fps, tmp / "voice.wav")
    # Fade each step in during its first six frames using the measured timeline.
    filters = [f"fps={fps}"] + [
        f"fade=t=in:s={n}:n=6:enable='between(n,{n},{n + 6})'"
        for n in [sum(frames[:i]) for i in range(len(rows))]
    ]
    if style.get("renderer", "cards") == "manim":
        import os, sys

        plan = tmp / "scene_plan.json"
        plan.write_text(
            json.dumps(
                dict(
                    **{k: style[k] for k in ("font", "background", "accent", "gold")},
                    number=t["number"],
                    topic=t["topic"],
                    rows=rows,
                    durations=[n / fps for n in frames],
                )
            )
        )
        cfg = tmp / "manim.cfg"
        cfg.write_text(
            f"[CLI]\nframe_width = 9\nframe_height = 16\npixel_width = {w}\npixel_height = {h}\nframe_rate = {fps}\n"
        )
        target = tmp / "manim"
        subprocess.run(
            [
                sys.executable,
                "-m",
                "manim",
                "--config_file",
                str(cfg),
                "--media_dir",
                str(target),
                "-o",
                "lesson",
                str(Path(__file__).with_name("scene.py")),
                "FactoryLesson",
            ],
            check=True,
            env={**os.environ, "OGE_SCENE_PLAN": str(plan)},
            timeout=600,
        )
        video = next(target.rglob("lesson.mp4"))
        command(
            "ffmpeg",
            "-v",
            "error",
            "-y",
            "-i",
            video,
            "-i",
            tmp / "voice.wav",
            "-map",
            "0:v",
            "-map",
            "1:a",
            "-c:v",
            "copy",
            "-c:a",
            "aac",
            "-shortest",
            tmp / "video.mp4",
        )
        return
    command(
        "ffmpeg",
        "-v",
        "error",
        "-y",
        "-f",
        "concat",
        "-safe",
        "0",
        "-i",
        tmp / "slides.txt",
        "-i",
        tmp / "voice.wav",
        "-vf",
        ",".join(filters),
        "-frames:v",
        sum(frames),
        "-filter_threads",
        1,
        "-threads",
        2,
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        18,
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "128k",
        "-movflags",
        "+faststart",
        tmp / "video.mp4",
    )


def qc(movie, quality):
    import numpy as np

    streams = json.loads(
        command("ffprobe", "-v", "error", "-show_streams", "-of", "json", movie)
    )["streams"]
    v, a = streams
    w, h, fps = PROFILES[quality]
    duration = float(v["duration"])
    if (
        (
            v["width"],
            v["height"],
            v["codec_name"],
            v["pix_fmt"],
            v["r_frame_rate"],
            a["codec_name"],
        )
        != (w, h, "h264", "yuv420p", f"{fps}/1", "aac")
        or not 40 <= duration <= 60
        or abs(float(a["duration"]) - duration) > 0.2
    ):
        raise ValueError("Профиль видео или синхронизация")
    command(
        "ffmpeg",
        "-v",
        "error",
        "-xerror",
        "-threads",
        2,
        "-i",
        movie,
        "-f",
        "null",
        "-",
    )
    # Inspect three decoded frames inside the content area. These checks catch blank
    # encodes and unsafe margins, but cannot establish whether an explanation is clear.
    sampled = []
    for fraction in (0.12, 0.53, 0.88):
        at = duration * fraction
        raw = command(
            "ffmpeg",
            "-v",
            "error",
            "-ss",
            str(at),
            "-i",
            movie,
            "-frames:v",
            "1",
            "-vf",
            "scale=180:320",
            "-pix_fmt",
            "gray",
            "-f",
            "rawvideo",
            "-",
        )
        gray = np.frombuffer(raw, dtype=np.uint8).reshape(320, 180)
        foreground = gray > 45
        if foreground.sum() < 60 or foreground[:12].any() or foreground[-12:].any():
            # A sample at a fade boundary can be black. Verify the adjacent reading frame.
            raw = command(
                "ffmpeg",
                "-v",
                "error",
                "-ss",
                str(at + 0.45),
                "-i",
                movie,
                "-frames:v",
                "1",
                "-vf",
                "scale=180:320",
                "-pix_fmt",
                "gray",
                "-f",
                "rawvideo",
                "-",
            )
            foreground = np.frombuffer(raw, dtype=np.uint8).reshape(320, 180) > 45
        if foreground.sum() < 60 or foreground[:12].any() or foreground[-12:].any():
            raise ValueError("Пустой или обрезанный контрольный кадр")
        sampled.append(round(at, 3))
    pcm = np.frombuffer(
        command(
            "ffmpeg", "-v", "error", "-i", movie, "-map", "0:a:0", "-f", "f32le", "-"
        ),
        dtype="<f4",
    )
    peak = float(np.abs(pcm).max())
    rms = float(np.sqrt(np.mean(pcm**2)))
    quiet = np.sqrt(
        (pcm[: len(pcm) // 2400 * 2400].reshape(-1, 2400) ** 2).mean(axis=1)
    )
    if not 0.015 < rms < 0.4 or peak >= 1 or not (quiet < 0.001).any():
        raise ValueError("Пик, громкость или паузы")
    return dict(
        duration=duration,
        profile=quality,
        decoded=True,
        peak=peak,
        rms=rms,
        checked_frames_seconds=sampled,
        quiet_windows=int((quiet < 0.001).sum()),
        bytes=movie.stat().st_size,
    )
