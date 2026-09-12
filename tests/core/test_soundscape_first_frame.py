"""`SoundscapeGenerationService` envoyait 10 Ko de MP4 brut a
`generate_image_description`, qui attend une image : mesure sur la sonde
locale `cannot identify image file <_io.BytesIO>`. Le service doit extraire
reellement la premiere image de la video et l'encoder en PNG avant l'appel.
"""

import io
from unittest.mock import MagicMock

from core.domain.services.creative.soundscape import SoundscapeGenerationService
from PIL import Image

from scripts.probe.labs_fixtures import tiny_mp4


def _mp4() -> bytes:
    """`imageio-ffmpeg` est desormais une dependance declaree (requirements*.in) :
    son absence doit faire echouer le test, pas le sauter en silence."""
    data = tiny_mp4()
    assert data is not None, "imageio-ffmpeg manque (voir requirements*.in)"
    return data


def test_generate_soundscape_describes_a_real_image_not_raw_video_bytes():
    video_bytes = _mp4()

    inference_engine = MagicMock()
    inference_engine.localize_video_actions.return_value = []
    inference_engine.generate_soundscape.return_value = "data:audio/wav;base64,"

    prompt_manager = MagicMock()
    prompt_manager.get_prompt.return_value = ("prompt", None)

    service = SoundscapeGenerationService(
        inference_engine=inference_engine,
        video_service=MagicMock(),
        prompt_manager=prompt_manager,
    )

    service.generate_soundscape_for_video(video_bytes)

    (image_arg,), _ = inference_engine.generate_image_description.call_args
    # Doit etre une image decodable par PIL, pas un fragment de conteneur MP4.
    Image.open(io.BytesIO(image_arg))
