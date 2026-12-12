import json
import sqlite3
import wave
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import pytest
from oge_engine.catalog import TOPICS, task, solve
from oge_engine.store import setup, reserve, db, backup, insert
from oge_engine.media import script, timeline, PROFILES
from oge_engine.voice import clip, speak
import jsonschema


@pytest.mark.parametrize("kind", list(TOPICS))
def test_exact_and_script(kind):
    for n in (1, 12, 199):
        t = task(kind, n)
        s = solve(t)
        assert all(s["checks"]) and len(s["steps"]) == 2
        jsonschema.validate(
            script(t, s),
            json.loads(Path("oge_engine/storyboard.schema.json").read_text()),
        )
        with pytest.raises(ValueError):
            solve(dict(t, answer="неверно"))


def test_parallel_reservation_and_backup(tmp_path):
    setup(tmp_path)
    with ThreadPoolExecutor(4) as pool:
        rows = list(
            pool.map(lambda i: reserve(tmp_path, str(i), "all", "author"), range(12))
        )
    assert len({r["id"] for r in rows}) == 12
    dst = tmp_path / "backup.sqlite"
    backup(tmp_path, dst)
    with sqlite3.connect(dst) as c:
        assert (
            c.execute("select count(*) from tasks where status='RESERVED'").fetchone()[
                0
            ]
            == 12
        )
    with db(tmp_path) as c, pytest.raises(sqlite3.IntegrityError):
        insert(c, rows[0])


def test_no_implicit_history(tmp_path):
    with pytest.raises(sqlite3.OperationalError):
        reserve(tmp_path, "x", "all", "author")
    (tmp_path / "orphan").touch()
    with pytest.raises(ValueError):
        setup(tmp_path)


def test_provider_failure_never_commits(tmp_path):
    class Offline:
        name = "offline"
        calls = 0

        def save(self, text, path):
            self.calls += 1
            raise ConnectionError()

    p = Offline()
    with pytest.raises(ConnectionError):
        clip(tmp_path, "проверка", p, 0)
    assert p.calls == 3 and not list(tmp_path.iterdir())


def test_clip_repair_and_cache(tmp_path):
    import subprocess

    class Sine:
        name = "test-fixture"
        calls = 0

        def save(self, text, path):
            self.calls += 1
            subprocess.run(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-y",
                    "-f",
                    "lavfi",
                    "-i",
                    "sine=duration=1",
                    str(path),
                ],
                check=True,
            )

    p = Sine()
    a, hit = clip(tmp_path, "один", p, 0)
    assert not hit
    assert clip(tmp_path, "один", p, 0) == (a, True)
    a.write_bytes(b"bad")
    assert not clip(tmp_path, "один", p, 0)[1] and p.calls == 2


def test_missing_disk(tmp_path):
    from oge_engine.production import run

    setup(tmp_path)
    assert not run(
        tmp_path,
        dict(
            count=1,
            category="all",
            source="author",
            workers="auto",
            max_attempts=1,
            max_runtime_minutes=1,
        ),
        dict(max_workers=1, min_disk_mb=10**14),
    )
    with db(tmp_path) as c:
        assert c.execute("select count(*) from videos").fetchone()[0] == 0


def test_speech():
    assert "больше или равно" in speak("x ≥ 12")
    assert "корень" in speak("√16") and "в кубе" in speak("2³")


def test_offline_voice_integrity(tmp_path):
    import hashlib
    from oge_engine.recordings import RecordedVoice

    source = tmp_path / "take.mp3"
    source.write_bytes(b"fixture")
    manifest = tmp_path / "voice.json"
    manifest.write_text(
        json.dumps(
            dict(
                voice="studio",
                license="CC0",
                clips={
                    "Привет": dict(
                        file=source.name,
                        sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
                    )
                },
            )
        )
    )
    voice = RecordedVoice(manifest)
    voice.save("Привет", tmp_path / "out.mp3")
    assert (tmp_path / "out.mp3").read_bytes() == source.read_bytes()
    source.write_bytes(b"changed")
    with pytest.raises(ValueError):
        voice.save("Привет", tmp_path / "out.mp3")


def test_ffmpeg_failure(tmp_path):
    from oge_engine.media import qc
    from subprocess import CalledProcessError

    f = tmp_path / "corrupt.mp4"
    f.write_bytes(b"damaged")
    with pytest.raises(CalledProcessError):
        qc(f, "preview")


def test_history_guard_rejects_empty_snapshot(tmp_path):
    from oge_engine.checkpoint import verify_history

    setup(tmp_path)
    backup(tmp_path, tmp_path / "stale.db")
    reserve(tmp_path, "batch", "all", "author")
    backup(tmp_path, tmp_path / "new.db")
    verify_history(tmp_path / "stale.db", tmp_path / "new.db")
    with pytest.raises(ValueError):
        verify_history(tmp_path / "new.db", tmp_path / "stale.db")


def test_backup_without_sqlite_sidecars(tmp_path):
    from shutil import copyfile

    setup(tmp_path)
    reserve(tmp_path, "batch", "all", "author")
    snapshot = tmp_path / "snapshot.db"
    backup(tmp_path, snapshot)
    copied = tmp_path / "transfer.db"
    copyfile(snapshot, copied)
    with sqlite3.connect(copied.as_uri() + "?immutable=1", uri=True) as c:
        assert c.execute("pragma journal_mode").fetchone()[0] == "delete"
        assert c.execute(
            "select count(*) from tasks where batch='batch'"
        ).fetchone() == (1,)


