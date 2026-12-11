"""Opt-in provider for rights-cleared studio recordings, addressed by transcript."""

import hashlib
import json
import shutil
from pathlib import Path


class RecordedVoice:
    def __init__(self, manifest):
        self.base = Path(manifest).resolve().parent
        data = json.loads(Path(manifest).read_text())
        if not data["license"].strip() or not data["voice"].strip():
            raise ValueError("Укажите голос и лицензию записей")
        self.name = (
            "recorded:"
            + data["voice"]
            + ":"
            + hashlib.sha256(Path(manifest).read_bytes()).hexdigest()
        )
        self.clips = data["clips"]

    def save(self, text, path):
        record = self.clips[text]
        file = (self.base / record["file"]).resolve()
        if (
            not file.is_relative_to(self.base)
            or hashlib.sha256(file.read_bytes()).hexdigest() != record["sha256"]
        ):
            raise ValueError("Повреждена запись реплики")
        shutil.copyfile(file, path)
