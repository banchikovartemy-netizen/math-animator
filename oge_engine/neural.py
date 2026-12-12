"""Russian Silero v5, local inference. Model weights are licensed CC BY-NC 4.0."""

from functools import lru_cache
import hashlib
import os
from pathlib import Path
import tempfile
from urllib.request import urlopen
import wave

URL = "https://models.silero.ai/models/tts/ru/v5_ru.pt"
SHA = "7ba04d42340fe0398042eed2e0d12d62e23096d626b1b9feff4dcb1309197ab4"


def weights():
    directory = Path(
        os.environ.get("OGE_MODEL_DIR", Path.home() / ".cache" / "oge-models")
    )
    directory.mkdir(parents=True, exist_ok=True)
    file = directory / "v5_ru.pt"

    def valid(path):
        with path.open("rb") as stream:
            return hashlib.file_digest(stream, "sha256").hexdigest() == SHA

    if file.exists() and valid(file):
        return file
    with tempfile.TemporaryDirectory(dir=directory) as tmp:
        target = Path(tmp) / file.name
        with urlopen(URL, timeout=60) as source, target.open("wb") as stream:
            while data := source.read(1024**2):
                stream.write(data)
        if not valid(target):
            raise ValueError("Контрольная сумма Silero v5 не совпала")
        target.replace(file)
    return file


@lru_cache(maxsize=1)
def model():
    import torch

    torch.set_num_threads(2)
    return torch.package.PackageImporter(str(weights())).load_pickle(
        "tts_models", "model"
    )


class Silero:
    name = "silero-v5-ru-eugene-" + SHA[:10]

    def save(self, text, path):
        import torch

        with torch.inference_mode():
            torch.manual_seed(17)
            sound = model().apply_tts(text=text, speaker="eugene", sample_rate=24000)
        if (
            sound.numel() < 2400
            or not torch.isfinite(sound).all()
            or sound.abs().max() < 0.01
        ):
            raise ValueError("Silero вернул пустую фразу")
        pcm = (sound / sound.abs().max() * 30000).short().numpy().tobytes()
        with wave.open(str(path), "wb") as out:
            out.setparams((1, 2, 24000, 0, "NONE", ""))
            out.writeframes(pcm)
