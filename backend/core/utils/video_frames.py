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
import itertools

import imageio.v3 as iio
import numpy as np
from PIL import Image


def read_frames(video_bytes: bytes) -> list[np.ndarray]:
    """Toutes les images d'une video, en tableaux numpy (H, W, 3).

    Charge la video entiere en RAM : reserve aux appelants qui ont
    vraiment besoin de toutes les images. Une minute de 1080p pese ~9 Go
    -- `read_video(max_frames=...)` et `first_frame_png` s'en passent
    volontairement (I3 de la revue finale)."""
    frames = iio.imread(io.BytesIO(video_bytes), extension=".mp4", plugin="FFMPEG")
    return list(frames)


def read_video(
    video_bytes: bytes, max_frames: int = 8
) -> tuple[list[np.ndarray], float]:
    """Les `max_frames` premieres images et le fps reel d'une video
    (verifie sur ce poste : `immeta` fonctionne avec le plugin FFMPEG sur
    un `BytesIO`). `imiter` decode a la demande, sans charger tout le
    conteneur -- seul `transform_video_to_anime` appelle cette fonction et
    n'a besoin que de 8 images."""
    frame_iter = iio.imiter(io.BytesIO(video_bytes), extension=".mp4", plugin="FFMPEG")
    frames = list(itertools.islice(frame_iter, max_frames))
    meta = iio.immeta(io.BytesIO(video_bytes), extension=".mp4", plugin="FFMPEG")
    fps = meta.get("fps", 24.0)
    return frames, fps


def first_frame_png(video_bytes: bytes) -> bytes:
    """Premiere image d'une video, encodee PNG (ce que
    `generate_image_description` attend). Decode uniquement la frame 0 --
    ne passe jamais par `read_frames` (I3 : un upload d'une minute en
    1080p ferait ~9 Go sur une instance web a 4 Gio)."""
    frame = iio.imread(
        io.BytesIO(video_bytes), index=0, extension=".mp4", plugin="FFMPEG"
    )
    buf = io.BytesIO()
    Image.fromarray(frame).save(buf, format="PNG")
    return buf.getvalue()
