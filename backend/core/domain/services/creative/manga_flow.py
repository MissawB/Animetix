import re
from io import BytesIO

from PIL import Image

from ....ports.inference_port import InferencePort
from ...entities.exceptions import InferenceError
from ..prompt_manager import PromptManager
from .bubble_cleaner import clear_bubbles, rewrite_bubbles

NEWLINE = chr(10)
_NUMBERED = re.compile(r"^\s*(\d+)\s*[.):-]\s*(.+?)\s*$")


def _joined_if_spelled_out(text: str) -> str:
    """Le tokenizer par caractère de manga-ocr rend « k i m e d » ou « お 前 »
    espacés ; la bibliothèque d'origine retire toute espace (le japonais n'en
    a pas). Ici on ne recolle que si le texte n'est qu'une suite de caractères
    isolés, pour laisser leurs espaces à d'éventuels mots latins entiers."""
    tokens = text.split()
    if len(tokens) >= 2 and all(len(t) == 1 for t in tokens):
        return "".join(tokens)
    return text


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
        # Le moteur d'abord, l'image ensuite : un brain injoignable doit se
        # dire « indisponible » (503) même si l'image envoyée est illisible.
        found = self.inference_engine.detect_objects(image_data, [self.BUBBLE_QUERY])
        if not found:
            return []
        with Image.open(BytesIO(image_data)) as img:
            w, h = img.size
        page = float(w * h) or 1.0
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
    ) -> bytes | None:
        """Traduit les bulles : détection, OCR par bulle, une traduction, réécriture.

        Avant le 2026-09-19 : OCR de la page entière (sans mise en page), puis
        inpainting FLUX avec la PAGE ENTIÈRE pour boîte — la planche repeinte,
        déformée en 1024×1024, et le texte traduit centré dessus. Maintenant :
        OwlV2 trouve les bulles, manga-ocr lit chaque bulle (il est fait pour
        une zone de texte), le 27B traduit toutes les bulles en un appel (lignes
        numérotées ; un appel par bulle si la réponse ne se laisse pas lire),
        et chaque bulle est blanchie puis réécrite (`bubble_cleaner`), sans
        diffusion. `None` = aucune bulle lisible : la vue le dit, sans débit.
        """
        readable = self._read_bubbles(image_data)
        if not readable:
            return None
        translations = self._translate_texts([t for _, t in readable], target_lang)
        return rewrite_bubbles(
            image_data,
            [(box, tr) for (box, _), tr in zip(readable, translations, strict=True)],
        )

    def read_page(self, image_data: bytes, target_lang: str = "French") -> str | None:
        """Le texte des bulles, traduit, dans l'ordre de lecture d'un manga
        (haut → bas, droite → gauche) — pour le doublage. `None` = rien de lisible."""
        readable = self._read_bubbles(image_data)
        if not readable:
            return None
        ordered = sorted(readable, key=lambda item: (item[0][1] // 40, -item[0][0]))
        translations = self._translate_texts([t for _, t in ordered], target_lang)
        return NEWLINE.join(t for t in translations if t) or None

    def _read_bubbles(self, image_data: bytes) -> list[tuple[list[int], str]]:
        """Chaque bulle détectée avec son texte lu (OCR par bulle)."""
        boxes = self.detect_speech_bubbles(image_data)
        if not boxes:
            return []
        with Image.open(BytesIO(image_data)) as img:
            page = img.convert("RGB")
            readable: list[tuple[list[int], str]] = []
            for box in boxes:
                buf = BytesIO()
                page.crop(tuple(box)).save(buf, format="PNG")
                ocr = self.inference_engine.process_manga_page(buf.getvalue()) or {}
                if ocr.get("status") == "error":
                    # Le composant OCR du brain avale ses exceptions et rend un
                    # texte vide avec `status: error` (prod, 2026-09-19 :
                    # « Unrecognized model in /mnt/models/manga-ocr » lu comme
                    # « rien à traduire », 422 pour une panne).
                    raise InferenceError(
                        f"OCR indisponible : {ocr.get('message') or 'échec du moteur'}"
                    )
                text = _joined_if_spelled_out((ocr.get("text") or "").strip())
                if text:
                    readable.append((box, text))
        return readable

    def _translate_texts(self, texts: list[str], target_lang: str) -> list[str]:
        """Toutes les bulles en un appel, lignes numérotées ; repli par bulle."""
        if len(texts) == 1:
            return [self._translate_one(texts[0], target_lang)]
        numbered = "\n".join(f"{i + 1}. {t}" for i, t in enumerate(texts))
        prompt, system_prompt = self.prompt_manager.get_prompt(
            "manga_translation", target_lang=target_lang, original_text=numbered
        )
        prompt += (
            "\nRéponds avec exactement le même nombre de lignes, numérotées de la "
            "même façon, une traduction par ligne, rien d'autre."
        )
        answer = str(self.llm_service.generate(prompt, system_prompt=system_prompt))
        parsed: dict[int, str] = {}
        for line in answer.splitlines():
            m = _NUMBERED.match(line)
            if m:
                parsed[int(m.group(1))] = m.group(2).strip()
        if all(i + 1 in parsed and parsed[i + 1] for i in range(len(texts))):
            return [parsed[i + 1] for i in range(len(texts))]
        return [self._translate_one(t, target_lang) for t in texts]

    def _translate_one(self, text: str, target_lang: str) -> str:
        prompt, system_prompt = self.prompt_manager.get_prompt(
            "manga_translation", target_lang=target_lang, original_text=text
        )
        return str(
            self.llm_service.generate(prompt, system_prompt=system_prompt)
        ).strip()
