"""Pièces jointes déterministes de la sonde des labos.

Rien de réel n'est commité : la planche est dessinée, la « voix » est un
signal harmonique modulé (elle exerce la chaîne XTTS/STT, pas sa qualité),
le clip est un dégradé animé. Le rapport le dit en ces termes.
"""

from __future__ import annotations

import io
import math
import struct
import wave
from pathlib import Path

from PIL import Image, ImageDraw


def manga_page_png() -> bytes:
    img = Image.new("RGB", (512, 768), "white")
    d = ImageDraw.Draw(img)
    d.rectangle([8, 8, 504, 760], outline="black", width=4)  # case
    for box, text in (((60, 80, 300, 200), "HELLO"), ((220, 420, 460, 540), "RUN!")):
        d.ellipse(box, fill="white", outline="black", width=3)  # bulle
        d.text((box[0] + 70, box[1] + 50), text, fill="black")
    out = io.BytesIO()
    img.save(out, format="PNG", optimize=False)
    return out.getvalue()


def voice_like_wav(seconds: float = 3.0, rate: int = 16000) -> bytes:
    n = int(seconds * rate)
    frames = bytearray()
    for i in range(n):
        t = i / rate
        env = 0.5 * (1 + math.sin(2 * math.pi * 3 * t))  # « syllabes »
        s = sum(math.sin(2 * math.pi * 120 * k * t) / k for k in (1, 2, 3, 4))
        frames += struct.pack("<h", int(12000 * env * s / 2.1))
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(bytes(frames))
    return out.getvalue()


def tiny_mp4() -> bytes | None:
    try:
        import imageio.v3 as iio
        import numpy as np
    except ImportError:
        return None
    frames = []
    for f in range(8):
        y, x = np.mgrid[0:64, 0:64]
        frames.append(
            np.stack(
                [(x * 4 + f * 30) % 256, (y * 4) % 256, np.full_like(x, 128)], -1
            ).astype("uint8")
        )
    try:
        return iio.imwrite("<bytes>", np.stack(frames), extension=".mp4", fps=8)
    except Exception:
        return None


def ensure_fixtures(directory: Path) -> dict[str, Path | None]:
    directory.mkdir(parents=True, exist_ok=True)
    paths: dict[str, Path | None] = {}
    for name, data in (
        ("manga_page.png", manga_page_png()),
        ("voice.wav", voice_like_wav()),
    ):
        p = directory / name
        p.write_bytes(data)
        paths[name] = p
    clip = tiny_mp4()
    if clip:
        p = directory / "clip.mp4"
        p.write_bytes(clip)
        paths["clip.mp4"] = p
    else:
        paths["clip.mp4"] = None
    return paths
