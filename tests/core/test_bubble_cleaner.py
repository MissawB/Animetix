"""Blanchir l'intérieur d'une bulle depuis sa boîte, sans diffusion.

Prod, 2026-09-19 : l'inpainting FLUX rendait la page en 1024×1024 et inventait
du texte dans les bulles. Ici, une bulle synthétique sur fond gris — contour
noir, lettres noires — doit ressortir blanche à l'intérieur, contour et fond
intacts, et la page garder sa taille au pixel près hors de la boîte.
"""

from io import BytesIO

from core.domain.services.creative.bubble_cleaner import bubble_mask, clear_bubbles
from PIL import Image, ImageDraw


def _page():
    img = Image.new("RGB", (300, 200), (90, 90, 90))  # un fond de case, gris
    d = ImageDraw.Draw(img)
    d.ellipse((60, 40, 220, 160), fill="white", outline="black", width=4)  # la bulle
    d.rectangle((110, 90, 170, 110), fill="black")  # « le texte »
    d.rectangle((250, 20, 290, 60), fill="black")  # un détail hors bulle
    buf = BytesIO()
    img.save(buf, format="PNG")
    return img, buf.getvalue()


def test_the_text_goes_white_and_the_outline_and_page_stay():
    original, data = _page()
    out = Image.open(BytesIO(clear_bubbles(data, [[50, 30, 230, 170]]))).convert("RGB")

    assert out.size == original.size
    assert out.getpixel((140, 100)) == (255, 255, 255)  # les lettres : blanchies
    assert out.getpixel((80, 100)) == (255, 255, 255)  # l'intérieur : blanc
    assert out.getpixel((60, 100)) == (0, 0, 0)  # le contour gauche : intact
    assert out.getpixel((10, 10)) == (90, 90, 90)  # hors boîte : intact
    assert out.getpixel((270, 40)) == (0, 0, 0)  # le détail hors bulle : intact
    assert out.getpixel((55, 35)) == (90, 90, 90)  # dans la boîte, hors bulle : intact


def test_a_box_without_paper_yields_no_mask():
    crop = Image.new("RGB", (40, 40), (30, 30, 30))
    assert bubble_mask(crop) is None


def test_a_box_of_plain_paper_is_left_as_is():
    _, data = _page()
    out = Image.open(BytesIO(clear_bubbles(data, [[0, 0, 1, 1]]))).convert("RGB")
    assert out.getpixel((0, 0)) == (90, 90, 90)
