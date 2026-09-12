"""Les filtres hardcore : reproductibles, lisibles (règles de composition),
bornés en taille. PIL seul, aucune I/O."""

import io
import random

import pytest
from core.domain.services import sketchix_filters as sf
from PIL import Image


def _photo(w=640, h=480) -> bytes:
    img = Image.new("RGB", (w, h))
    px = img.load()
    for x in range(w):
        for y in range(h):
            px[x, y] = (x * 255 // w, y * 255 // h, (x + y) % 256)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=90)
    return buf.getvalue()


def test_choose_filters_is_deterministic_and_respects_rules():
    for seed in ("ABC:1", "ABC:2", "XYZ:5", "QQQ:3", "AAA:9", "BBB:7"):
        chosen = sf.choose_filters(seed)
        assert chosen == sf.choose_filters(seed)
        assert 2 <= len(chosen) <= 3 and len(set(chosen)) == len(chosen)
        assert set(chosen) <= set(sf.FILTERS)
        assert not ({"edges", "pixelate"} <= set(chosen))
        assert set(chosen) & sf.SILHOUETTE


@pytest.mark.parametrize("name", sf.FILTERS)
def test_each_filter_keeps_size_and_mode(name):
    img = Image.open(io.BytesIO(_photo(300, 200))).convert("RGB")
    out = sf.apply_filter(img, name, random.Random(1))
    assert out.size == (300, 200) and out.mode == "RGB"


def test_apply_hardcore_bounds_output_and_lists_filters():
    res = sf.apply_hardcore(_photo(1600, 1200), seed="ABC:1")
    assert res.mime == "image/jpeg"
    assert len(res.image_bytes) <= sf.MAX_BYTES
    out = Image.open(io.BytesIO(res.image_bytes))
    assert max(out.size) <= sf.MAX_SIDE
    assert res.filters == sf.choose_filters("ABC:1")


def test_apply_hardcore_changes_pixels():
    src = _photo(400, 300)
    res = sf.apply_hardcore(src, seed="ABC:1")
    a = Image.open(io.BytesIO(src)).convert("RGB").resize((64, 48))
    b = Image.open(io.BytesIO(res.image_bytes)).convert("RGB").resize((64, 48))
    diff = sum(
        abs(p - q)
        for pa, pb in zip(a.getdata(), b.getdata(), strict=True)
        for p, q in zip(pa, pb, strict=True)
    )
    assert diff > 64 * 48 * 3 * 10


def test_to_data_url_prefix():
    res = sf.apply_hardcore(_photo(), seed="ABC:1")
    assert sf.to_data_url(res).startswith("data:image/jpeg;base64,")


def test_apply_hardcore_rejects_garbage():
    with pytest.raises(ValueError):
        sf.apply_hardcore(b"not an image", seed="ABC:1")
