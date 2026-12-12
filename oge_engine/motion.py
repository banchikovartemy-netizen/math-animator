"""A continuous blackboard. Formula glyphs stay aligned across adjacent cues."""

from dataclasses import dataclass
from difflib import SequenceMatcher
from functools import lru_cache
import re
import subprocess
from PIL import ImageFont

WHITE = "F6F5F2"
DIM = "ABAEB8"


@lru_cache(maxsize=32)
def face(name):
    return subprocess.check_output(["fc-match", "-f", "%{file}", name], text=True)


@dataclass(frozen=True)
class Glyph:
    text: str
    x: float
    y: float
    size: float
    font: str
    color: str = WHITE


def layout(value, y, size, style, color=WHITE):
    prose = bool(re.search(r"[а-яё]{4}", value, re.I))
    family = style["font"] if prose else "DejaVu Serif"
    tokens = value.split() if prose else re.findall(r"\d+|[а-яА-ЯёЁ]+|\S", value)
    for pt in range(size, 28, -2):
        font = ImageFont.truetype(face(family), pt)
        lines = [[]]
        widths = [0]
        for tok in tokens:
            width = font.getlength(tok)
            gap = pt * 0.29 if lines[-1] else 0
            if not prose and lines[-1]:
                prev = lines[-1][-1][0]
                if (
                    tok in "²³⁵%ₘₐₓ)"
                    or prev in "(√±"
                    or (tok in "xy" and prev.isdecimal())
                ):
                    gap = pt * 0.035
                elif prev == "/" or tok == "/":
                    gap = pt * 0.10
            if prose and widths[-1] + gap + width > 852:
                lines.append([])
                widths.append(0)
                gap = 0
            lines[-1].append((tok, widths[-1] + gap + width / 2))
            widths[-1] += gap + width
        if max(widths) <= 852 and len(lines) * pt * 1.35 <= 425:
            return [
                Glyph(
                    tok,
                    505 + x - w / 2,
                    y + (i - (len(lines) - 1) / 2) * pt * 1.35,
                    pt,
                    family,
                    color,
                )
                for i, (line, w) in enumerate(zip(lines, widths))
                for tok, x in line
            ]
    raise ValueError(f"Формула слишком длинная: {value}")


def ease(u):
    return u * u * u * (10 + u * (-15 + 6 * u))


def blend(a, b, t):
    return a + (b - a) * t


def tint(a, b, t):
    return "".join(
        f"{round(blend(int(a[i : i + 2], 16), int(b[i : i + 2], 16), t)):02X}"
        for i in [0, 2, 4]
    )


def transition(before, after, u):
    """Match ordered tokens so equal digits on opposite sides never cross."""
    t = ease(u)
    matcher = SequenceMatcher(
        None, [g.text for g in before], [g.text for g in after], autojunk=False
    )
    for mode, i, j, k, l in matcher.get_opcodes():
        if mode == "equal":
            for a, b in zip(before[i:j], after[k:l]):
                yield (
                    Glyph(
                        b.text,
                        blend(a.x, b.x, t),
                        blend(a.y, b.y, t),
                        blend(a.size, b.size, t),
                        b.font,
                        tint(a.color, b.color, t),
                    ),
                    1,
                )
        else:
            for a in before[i:j]:
                yield (
                    Glyph(a.text, a.x, a.y - 46 * t, a.size, a.font, a.color),
                    max(0, 1 - 1.6 * t),
                )
            for b in after[k:l]:
                yield (
                    Glyph(b.text, b.x, b.y + 48 * (1 - t), b.size, b.font, b.color),
                    max(0, 1.55 * t - 0.55),
                )


def stamp(frame, fps):
    # libass samples at frame PTS. Rounding up delays the event one frame.
    cs = 100 * frame // fps
    return f"{cs // 360000}:{cs // 6000 % 60:02}:{cs // 100 % 60:02}.{cs % 100:02}"


def event(start, end, fps, g, alpha=1):
    if alpha <= 0 or end <= start:
        return ""
    rgb = g.color
    bgr = rgb[4:] + rgb[2:4] + rgb[:2]
    text = g.text.replace("\\", "").replace("{", "").replace("}", "")
    tags = (
        rf"{{\an5\pos({g.x:.2f},{g.y:.2f})\fn{g.font}\fs{g.size * 1.15:.2f}"
        rf"\c&H{bgr}&\alpha&H{round((1 - alpha) * 255):02X}&}}"
    )
    return (
        f"Dialogue: 0,{stamp(start, fps)},{stamp(end, fps)},Main,,0,0,0,,{tags}{text}\n"
    )


