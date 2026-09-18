from io import BytesIO

from PIL import Image

from ....ports.inference_port import InferencePort
from ..prompt_manager import PromptManager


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

    def clean_manga_page(self, image_data: bytes) -> str | None:
        """Efface le texte des bulles : OCR d'abord, inpainting des boîtes ensuite.

        Rend ``None`` quand l'OCR ne reconnaît aucune bulle : la vue le dit et
        ne débite pas. Avant le 2026-09-18 la vue appelait l'inpainting avec
        une liste VIDE — masque noir, FLUX repeignait « rien », et rendait
        l'image ré-encodée en pire, facturée 20 Bx (mesuré en prod).
        """
        ocr_res = self.inference_engine.process_manga_page(image_data)
        boxes = [
            {"text": "", "bbox": bubble["bbox"]}
            for bubble in ocr_res.get("layout", [])
            if bubble.get("bbox")
        ]
        if not boxes:
            return None
        return self.inference_engine.inpaint_text_bubbles(image_data, boxes)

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
