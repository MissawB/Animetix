"""Lecture d'images depuis des octets video.

Responsabilite unique : decoder du MP4 en memoire (jamais un chemin disque)
en images exploitables par PIL/numpy. `imageio.get_reader(BytesIO(...))` et
`PIL.Image.open(BytesIO(...))` ne savent pas ouvrir un flux MP4 -- mesure sur
la sonde locale (`Could not find a backend...`, `cannot identify image
file...`). La recette validee sur ce poste passe par `imageio.v3` avec le
plugin FFMPEG explicite.

Un pur utilitaire (imageio/PIL/numpy, aucun etat d'adaptateur) : vit dans
`core.utils` pour que `core` n'importe jamais `adapters`.
"""

import io

import imageio.v3 as iio
import numpy as np
from PIL import Image


def read_frames(video_bytes: bytes) -> list[np.ndarray]:
    """Toutes les images d'une video, en tableaux numpy (H, W, 3)."""
    frames = iio.imread(io.BytesIO(video_bytes), extension=".mp4", plugin="FFMPEG")
    return list(frames)


def read_video(video_bytes: bytes) -> tuple[list[np.ndarray], float]:
    """Images et fps reel d'une video (verifie sur ce poste : `immeta`
    fonctionne avec le plugin FFMPEG sur un `BytesIO`)."""
    frames = read_frames(video_bytes)
    meta = iio.immeta(io.BytesIO(video_bytes), extension=".mp4", plugin="FFMPEG")
    fps = meta.get("fps", 24.0)
    return frames, fps


def first_frame_png(video_bytes: bytes) -> bytes:
    """Premiere image d'une video, encodee PNG (ce que
    `generate_image_description` attend)."""
    frames = read_frames(video_bytes)
    buf = io.BytesIO()
    Image.fromarray(frames[0]).save(buf, format="PNG")
    return buf.getvalue()