def test_continuous_lesson():
    from oge_engine.motion import storyboard

    t = task("equations", 1)
    rows = script(t, solve(t))
    assert rows[0]["formula"] == "3x + 3 = 12"
    assert rows[2]["formula"] == "3x + 3 − 3 = 12 − 3"
    assert rows[-1]["formula"] == "x = 3"
    assert "3 · 3 + 3 = 12" in [r["formula"] for r in rows]
    board = storyboard(
        t, rows, [120] * len(rows), 30, dict(font="DejaVu Sans", gold="#FFD166")
    )
    assert board.count("ОГЭ № 9") == 1
    assert "АВТОРСКИЙ" not in board and "Шаг" not in board and "64D8CB" not in board
    assert len(board.splitlines()) > 100


def test_neural_default_and_all_layouts():
    import tomllib
    from oge_engine.motion import layout

    cfg = tomllib.loads(Path("oge_engine/settings.toml").read_text())
    assert cfg["voice"] == "silero-v5-ru-eugene"
    for k in TOPICS:
        for i in [1, 200]:
            t = task(k, i)
            rows = script(t, solve(t))
            assert rows[-1]["label"] == "Ответ"
            for row in rows:
                assert all(
                    40 < g.x < 970 for g in layout(row["formula"], 850, 144, cfg)
                )


def test_motion_boundaries_are_visible_on_the_intended_frame():
    from oge_engine.motion import stamp
    from oge_engine.media import PROFILES

    for _, _, fps in PROFILES.values():
        for frame in range(60 * fps + 1):
            hours, minutes, seconds = stamp(frame, fps).split(":")
            cs = (3600 * int(hours) + 60 * int(minutes)) * 100
            cs += int(seconds.replace(".", ""))
            assert (frame - 1) * 100 < cs * fps <= frame * 100


def test_russian_inflection_in_narration():
    assert speak("1/3 + 2/6") == "одна третья плюс две шестых"
    assert speak("3/10") == "три десятых"
    assert speak("324 руб.") == "триста двадцать четыре рубля"
    assert speak("11%") == "одиннадцать процентов"
    assert speak("21 шт.") == "двадцать одна штука"
    assert speak("√(18 · 2)") == "корень из произведения чисел восемнадцать и два"
    t = task("probability", 1)
    assert "три синих шара" in script(t, solve(t))[0]["speech"]


@pytest.mark.parametrize("quality", list(PROFILES))
def test_centered_visible_text_and_solution(tmp_path, quality):
    """Check the rendered ink, including the first and final frames of a lesson."""
    import subprocess
    import numpy as np
    from oge_engine.motion import storyboard

    w, h, fps = PROFILES[quality]
    cfg = dict(font="DejaVu Sans", gold="#FFD166")
    t = task("word", 7)
    rows = script(t, solve(t))
    # Keep the real time base for libass, sampling one settled frame per cue.
    board = storyboard(t, rows, [2 * fps] * len(rows), fps, cfg)
    (tmp_path / "layout.ass").write_text(board)
    raw = subprocess.check_output(
        [
            "ffmpeg",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            f"color=black:s={w}x{h}:r=1",
            "-vf",
            r"ass=layout.ass,select=mod(n\,2),format=gray",
            "-frames:v",
            str(len(rows)),
            "-fps_mode",
            "passthrough",
            "-f",
            "rawvideo",
            "-",
        ],
        cwd=tmp_path,
    )
    frames = np.frombuffer(raw, dtype=np.uint8).reshape(len(rows), h, w)
    for i, frame in enumerate(frames):
        visible = frame > 70
        occupied = np.flatnonzero(visible.any(axis=1))
        lines = np.split(occupied, np.where(np.diff(occupied) > h / 100)[0] + 1)
        assert len(lines) > 2
        for line in lines:
            cols = np.flatnonzero(visible[line].any(axis=0))
            assert abs((cols[0] + cols[-1] + 1) / 2 - w / 2) <= 1
        top = int(h * (0.38 if i == 0 else 0.42))
        active = np.flatnonzero(visible[top : int(0.62 * h)].any(axis=1))
        assert abs((active[0] + active[-1] + 1) / 2 + top - h / 2) <= 1


def test_centered_multiline_and_formulas_for_every_category():
    from itertools import groupby
    from oge_engine.motion import CENTER_X, CENTER_Y, ink, layout

    for kind in TOPICS:
        t = task(kind, 12)
        for row in script(t, solve(t)):
            glyphs = layout(row["formula"], CENTER_Y, 144, dict(font="DejaVu Sans"))
            all_edges = []
            for _, line in groupby(glyphs, key=lambda g: g.y):
                edges = []
                for g in line:
                    left, top, right, bottom = ink(g.text, g.font, g.size)
                    edges.extend((g.x + left, g.x + right))
                    all_edges.extend((g.y + top, g.y + bottom))
                assert (min(edges) + max(edges)) / 2 == pytest.approx(CENTER_X)
            assert (min(all_edges) + max(all_edges)) / 2 == pytest.approx(CENTER_Y)


def test_narration_distinguishes_punctuation_from_division():
    assert "делить" not in speak("Продажи по дням: 8, 10, 12 штук.")
    assert "делить на" in speak("8⁵ : 8³")
    assert speak("14:7") == "четырнадцать делить на семь"
