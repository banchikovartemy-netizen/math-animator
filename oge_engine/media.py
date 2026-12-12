"""Generate timed teaching cards, measured speech cues and a single H.264 encode."""

import json
import math
import subprocess
import wave
from pathlib import Path
from .lesson import script
from .motion import encode

PROFILES = {
    "standard": (1080, 1920, 30),
    "preview": (540, 960, 24),
    "high": (1080, 1920, 60),
}


def command(*args, timeout=240):
    return subprocess.run(
        list(map(str, args)), check=True, capture_output=True, timeout=timeout
    ).stdout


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


def render(t, rows, clips, frames, lengths, quality, style, tmp):
    w, h, fps = PROFILES[quality]
    now = 0
    subs = []
    for i, (r, count, spoken) in enumerate(zip(rows, frames, lengths)):
        subs.append(f"{i + 1}\n{stamp(now)} --> {stamp(now + spoken)}\n{r['speech']}\n")
        now += count / fps
    (tmp / "subtitles.srt").write_text("\n".join(subs))
    join_audio(clips, frames, fps, tmp / "voice.wav")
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
        command(
            "ffmpeg",
            "-v",
            "error",
            "-y",
            "-i",
            tmp / "video.mp4",
            "-frames:v",
            1,
            tmp / "cover.png",
        )
        return
    encode(t, rows, frames, PROFILES[quality], style, tmp)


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
