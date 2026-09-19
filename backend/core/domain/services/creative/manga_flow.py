from io import BytesIO

from PIL import Image

from ....ports.inference_port import InferencePort
from ..prompt_manager import PromptManager
from .bubble_cleaner import clear_bubbles


def _iou(a: list[int], b: list[int]) -> float:
    ix = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union else 0.0


class MangaFlowService:
    """
    Manga-OCR & Translation : Pipeline intelligent pour les planches de manga.
    """

    def __init__(
        self,
        inference_engine: InferencePort,
        llm_service,
        prompt_manager: PromptManager,
    ):
        self.inference_engine = inference_engine
        self.llm_service = llm_service
        self.prompt_manager = prompt_manager

    def clean_manga_page(self, image_data: bytes) -> bytes | None:
        """Efface le texte des bulles : détection des bulles, puis blanchiment.

        Le détecteur est OwlV2 (`detect_objects`, vocabulaire ouvert) avec la
        requête « speech bubble » — mesuré le 2026-09-19 sur deux planches
        réelles : les deux bulles de l'une trouvées à 0,19 et 0,16, la bulle de
        l'autre à 0,06, aucune fausse boîte avec ce libellé (« dialogue
        bubble », lui, bruite). L'OCR du brain (manga-ocr) lit le texte mais
        ne rend AUCUNE mise en page (`layout: []` depuis le 2026-09-12) : s'y
        fier faisait répondre « aucune bulle » sur toute planche.

        Rend ``None`` quand aucune bulle n'est reconnue : la vue le dit et ne
        débite pas. Avant le 2026-09-18 la vue appelait l'inpainting avec une
        liste VIDE — masque noir, FLUX repeignait « rien », et rendait l'image
        ré-encodée en pire, facturée 20 Bx (mesuré en prod).
        """
        boxes = self.detect_speech_bubbles(image_data)
        if not boxes:
            return None
        # Blanchir, pas repeindre : l'inpainting FLUX rendait la page en
        # 1024×1024 et inventait du texte dans les bulles (prod, 2026-09-19),
        # après 9 min de chargement. Voir `bubble_cleaner`.
        return clear_bubbles(image_data, boxes)

    BUBBLE_QUERY = "speech bubble"
    BUBBLE_MIN_SCORE = 0.05  # le seuil du détecteur lui-même
    BUBBLE_MAX_PAGE_FRACTION = 0.5  # une « bulle » qui couvre la page n'en est pas une
    BUBBLE_MIN_PAGE_FRACTION = 0.0005  # ni un point de trame

    def detect_speech_bubbles(self, image_data: bytes) -> list[list[int]]:
        """Boîtes `[x1, y1, x2, y2]` des bulles, filtrées et dédoublonnées."""
        with Image.open(BytesIO(image_data)) as img:
            w, h = img.size
        page = float(w * h) or 1.0
        found = self.inference_engine.detect_objects(image_data, [self.BUBBLE_QUERY])
        kept: list[list[int]] = []
        for obj in sorted(found or [], key=lambda o: -float(o.get("score", 0))):
            if float(obj.get("score", 0)) < self.BUBBLE_MIN_SCORE:
                continue
            raw = obj.get("box") or obj.get("bbox")
            if not raw or len(raw) != 4:
                continue
            x1, y1, x2, y2 = (int(round(float(v))) for v in raw)
            x1, x2 = max(0, min(x1, x2)), min(w, max(x1, x2))
            y1, y2 = max(0, min(y1, y2)), min(h, max(y1, y2))
            area = (x2 - x1) * (y2 - y1)
            if area <= 0:
                continue
            frac = area / page
            if (
                frac > self.BUBBLE_MAX_PAGE_FRACTION
                or frac < self.BUBBLE_MIN_PAGE_FRACTION
            ):
                continue
            box = [x1, y1, x2, y2]
            if any(_iou(box, other) > 0.5 for other in kept):
                continue  # la même bulle sous un autre score
            kept.append(box)
        return kept

    def translate_manga_page(
        self, image_data: bytes, target_lang: str = "French"
    ) -> str:
        # 1. OCR SOTA
        ocr_res = self.inference_engine.process_manga_page(image_data)

        layout = ocr_res.get("layout", [])
        full_text = ocr_res.get("text", "")

        # If no layout detected but we have text, use the whole image as a single bubble (fallback)
        if not layout and full_text:
            prompt, system_prompt = self.prompt_manager.get_prompt(
                "manga_translation", target_lang=target_lang, original_text=full_text
            )
            translated_text = self.llm_service.generate(
                prompt, system_prompt=system_prompt
            )

            with Image.open(BytesIO(image_data)) as img:
                width, height = img.size

            return self.inference_engine.inpaint_text_bubbles(
                image_data, [{"text": translated_text, "bbox": [0, 0, width, height]}]
            )

        # If no layout and no text detected, fallback to empty inpainting (original image)
        if not layout:
            return self.inference_engine.inpaint_text_bubbles(image_data, [])

        translated_bubbles = []

        # 2. Translation & Inpainting
        for bubble in layout:
            original_text = bubble.get("text", "")
            bbox = bubble.get("bbox")

            if not original_text or not bbox:
                continue

            prompt, system_prompt = self.prompt_manager.get_prompt(
                "manga_translation",
                target_lang=target_lang,
                original_text=original_text,
            )

            translated_text = self.llm_service.generate(
                prompt, system_prompt=system_prompt
            )

            translated_bubbles.append({"text": translated_text, "bbox": bbox})

        return self.inference_engine.inpaint_text_bubbles(
            image_data, translated_bubbles
        )
