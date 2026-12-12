import hashlib
import os
import re
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from typing import Protocol
from gtts import gTTS
from num2words import num2words


class Provider(Protocol):
    name: str

    def save(self, text: str, path: Path) -> None: ...


class GoogleRussian:
    name = "gtts-2.5.4-ru"

    def save(self, text, path):
        gTTS(text, lang="ru", timeout=(5, 15)).save(str(path))


def speak(text):
    text = (
        text.replace("км/ч", "километров в час")
        .replace("км", "километров")
        .replace("÷", " делить на ")
        .replace("<", " меньше ")
        .replace("₽", " рублей ")
        .replace("руб.", "рублей")
        .replace("шт.", "штук")
    )
    text = re.sub(
        r"(\d+)%",
        lambda m: m[1] + (" процента" if int(m[1]) in (2, 3, 4) else " процентов"),
        text,
    )
    text = re.sub(r"√(\d+)", r" квадратный корень из числа \1 ", text)
    text = re.sub(r"(\d+)/(\d+)", r" дробь \1 делить на \2 ", text)
    for symbol, word in [
        ("±", " плюс или минус "),
        ("⇒", " следовательно "),
        ("/", " делить на "),
        ("P =", " вероятность равна "),
        ("xₘₐₓ", "наибольший икс"),
        ("x²", "икс в квадрате"),
        ("x", " икс "),
        ("y", " игрек "),
        ("⁵", " в пятой степени "),
        ("³", " в кубе "),
        ("²", " в квадрате "),
        ("≥", " больше или равно "),
        ("−", " минус "),
        ("+", " плюс "),
        ("=", " равно "),
        ("·", " умножить на "),
        (":", " делить на "),
        ("%", " процентов "),
        (" см", " сантиметров"),
    ]:
        text = text.replace(symbol, word)
    return " ".join(
        re.sub(r"\d+", lambda m: num2words(int(m[0]), lang="ru"), text).split()
    )


lock = threading.Lock()


def clip(root, text, provider, spacing):
    key = hashlib.sha256((provider.name + "|pcm-v2|" + text).encode()).hexdigest()
    dest = root / (key + ".wav")
    import wave

    def valid():
        try:
            with wave.open(str(dest)) as f:
                return (
                    f.getframerate() == 24000
                    and f.getnframes() > 2400
                    and len(f.readframes(f.getnframes())) == 2 * f.getnframes()
                )
        except (OSError, EOFError, wave.Error):
            return False

    with lock:
        if valid():
            return dest, True
        with tempfile.TemporaryDirectory(dir=root) as tmp:
            for attempt in range(3):
                try:
                    time.sleep(spacing * (attempt + 1))
                    src = Path(tmp) / "speech.mp3"
                    provider.save(text, src)
                    wav = Path(tmp) / "speech.wav"
                    subprocess.run(
                        [
                            "ffmpeg",
                            "-loglevel",
                            "error",
                            "-y",
                            "-i",
                            str(src),
                            "-af",
                            "loudnorm=I=-18:TP=-2:LRA=8",
                            "-ar",
                            "24000",
                            "-ac",
                            "1",
                            str(wav),
                        ],
                        check=True,
                        timeout=45,
                    )
                    os.replace(wav, dest)
                    if not valid():
                        raise ValueError("Некорректный звук")
                    return dest, False
                except Exception:
                    if attempt == 2:
                        raise