HEADER = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
ScaledBorderAndShadow: yes
WrapStyle: 2
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Main,DejaVu Sans,55,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,5,0,0,0,1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def storyboard(t, rows, frames, fps, style):
    gold = style["gold"].lstrip("#")
    output = [
        HEADER,
        event(
            0,
            sum(frames),
            fps,
            Glyph(f"ОГЭ № {t['number']}", 505, 245, 58, style["font"]),
        ),
    ]
    before = []
    old_active = []
    original = rows[0]["formula"]
    now = 0
    history = []
    if t["category"] in ("geometry", "graphs"):
        start = stamp(frames[0], fps)
        end = stamp(sum(frames[:-1]), fps)
        if t["category"] == "geometry":
            drawing = (
                "m 364 1340 l 364 1550 644 1550 364 1340 m 364 1525 l 389 1525 389 1550"
            )
        else:
            drawing = (
                "m 316 1440 l 705 1440 m 328 1320 l 328 1550 m 328 1540 l 678 1340"
            )
        output.append(
            f"Dialogue: 0,{start},{end},Main,,0,0,0,,"
            + r"{\an7\pos(0,0)\p1\bord3\1a&HFF&\3c&HFFFFFF&\fad(550,400)}"
            + drawing
            + "\n"
        )
    for i, (row, count) in enumerate(zip(rows, frames)):
        text = row["formula"]
        opening = not history or (len(history) == 1 and text == original)
        if not history or history[-1] != text:
            history.append(text)
        final = i == len(rows) - 1
        color = gold if final else WHITE
        active = layout(
            text,
            850 if opening else 1150,
            144 if opening or final else 112,
            style,
            color,
        )
        if t["category"] == "equations" and not final:
            focus = {
                1: [0, 1],
                2: [4, 5, 8, 9],
                3: [3],
                4: [3],
                5: [2, 3, 6, 7],
                6: [0],
                7: [2],
                8: [2],
                9: [0],
            }
            from dataclasses import replace

            active = [
                replace(g, color=gold) if index in focus.get(i, []) else g
                for index, g in enumerate(active)
            ]
        target = []
        if not opening:
            target += layout(original, 540, 80, style, DIM)
            if (
                len(history) > 2
                and history[-2] != original
                and not re.search(r"[а-яё]{4}", original, re.I)
            ):
                target += layout(history[-2], 860, 67, style, DIM)
        target += active
        # The first cue is fully visible from frame zero.
        duration = (
            min(round(fps * style.get("transition_seconds", 0.85)), count - 1)
            if old_active
            else 0
        )
        # Keep the first expression in place while the working copy separates.
        for f in range(duration):
            u = (f + 1) / duration
            # Maintain the main line as a single object even as the earlier
            # steps move into the dimmed history area.
            for glyph, opacity in transition(before, target[: -len(active)], u):
                output.append(event(now + f, now + f + 1, fps, glyph, opacity))
            for glyph, opacity in transition(old_active, active, u):
                output.append(event(now + f, now + f + 1, fps, glyph, opacity))
        for g in target:
            output.append(event(now + duration, now + count, fps, g))
        now += count
        before = target[: -len(active)]
        old_active = active
    return "".join(output)


def encode(t, rows, frames, profile, style, tmp):
    w, h, fps = profile
    (tmp / "motion.ass").write_text(storyboard(t, rows, frames, fps, style))
    cmd = [
        "ffmpeg",
        "-v",
        "error",
        "-y",
        "-f",
        "lavfi",
        "-i",
        f"color=black:s={w}x{h}:r={fps}",
        "-i",
        "voice.wav",
        "-filter_threads",
        "1",
        "-vf",
        "ass=motion.ass",
        "-frames:v",
        str(sum(frames)),
        "-threads",
        "2",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "17",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "160k",
        "-movflags",
        "+faststart",
        "video.mp4",
    ]
    subprocess.run(cmd, check=True, timeout=420, cwd=tmp)
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-y",
            "-i",
            "video.mp4",
            "-frames:v",
            "1",
            "cover.png",
        ],
        check=True,
        cwd=tmp,
        timeout=30,
    )
