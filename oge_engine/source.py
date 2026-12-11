"""Refresh a fixed official spec URL explicitly; production only reads local data."""

import hashlib
import time
from urllib.request import urlopen
from zipfile import ZipFile
from io import BytesIO
from .catalog import SPEC

EXPECTED = "315ac3e5dcdebbac9c8c85c87814d9e008dfc1b44f17cfb15ec392852d943303"


def refresh(root):
    path = root / "spec-2027.zip"

    def verify(data):
        if hashlib.sha256(data).hexdigest() != EXPECTED:
            raise ValueError("Спецификация изменилась: требуется сверка номеров")
        with ZipFile(BytesIO(data)) as archive:
            if archive.testzip():
                raise ValueError("Повреждён документ ФИПИ")

    if path.exists() and time.time() - path.stat().st_mtime < 86400:
        verify(path.read_bytes())
        return path
    with urlopen(SPEC, timeout=20) as response:
        data = response.read(12 * 1024 * 1024)
    verify(data)
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(data)
    tmp.replace(path)
    return path
