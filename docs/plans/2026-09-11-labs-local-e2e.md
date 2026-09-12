# Labos : preuve locale de bout en bout — plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Prouver sur le poste (RTX 4060, 8 Go) que chaque lab des groupes A, B, C fonctionne de bout en bout — ou annonce honnêtement son indisponibilité — au moyen d'une sonde HTTP rejouable dont le rapport devient la vérité du README.

**Architecture:** La pile locale existe (Django + `UnifiedInferenceAdapter` en processus + Ollama). On y ajoute (1) `release_models()` pour libérer la VRAM entre deux capacités lourdes, (2) la capacité `translate_manga_page` manquante sur le moteur, (3) une sonde `scripts/probe/labs_e2e.py` qui frappe le vrai serveur avec de vraies pièces jointes et écrit un rapport, (4) un endpoint `labs/availability/` statique lu par le hub et les pages lourdes. Les défauts révélés par la première passe sont triés par une règle fixe et corrigés un par commit.

**Tech Stack:** Django/DRF, `dependency_injector`, `transformers`/`diffusers`/`coqui-tts` (poste), Ollama, `requests`, PIL, pytest (backend), vitest (front), `nvidia-smi`.

**Spec:** `docs/specs/2026-09-11-labs-local-e2e-design.md`

## Global Constraints

- Cible = le poste. **Aucun déploiement, aucun réveil du L4, aucune CI.** Rien n'est poussé.
- **Rien n'est retiré** : un lab qui ne peut pas être servi passe en `UNAVAILABLE` (503 + message + drapeau), jamais supprimé.
- TDD : chaque test est vu **rouge** avant le code qu'il couvre. Un test de contrat vérifie **URL et champ** ; un correctif qui touche la facturation a un test de **solde** (`Profile.wallet_balance`), pas un `deduct_berrix` patché.
- Convention de facturation : `ensure_berrix` AVANT (lecture seule), `deduct_berrix` APRÈS le travail, hors du `try` (garde `tests/api/test_billing_order_guard.py`).
- Toute vue de `api/labs/` qui facture déclare `throttle_scope = "gpu"` + `throttle_classes = [ScopedRateThrottle]` (garde `tests/api/test_throttles.py`).
- Commits en ASCII pur dans le sujet (hooks), `git -c core.autocrlf=false commit`, un commit par tâche, message qui dit **pourquoi**.
- Backend : `ruff check --fix`, `black`, puis `cd backend && mypy .` (tout l'arbre) avant chaque commit. Outils depuis `.venv-tools/Scripts/` du checkout principal ; pytest depuis `.venv/Scripts/python.exe` du checkout principal.
- Front : `npx eslint`, `npx tsc --noEmit -p tsconfig.json`, `npx vitest run --project unit` depuis `frontend/` (jonction `node_modules` vers le checkout principal ; **la retirer via `[System.IO.Directory]::Delete(path, $false)` AVANT tout `git worktree remove`**).
- Fichiers non-ASCII : écrire via l'outil Edit/Write ou Python `encoding="utf-8"`, jamais via PowerShell `>`.
- Le rapport ne dit `OK` que si la chaîne fonctionne **et** que la réponse porte le champ que la page lit. La qualité des modèles de substitution n'est pas évaluée.

---

## Structure des fichiers

| fichier | responsabilité |
|---|---|
| `backend/adapters/inference/lazy_load_mixin.py` (modifier) | `_lazy_load` enregistre les attributs chargés ; `release_models()` les libère |
| `backend/adapters/inference/unified_inference_adapter.py` (modifier) | hérite de `LazyLoadMixin` (déjà via mixins ?) — expose `release_models()` couvrant aussi les attributs chargés hors `_lazy_load` ; ajoute `translate_manga_page` |
| `backend/adapters/inference/fallback_adapter.py` (modifier) | `release_models()` délègue à chaque adaptateur |
| `backend/api/animetix/api/labs/admin_tools.py` (créer) | `ReleaseModelsView` (`IsAdminUser`) |
| `backend/api/animetix/api/labs/availability.py` (créer) | `LAB_REQUIREMENTS`, `LabsAvailabilityView` |
| `backend/api/animetix/api/labs/__init__.py` (modifier) | exporte les deux nouveaux modules |
| `backend/api/animetix/urls/domains/ai_ml_urls.py` (modifier) | `labs/admin/release-models/`, `labs/availability/` |
| `scripts/probe/labs_e2e.py` (créer) | la sonde : table, `--dry-run`, mesure live, rapport |
| `scripts/probe/labs_fixtures.py` (créer) | génération déterministe des pièces jointes |
| `scripts/probe/fixtures/` (créer) | pièces jointes générées (PNG, WAV ; MP4 à la volée) |
| `tests/adapters/test_release_models.py` (créer) | libération, idempotence, délégation |
| `tests/adapters/test_unified_manga_translate.py` (créer) | composition OCR → LLM → inpaint |
| `tests/api/labs/test_admin_release_models.py` (créer) | 403 / 200 |
| `tests/api/labs/test_availability.py` (créer) | drapeaux, garde de déclaration |
| `tests/scripts/test_labs_e2e_dry_run.py` (créer) | la table résout, les fixtures existent |
| `frontend/src/features/labs/hooks/useLabsAvailability.ts` (créer) | hook + clé de cache unique |
| `frontend/src/pages/labs/LabHubPage.tsx` (modifier) | badge « Indisponible » |
| pages lourdes (modifier) | état honnête au lieu du formulaire |
| `docs/analysis/2026-09-11-labs-local-e2e.md` (créer) | le rapport |
| `README.md` (modifier) | section labos réécrite depuis le rapport |

---

### Task 1 : `release_models()` sur le moteur et le fallback

**Files:**
- Modify: `backend/adapters/inference/lazy_load_mixin.py`
- Modify: `backend/adapters/inference/unified_inference_adapter.py`
- Modify: `backend/adapters/inference/fallback_adapter.py`
- Test: `tests/adapters/test_release_models.py`

**Interfaces:**
- Produces: `LazyLoadMixin._lazy_loaded: set[str]` ; `LazyLoadMixin.release_models() -> list[str]` (noms des attributs libérés) ; `UnifiedInferenceAdapter.MODEL_ATTRS: tuple[str, ...]` ; `UnifiedInferenceAdapter.release_models() -> list[str]` ; `FallbackInferenceAdapter.release_models() -> dict[str, list[str]]` (nom de classe d'adaptateur → attributs libérés).

- [ ] **Step 1 : Écrire les tests rouges**

```python
# tests/adapters/test_release_models.py
"""Libérer la VRAM entre deux capacités lourdes.

Sur un GPU de 8 Go, XTTS, AudioLDM, Stable Diffusion et un VLM ne cohabitent
pas : la sonde locale doit pouvoir décharger un mixin avant d'en charger un
autre. Les mixins chargent leurs modèles dans des attributs (`_tts_model`,
`pipe`, `_vlm_model`…), parfois via `_lazy_load`, parfois directement.
`release_models()` doit couvrir les deux.
"""
from unittest.mock import MagicMock

from adapters.inference.fallback_adapter import FallbackInferenceAdapter
from adapters.inference.lazy_load_mixin import LazyLoadMixin
from adapters.inference.unified_inference_adapter import UnifiedInferenceAdapter


class _Loader(LazyLoadMixin):
    def __init__(self):
        self._thing = None

    def load(self):
        self._lazy_load("_thing", self._build, label="thing")

    def _build(self):
        self._thing = object()


def test_lazy_load_records_what_it_loaded_and_release_frees_it():
    loader = _Loader()
    loader.load()
    assert loader._thing is not None
    assert "_thing" in loader._lazy_loaded

    freed = loader.release_models()

    assert freed == ["_thing"]
    assert loader._thing is None
    assert loader.release_models() == []  # idempotent


def test_unified_release_covers_attributes_loaded_outside_lazy_load(monkeypatch):
    monkeypatch.setenv("LLM_API_URL", "http://localhost:11434/v1")
    engine = UnifiedInferenceAdapter(api_base="http://localhost:11434/v1", model_name="x")
    engine._tts_model = MagicMock()      # chargé directement par AudioMixin
    engine._vlm_model = MagicMock()      # chargé directement par VlmMixin
    engine.pipe = MagicMock()            # ImageGenMixin

    freed = engine.release_models()

    assert set(freed) == {"_tts_model", "_vlm_model", "pipe"}
    assert engine._tts_model is None and engine._vlm_model is None and engine.pipe is None


def test_fallback_delegates_release_to_every_adapter_that_can():
    a = MagicMock(spec=["release_models"])
    a.release_models.return_value = ["_tts_model"]
    a.__class__.__name__ = "A"
    b = MagicMock(spec=[])  # pas de release_models : ignoré, pas d'erreur
    fallback = FallbackInferenceAdapter(adapters=[a, b])

    assert fallback.release_models() == {"A": ["_tts_model"]}
```

- [ ] **Step 2 : Vérifier qu'ils échouent**

Run: `python -m pytest tests/adapters/test_release_models.py -q -p no:cacheprovider`
Expected: 3 failed — `AttributeError: ... has no attribute 'release_models'` / `'_lazy_loaded'`.

- [ ] **Step 3 : Implémenter**

`lazy_load_mixin.py` — ajouter après la classe existante (dans la classe) :

```python
    _lazy_loaded: set  # attributs chargés par _lazy_load, à libérer par release_models

    def _remember_loaded(self, attr: str) -> None:
        if not hasattr(self, "_lazy_loaded"):
            self._lazy_loaded = set()
        self._lazy_loaded.add(attr)

    def release_models(self) -> list:
        """Remet à None chaque attribut chargé par `_lazy_load`, libère le cache
        CUDA, et rend la liste des attributs libérés (vide si rien n'était chargé).
        Idempotent."""
        freed = []
        for attr in sorted(getattr(self, "_lazy_loaded", set())):
            if getattr(self, attr, None) is not None:
                setattr(self, attr, None)
                freed.append(attr)
        _empty_cuda_cache()
        return freed
```

Dans `_lazy_load`, juste après `loader()` (succès) : `self._remember_loaded(attr)`.

Fonction module :

```python
def _empty_cuda_cache() -> None:
    import gc

    gc.collect()
    try:
        import torch

        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    except Exception:  # torch absent ou sans CUDA : rien à libérer
        pass
```

`unified_inference_adapter.py` — dans la classe :

```python
    # Attributs de modèles chargés DIRECTEMENT par les mixins (hors _lazy_load).
    # Un mixin qui ajoute un modèle sans passer par _lazy_load doit l'ajouter ici.
    MODEL_ATTRS = (
        "_tts_model", "_audioldm_pipeline", "_stt_model", "_stt_processor",
        "pipe", "_img2img_pipe", "_inpaint_pipe", "_depth_pipeline",
        "_vlm_model", "_vlm_processor", "_video_vlm", "_video_processor",
    )

    def release_models(self) -> list:
        freed = list(LazyLoadMixin.release_models(self)) if isinstance(self, LazyLoadMixin) else []
        for attr in self.MODEL_ATTRS:
            if getattr(self, attr, None) is not None:
                setattr(self, attr, None)
                freed.append(attr)
        ocr = getattr(self, "_manga_ocr", None)
        if ocr is not None and getattr(ocr, "_pipeline", None) is not None:
            ocr._pipeline = None
            freed.append("_manga_ocr._pipeline")
        _empty_cuda_cache()
        return sorted(set(freed))
```

(importer `LazyLoadMixin, _empty_cuda_cache` depuis `lazy_load_mixin`).

`fallback_adapter.py` :

```python
    def release_models(self) -> dict:
        """Libère les modèles de chaque adaptateur qui sait le faire."""
        freed = {}
        for adapter in self.adapters:
            release = getattr(adapter, "release_models", None)
            if callable(release):
                freed[type(adapter).__name__] = release()
        return freed
```

- [ ] **Step 4 : Vérifier qu'ils passent, puis les tests voisins**

Run: `python -m pytest tests/adapters/test_release_models.py tests/adapters/test_unified_inference_adapter.py tests/adapters/test_fallback_adapter.py -q -p no:cacheprovider`
Expected: tous verts.

- [ ] **Step 5 : Lint, mypy, commit**

```bash
ruff check --fix backend/adapters/inference/lazy_load_mixin.py backend/adapters/inference/unified_inference_adapter.py backend/adapters/inference/fallback_adapter.py tests/adapters/test_release_models.py
black <mêmes fichiers>
cd backend && mypy . && cd ..
git add <mêmes fichiers>
git -c core.autocrlf=false commit -m "feat(inference): release_models() libere la VRAM entre deux capacites lourdes

Sur 8 Go, XTTS, AudioLDM, SD et un VLM ne cohabitent pas. Les mixins
chargent leurs modeles tantot via _lazy_load (enregistre desormais
l attribut), tantot directement (liste MODEL_ATTRS). Le fallback delegue.

Co-Authored-By: Claude Opus 5 (1M context) <noreply@anthropic.com>"
```

---

### Task 2 : endpoint admin `labs/admin/release-models/`

**Files:**
- Create: `backend/api/animetix/api/labs/admin_tools.py`
- Modify: `backend/api/animetix/api/labs/__init__.py` (ajouter `from .admin_tools import *  # noqa: F401, F403`)
- Modify: `backend/api/animetix/urls/domains/ai_ml_urls.py`
- Test: `tests/api/labs/test_admin_release_models.py`

**Interfaces:**
- Consumes: `FallbackInferenceAdapter.release_models() -> dict[str, list[str]]` (Task 1) via `Container.inference.inference_engine`.
- Produces: `POST /api/v1/labs/admin/release-models/` → `200 {"released": {<Adapter>: [attrs]}, "vram_free_mb": int|null}` ; `403` pour un non-admin ; nom d'URL `api_labs_admin_release_models`.

- [ ] **Step 1 : Tests rouges**

```python
# tests/api/labs/test_admin_release_models.py
"""Décharger les modèles à la demande : réservé aux admins, rend ce qui a été libéré."""
from unittest.mock import MagicMock

import pytest
from animetix.containers import get_container
from django.contrib.auth.models import User
from django.urls import reverse
from rest_framework.test import APIClient


@pytest.fixture
def engine():
    mock = MagicMock()
    mock.release_models.return_value = {"UnifiedInferenceAdapter": ["_tts_model"]}
    container = get_container()
    container.inference.inference_engine.override(mock)
    yield mock
    container.inference.inference_engine.reset_last_overriding()


@pytest.mark.django_db
def test_a_regular_user_is_refused(engine):
    client = APIClient()
    client.force_authenticate(User.objects.create_user("u", password="pw"))
    assert client.post(reverse("api_labs_admin_release_models")).status_code == 403
    engine.release_models.assert_not_called()


@pytest.mark.django_db
def test_an_admin_releases_and_sees_what_was_freed(engine):
    client = APIClient()
    client.force_authenticate(User.objects.create_superuser("root", "r@x", "pw"))
    response = client.post(reverse("api_labs_admin_release_models"))
    assert response.status_code == 200
    assert response.data["released"] == {"UnifiedInferenceAdapter": ["_tts_model"]}
    assert "vram_free_mb" in response.data
```

- [ ] **Step 2 : Vérifier rouge** — `NoReverseMatch: api_labs_admin_release_models`.

- [ ] **Step 3 : Implémenter**

```python
# backend/api/animetix/api/labs/admin_tools.py
"""Outils d'exploitation des labos, réservés aux admins."""
from dependency_injector.wiring import Provide, inject
from rest_framework import permissions
from rest_framework.response import Response
from rest_framework.views import APIView

from ...containers import Container


def _vram_free_mb():
    try:
        import torch

        if not torch.cuda.is_available():
            return None
        free, _total = torch.cuda.mem_get_info()
        return int(free / (1024 * 1024))
    except Exception:
        return None


class ReleaseModelsView(APIView):
    """Décharge les modèles chargés par les mixins d'inférence.

    Sur un GPU de 8 Go (poste de dev) les capacités lourdes ne cohabitent pas ;
    la sonde `scripts/probe/labs_e2e.py` appelle cet endpoint entre deux labs.
    Utile aussi sur le L4 sous pression mémoire. Admin seulement : décharger
    un modèle coûte son rechargement au prochain appel de tout le monde.
    """

    permission_classes = [permissions.IsAdminUser]

    @inject
    def __init__(self, inference_engine=Provide[Container.inference.inference_engine], **kwargs):
        super().__init__(**kwargs)
        self.inference_engine = inference_engine

    def post(self, request):
        released = self.inference_engine.release_models()
        return Response({"released": released, "vram_free_mb": _vram_free_mb()})
```

`ai_ml_urls.py`, à côté des routes `labs/` :

```python
    path(
        "labs/admin/release-models/",
        api_views.ReleaseModelsView.as_view(),
        name="api_labs_admin_release_models",
    ),
```

- [ ] **Step 4 : Vert** — les 2 tests, puis `tests/api/test_frontend_service_urls_resolve.py` (la garde d'URL) et `tests/api/test_throttles.py` (la vue ne facture pas : hors périmètre de la garde, doit rester vert).

- [ ] **Step 5 : Lint, mypy, commit** — `feat(labs): endpoint admin pour decharger les modeles entre deux capacites`.

---

### Task 3 : `translate_manga_page` sur le moteur (le trou du brain)

**Files:**
- Modify: `backend/adapters/inference/unified_inference_adapter.py`
- Test: `tests/adapters/test_unified_manga_translate.py`

**Interfaces:**
- Consumes: `self.process_manga_page(image_data) -> {"layout": [{"text", "bbox"}], "text": str}`, `self.generate(prompt, system_prompt=...) -> InferenceResponse` (attribut `.text`), `self.inpaint_text_bubbles(image_data, [{"text","bbox"}]) -> str` (base64).
- Produces: `UnifiedInferenceAdapter.translate_manga_page(image_data: bytes, target_lang: str = "Français") -> dict` = `{"image_url_or_b64": str, "bubbles": [{"original","translated","bbox"}]}` — la forme que `brain_service.translate_manga_page` renvoie telle quelle et que `BrainAPIAdapter.translate_manga_page` attend.

- [ ] **Step 1 : Test rouge**

```python
# tests/adapters/test_unified_manga_translate.py
"""Le serveur brain appelait `brain_engine.translate_manga_page`, qui n'existait
pas : 500 par construction sur /vision/manga/translate. Le moteur compose
désormais OCR -> LLM -> inpaint avec ses propres capacités."""
from types import SimpleNamespace
from unittest.mock import MagicMock

from adapters.inference.unified_inference_adapter import UnifiedInferenceAdapter


def _engine(monkeypatch):
    monkeypatch.setenv("LLM_API_URL", "http://localhost:11434/v1")
    e = UnifiedInferenceAdapter(api_base="http://localhost:11434/v1", model_name="x")
    e.process_manga_page = MagicMock(return_value={
        "layout": [{"text": "Hello", "bbox": [0, 0, 10, 10]}, {"text": "", "bbox": [1, 1, 2, 2]}],
        "text": "Hello",
    })
    e.generate = MagicMock(return_value=SimpleNamespace(text="Bonjour"))
    e.inpaint_text_bubbles = MagicMock(return_value="QkFTRTY0")
    return e


def test_translates_each_bubble_and_inpaints_the_result(monkeypatch):
    e = _engine(monkeypatch)

    result = e.translate_manga_page(b"png", target_lang="French")

    assert result["image_url_or_b64"] == "QkFTRTY0"
    assert result["bubbles"] == [{"original": "Hello", "translated": "Bonjour", "bbox": [0, 0, 10, 10]}]
    e.inpaint_text_bubbles.assert_called_once_with(b"png", [{"text": "Bonjour", "bbox": [0, 0, 10, 10]}])
    assert e.generate.call_count == 1  # la bulle vide n'est pas traduite


def test_a_page_without_text_is_returned_untouched(monkeypatch):
    e = _engine(monkeypatch)
    e.process_manga_page.return_value = {"layout": [], "text": ""}

    result = e.translate_manga_page(b"png")

    assert result["bubbles"] == []
    e.generate.assert_not_called()
    e.inpaint_text_bubbles.assert_called_once_with(b"png", [])
```

- [ ] **Step 2 : Rouge** — `AttributeError: 'UnifiedInferenceAdapter' object has no attribute 'translate_manga_page'`.

- [ ] **Step 3 : Implémenter** (dans `UnifiedInferenceAdapter`, après `process_manga_page`)

```python
    _MANGA_TRANSLATION_SYSTEM = (
        "You translate manga speech bubbles. Answer with the translation only, "
        "no quotes, no commentary, keep the tone and the length."
    )

    def translate_manga_page(self, image_data: bytes, target_lang: str = "Français") -> Dict[str, Any]:
        """OCR -> traduction bulle par bulle (LLM) -> réincrustation.

        Même composition que `MangaFlowService.translate_manga_page` côté web,
        portée ici pour que le serveur brain (`/vision/manga/translate`) ait
        enfin une méthode derrière son handler.
        """
        ocr = self.process_manga_page(image_data)
        layout = [b for b in ocr.get("layout", []) if b.get("text") and b.get("bbox")]
        bubbles, placements = [], []
        for bubble in layout:
            translated = self.generate(
                f"Translate into {target_lang}: {bubble['text']}",
                system_prompt=self._MANGA_TRANSLATION_SYSTEM,
            ).text.strip()
            bubbles.append({"original": bubble["text"], "translated": translated, "bbox": bubble["bbox"]})
            placements.append({"text": translated, "bbox": bubble["bbox"]})
        image_b64 = self.inpaint_text_bubbles(image_data, placements)
        return {"image_url_or_b64": image_b64, "bubbles": bubbles}
```

Vérifier la signature réelle de `self.generate` dans le fichier (nom du paramètre `system_prompt`) et l'attribut du retour (`.text`) avant d'écrire.

- [ ] **Step 4 : Vert** — les 2 tests + `tests/adapters/test_unified_inference_adapter.py` + `tests/adapters/test_fallback_capability_delegation.py` (le registre de capacités voit maintenant la méthode sur Unified : vérifier qu'aucun test n'épinglait son absence).

- [ ] **Step 5 : Lint, mypy, commit** — `fix(brain): le moteur a enfin translate_manga_page derriere le handler du brain`.

---

### Task 4 : pièces jointes déterministes

**Files:**
- Create: `scripts/probe/labs_fixtures.py`
- Create: `scripts/probe/fixtures/.gitkeep`
- Test: `tests/scripts/test_labs_fixtures.py`

**Interfaces:**
- Produces: `manga_page_png() -> bytes` (planche 512×768, fond blanc, deux bulles noires contour, texte « HELLO » / « RUN! » en police par défaut PIL, déterministe) ; `voice_like_wav(seconds: float = 3.0) -> bytes` (16 kHz mono PCM16, somme d'harmoniques 120 Hz modulée en amplitude, déterministe) ; `tiny_mp4() -> bytes | None` (1 s, 8 images 64×64, dégradé qui bouge ; `None` si `imageio_ffmpeg` absent) ; `ensure_fixtures(dir: Path) -> dict[str, Path | None]` écrit `manga_page.png`, `voice.wav`, `clip.mp4` (si possible) et rend les chemins.

- [ ] **Step 1 : Tests rouges**

```python
# tests/scripts/test_labs_fixtures.py
import io
import wave

from PIL import Image
from scripts.probe.labs_fixtures import ensure_fixtures, manga_page_png, voice_like_wav


def test_manga_page_is_a_deterministic_png():
    a, b = manga_page_png(), manga_page_png()
    assert a == b
    img = Image.open(io.BytesIO(a))
    assert img.size == (512, 768) and img.mode == "RGB"


def test_voice_wav_is_three_seconds_of_16khz_mono():
    with wave.open(io.BytesIO(voice_like_wav()), "rb") as w:
        assert w.getframerate() == 16000 and w.getnchannels() == 1
        assert abs(w.getnframes() / 16000 - 3.0) < 0.01


def test_ensure_fixtures_writes_files(tmp_path):
    paths = ensure_fixtures(tmp_path)
    assert paths["manga_page.png"].exists() and paths["voice.wav"].exists()
    assert "clip.mp4" in paths  # Path ou None selon imageio_ffmpeg
```

- [ ] **Step 2 : Rouge** — `ModuleNotFoundError: scripts.probe.labs_fixtures` (vérifier que `scripts/probe/__init__.py` existe ; le créer vide sinon, et `scripts/__init__.py` si absent — regarder comment `tests/scripts/` importe déjà `scripts.vault.generate_map`).

- [ ] **Step 3 : Implémenter**

```python
# scripts/probe/labs_fixtures.py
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
    d.rectangle([8, 8, 504, 760], outline="black", width=4)          # case
    for box, text in (((60, 80, 300, 200), "HELLO"), ((220, 420, 460, 540), "RUN!")):
        d.ellipse(box, fill="white", outline="black", width=3)        # bulle
        d.text((box[0] + 70, box[1] + 50), text, fill="black")
    out = io.BytesIO()
    img.save(out, format="PNG", optimize=False)
    return out.getvalue()


def voice_like_wav(seconds: float = 3.0, rate: int = 16000) -> bytes:
    n = int(seconds * rate)
    frames = bytearray()
    for i in range(n):
        t = i / rate
        env = 0.5 * (1 + math.sin(2 * math.pi * 3 * t))              # « syllabes »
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
        frames.append(np.stack([(x * 4 + f * 30) % 256, (y * 4) % 256, np.full_like(x, 128)], -1).astype("uint8"))
    try:
        return iio.imwrite("<bytes>", np.stack(frames), extension=".mp4", fps=8)
    except Exception:
        return None


def ensure_fixtures(directory: Path) -> dict[str, Path | None]:
    directory.mkdir(parents=True, exist_ok=True)
    paths: dict[str, Path | None] = {}
    for name, data in (("manga_page.png", manga_page_png()), ("voice.wav", voice_like_wav())):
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
```

- [ ] **Step 4 : Vert** — les 3 tests.

- [ ] **Step 5 : Lint, commit** — `feat(probe): pieces jointes deterministes pour la sonde des labos`. Ne pas committer les fichiers générés dans `scripts/probe/fixtures/` (ajouter `scripts/probe/fixtures/*` sauf `.gitkeep` au `.gitignore`).

---

### Task 5 : la sonde — table et `--dry-run`

**Files:**
- Create: `scripts/probe/labs_e2e.py`
- Test: `tests/scripts/test_labs_e2e_dry_run.py`

**Interfaces:**
- Produces: `PROBES: list[Probe]` avec `Probe(lab: str, group: str, route: str, method: str, payload: Callable[[dict[str, Path|None]], tuple[dict, dict]], expected_field: str, needs: tuple[str, ...])` — `payload(fixtures)` rend `(data, files)` ; `needs` nomme les pièces jointes requises (`"clip.mp4"`) ; `dry_run() -> list[str]` (problèmes : route non résolue, pièce absente) ; `main(argv)`.

- [ ] **Step 1 : Test rouge**

```python
# tests/scripts/test_labs_e2e_dry_run.py
"""La table de la sonde doit rester alignée sur l'urlconf : une route qui ne
résout plus rougit ici, sans lancer un seul modèle."""
import pytest
from django.urls import resolve

from scripts.probe.labs_e2e import PROBES, dry_run


def test_every_probe_route_resolves():
    for probe in PROBES:
        resolve(f"/api/v1/{probe.route}")  # lève Resolver404 sinon


def test_the_table_covers_the_three_groups():
    groups = {p.group for p in PROBES}
    assert groups == {"A", "B", "C"}
    assert len([p for p in PROBES if p.group == "C"]) >= 11


def test_dry_run_reports_missing_fixtures(tmp_path):
    problems = dry_run(fixtures_dir=tmp_path / "vide", generate=False)
    assert any("manga_page.png" in p for p in problems)


def test_dry_run_is_clean_when_fixtures_are_generated(tmp_path):
    problems = dry_run(fixtures_dir=tmp_path, generate=True)
    assert [p for p in problems if "clip.mp4" not in p] == []
```

- [ ] **Step 2 : Rouge** — `ModuleNotFoundError`.

- [ ] **Step 3 : Implémenter la table et `dry_run`** (la mesure live vient en Task 6)

```python
# scripts/probe/labs_e2e.py
"""Sonde de bout en bout des labos, contre la pile LOCALE.

Frappe le vrai serveur HTTP (même auth, même facturation que le navigateur)
avec de vraies pièces jointes, mesure statut / latence / dBx / VRAM, vérifie
que la réponse porte le champ que la PAGE lit, et écrit un rapport daté.

Verdicts : OK | UNAVAILABLE (503 avec message : honnête) | BROKEN | SKIPPED.

Usage :
  python -m scripts.probe.labs_e2e --dry-run
  python -m scripts.probe.labs_e2e --base http://localhost:8000 [--group C] [--only manga-clean] [--no-release]
"""
from __future__ import annotations

import argparse
import dataclasses
import json
from pathlib import Path
from typing import Callable

from scripts.probe.labs_fixtures import ensure_fixtures

FIXTURES_DIR = Path(__file__).parent / "fixtures"


@dataclasses.dataclass(frozen=True)
class Probe:
    lab: str
    group: str
    route: str
    method: str
    payload: Callable[[dict], tuple[dict, dict]]
    expected_field: str
    needs: tuple[str, ...] = ()


def _png(fx):
    return {}, {"image": ("manga_page.png", fx["manga_page.png"].read_bytes(), "image/png")}


def _wav(field):
    return lambda fx: ({}, {field: ("voice.wav", fx["voice.wav"].read_bytes(), "audio/wav")})


def _mp4(field, **data):
    return lambda fx: (data, {field: ("clip.mp4", fx["clip.mp4"].read_bytes(), "video/mp4")})


def _json(**data):
    return lambda fx: (data, {})


PROBES: list[Probe] = [
    # --- A : CPU / données commitées -------------------------------------
    Probe("compiler", "A", "singularity-lab/", "POST", _json(action="compile", task="cosine_similarity"), "kernel_name"),
    Probe("quantum", "A", "singularity-lab/", "POST", _json(action="quantum", genre="shonen"), "quantum"),
    Probe("synaptic", "A", "singularity-lab/", "POST", _json(action="plasticity", trigger_spikes=[1, 0, 1]), "weights"),
    Probe("liquid-nn", "A", "labs/liquid-nn/", "POST", _json(signal=[[0.5, 0.2]], dt=0.05), "state_history"),
    Probe("strategy", "A", "cognition/cfr-strategy-lab/", "POST", _json(iterations=50), "result"),
    Probe("seiyuu", "A", "labs/audio/seiyuu/?q=a", "GET", _json(), "results"),
    Probe("latent-space", "A", "latent-space/?media=anime&type=thematic", "GET", _json(), "0"),  # liste : premier élément
    # --- B : texte via Ollama ---------------------------------------------
    Probe("tot", "B", "labs/tot/", "POST", _json(query="Why is Cowboy Bebop a classic?"), "full_tree"),
    Probe("cove", "B", "cognition/cove-oracle/", "POST", _json(question="Who directed Akira?"), "final_response"),
    Probe("diagnostics", "B", "labs/diagnostics/", "POST", _json(prompt="Say hello."), "avg_entropy"),
    Probe("swarm", "B", "singularity-lab/", "POST", _json(action="swarm", theme="Is Berserk seinen?"), "swarm"),
    # --- C : gros modèles HF en processus --------------------------------
    Probe("manga-clean", "C", "labs/manga-lab/clean/", "POST", _png, "image", ("manga_page.png",)),
    Probe("manga-translate", "C", "labs/manga-lab/translate/", "POST", lambda fx: ({"target_lang": "French"}, _png(fx)[1]), "image", ("manga_page.png",)),
    Probe("manga-voice", "C", "labs/manga-voice/", "POST", lambda fx: ({"target_lang": "French"}, {**_png(fx)[1], **_wav("reference_audio")(fx)[1]}), "task_id", ("manga_page.png", "voice.wav")),
    Probe("voice-cloning", "C", "labs/voice-cloning/", "POST", lambda fx: ({"target_text": "Bonjour le multivers."}, _wav("reference_audio")(fx)[1]), "audio_data", ("voice.wav",)),
    Probe("s2s", "C", "labs/s2s/", "POST", _wav("audio"), "audio_data", ("voice.wav",)),
    Probe("voice-profile-ingest", "C", "labs/audio/seiyuu/ingest/", "POST", _json(name="Probe Seiyuu", language="japanese", youtube_url="https://www.youtube.com/watch?v=dQw4w9WgXcQ"), "profile"),
    Probe("soundscape", "C", "labs/soundscape/", "POST", _mp4("video"), "audio_data", ("clip.mp4",)),
    Probe("spatial-depth", "C", "labs/spatial/depth/", "POST", _png, "depth_map", ("manga_page.png",)),
    Probe("spatial-3d", "C", "labs/spatial/generate-3d/", "POST", lambda fx: ({"title": "Probe"}, _png(fx)[1]), "model_url", ("manga_page.png",)),
    Probe("cinematic", "C", "labs/spatial/cinematic/", "POST", _mp4("video", title="Probe"), "result", ("clip.mp4",)),
    Probe("fatezero", "C", "labs/video/fatezero/", "POST", _mp4("video", studio_style="Ufotable"), "video_url", ("clip.mp4",)),
]


def dry_run(fixtures_dir: Path = FIXTURES_DIR, generate: bool = True) -> list[str]:
    """Valide la table sans rien appeler : routes résolvables, pièces présentes."""
    import django
    from django.urls import Resolver404, resolve

    django.setup()
    problems = []
    paths = ensure_fixtures(fixtures_dir) if generate else {
        n: (fixtures_dir / n if (fixtures_dir / n).exists() else None)
        for n in ("manga_page.png", "voice.wav", "clip.mp4")
    }
    for probe in PROBES:
        try:
            resolve("/api/v1/" + probe.route.split("?")[0])
        except Resolver404:
            problems.append(f"{probe.lab}: route introuvable {probe.route}")
        for need in probe.needs:
            if not paths.get(need):
                problems.append(f"{probe.lab}: piece jointe absente {need}")
    return problems
```

Pour `django.setup()` hors pytest : le script pose `DJANGO_SETTINGS_MODULE=animetix_project.settings` et ajoute `backend/api` et `backend` au `sys.path` s'ils n'y sont pas (copier la mécanique de `scripts/sync_api.py` ou de `backend/api/manage.py`). Sous pytest, `pytest.ini` le fait déjà.

**Vérifier chaque `expected_field` contre la vue ET la page avant de figer la table** (les valeurs ci-dessus viennent d'une lecture du 2026-09-11 : `strategy` → lire `CFRStrategyLabView` pour le nom du paramètre d'itérations ; `cove` → `CoveOracleView` lit `question` ? ; `liquid-nn` → clé de la réponse `state_history` ; `spatial-3d` → la page lit `model_url`, vérifier que la vue le rend ou que c'est le défaut à corriger). Chaque écart trouvé ici est déjà un résultat : le noter dans le rapport.

- [ ] **Step 4 : Vert** — `python -m pytest tests/scripts/test_labs_e2e_dry_run.py -q`, puis `python -m scripts.probe.labs_e2e --dry-run` depuis la racine (ajouter `main()` minimal qui n'accepte que `--dry-run` à ce stade et imprime les problèmes, code de sortie 1 s'il y en a hors `clip.mp4`).

- [ ] **Step 5 : Lint, commit** — `feat(probe): la table des labos et son dry-run, alignes sur l urlconf`.

---

### Task 6 : la sonde — mesure live et rapport

**Files:**
- Modify: `scripts/probe/labs_e2e.py`
- Test: `tests/scripts/test_labs_e2e_report.py`

**Interfaces:**
- Consumes: `PROBES`, `Probe`, `ensure_fixtures` ; `POST /api/v1/auth/login/ {username, password}` (session cookie + CSRF) ; `GET /api/v1/billing/wallet/mine/` → lire le champ de solde dans `WalletMineView` (`backend/api/animetix/api/billing.py:~150`) ; `POST /api/v1/labs/admin/release-models/` (Task 2) ; Ollama `POST http://localhost:11434/api/generate {"model": <LLM_MODEL_NAME>, "keep_alive": 0}`.
- Produces: `Result(lab, group, verdict, status, latency_s, bx_delta, vram_peak_mb, detail)` ; `run(base, session, probes, fixtures, release) -> list[Result]` ; `write_report(results, env, path)` ; `verdict_for(status, body, expected_field) -> tuple[str, str]`.

- [ ] **Step 1 : Tests rouges (logique pure, sans réseau)**

```python
# tests/scripts/test_labs_e2e_report.py
from scripts.probe.labs_e2e import Result, verdict_for, write_report


def test_a_200_with_the_field_the_page_reads_is_ok():
    assert verdict_for(200, {"audio_data": "..."}, "audio_data")[0] == "OK"


def test_a_200_without_that_field_is_broken_not_ok():
    verdict, detail = verdict_for(200, {"audio_url": "..."}, "audio_data")
    assert verdict == "BROKEN" and "audio_data" in detail


def test_a_503_with_a_readable_message_is_honest():
    assert verdict_for(503, {"error": "x", "message": "Le brain dort"}, "image")[0] == "UNAVAILABLE"


def test_a_503_without_message_is_broken():
    assert verdict_for(503, {"error": "svc_unavailable"}, "image")[0] == "BROKEN"


def test_a_list_response_is_checked_by_index():
    assert verdict_for(200, [{"id": 1}], "0")[0] == "OK"


def test_report_is_a_markdown_table_with_environment(tmp_path):
    results = [Result("tot", "B", "OK", 200, 1.2, -5, 4100, "")]
    out = tmp_path / "r.md"
    write_report(results, {"gpu": "RTX 4060", "LLM_MODEL_NAME": "qwen2.5:7b-instruct"}, out)
    text = out.read_text(encoding="utf-8")
    assert "| tot | B | OK |" in text and "qwen2.5:7b-instruct" in text
```

- [ ] **Step 2 : Rouge** — `ImportError: cannot import name 'Result'`.

- [ ] **Step 3 : Implémenter**

```python
@dataclasses.dataclass
class Result:
    lab: str
    group: str
    verdict: str
    status: int | None
    latency_s: float
    bx_delta: int | None
    vram_peak_mb: int | None
    detail: str


def verdict_for(status: int, body, expected_field: str) -> tuple[str, str]:
    if status == 503:
        msg = body.get("message") if isinstance(body, dict) else None
        return ("UNAVAILABLE", msg) if msg else ("BROKEN", "503 sans message lisible")
    if status != 200:
        err = body.get("error") if isinstance(body, dict) else str(body)[:120]
        return "BROKEN", f"HTTP {status}: {err}"
    present = (
        expected_field.isdigit() and isinstance(body, list) and len(body) > int(expected_field)
    ) or (isinstance(body, dict) and body.get(expected_field) not in (None, "", [], {}))
    return ("OK", "") if present else ("BROKEN", f"200 sans le champ `{expected_field}` que la page lit")


def _vram_used_mb() -> int | None:
    import subprocess
    try:
        out = subprocess.run(
            ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=5, check=True,
        ).stdout
        return int(out.strip().splitlines()[0])
    except Exception:
        return None


def _login(base: str, username: str, password: str):
    import requests
    s = requests.Session()
    r = s.post(f"{base}/api/v1/auth/login/", json={"username": username, "password": password}, timeout=30)
    r.raise_for_status()
    csrf = s.cookies.get("csrftoken")
    if csrf:
        s.headers["X-CSRFToken"] = csrf
        s.headers["Referer"] = base
    return s


def _balance(base, s) -> int | None:
    r = s.get(f"{base}/api/v1/billing/wallet/mine/", timeout=30)
    return r.json().get("balance") if r.ok else None   # vérifier le nom du champ dans WalletMineView


def _release(base, s) -> None:
    s.post(f"{base}/api/v1/labs/admin/release-models/", timeout=120)


def _unload_ollama(model: str) -> None:
    import requests
    try:
        requests.post("http://localhost:11434/api/generate", json={"model": model, "keep_alive": 0}, timeout=30)
    except Exception:
        pass


def run(base, s, probes, fixtures, release=True, ollama_model="") -> list[Result]:
    import time
    results = []
    last_group = None
    for p in probes:
        if p.group == "C" and last_group == "B" and ollama_model:
            _unload_ollama(ollama_model)
        last_group = p.group
        if any(not fixtures.get(n) for n in p.needs):
            results.append(Result(p.lab, p.group, "SKIPPED", None, 0.0, None, None, "piece jointe absente"))
            continue
        data, files = p.payload(fixtures)
        before, vram0 = _balance(base, s), _vram_used_mb()
        t0 = time.perf_counter()
        try:
            r = s.request(p.method, f"{base}/api/v1/{p.route}", data=data or None, files=files or None,
                          json=None if files else data, timeout=900)
            status, body = r.status_code, (r.json() if r.content else {})
        except Exception as e:  # serveur tombé, timeout
            status, body = None, {"error": str(e)}
        latency = time.perf_counter() - t0
        vram1 = _vram_used_mb()
        after = _balance(base, s)
        verdict, detail = verdict_for(status or 0, body, p.expected_field) if status else ("BROKEN", body["error"])
        results.append(Result(p.lab, p.group, verdict, status, round(latency, 1),
                              None if before is None or after is None else after - before,
                              max(v for v in (vram0, vram1) if v is not None) if (vram0 or vram1) else None,
                              detail))
        print(f"{p.lab:22} {verdict:12} {status} {latency:6.1f}s  {detail}")
        if p.group == "C" and release:
            _release(base, s)
    return results


def write_report(results, env: dict, path: Path) -> None:
    import datetime
    lines = [f"# Labos — preuve locale de bout en bout ({datetime.date.today().isoformat()})", "",
             "**Ce que `OK` veut dire** : la chaine route -> service -> moteur -> reponse fonctionne ET la reponse porte le champ que la page lit. La qualite des modeles de substitution n est pas evaluee. `UNAVAILABLE` = 503 avec message lisible (honnete). `BROKEN` = 500, 4xx inattendu, ou 200 sans le champ.", "",
             "## Environnement", ""] + [f"- `{k}` : {v}" for k, v in env.items()] + [
             "", "## Resultats", "", "| lab | groupe | verdict | HTTP | latence (s) | dBx | VRAM pic (Mo) | detail |", "|---|---|---|---|---|---|---|---|"]
    for r in results:
        lines.append(f"| {r.lab} | {r.group} | {r.verdict} | {r.status or '-'} | {r.latency_s} | {r.bx_delta if r.bx_delta is not None else '-'} | {r.vram_peak_mb or '-'} | {r.detail} |")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
```

`main()` : options `--dry-run`, `--base` (défaut `http://localhost:8000`), `--group`, `--only` (répétable), `--no-release`, `--user probe`, `--password` (défaut `probe-pass`), `--report docs/analysis/<date>-labs-local-e2e.md`. Avant de lancer : `ensure_fixtures(FIXTURES_DIR)`, puis créer/recharger l'utilisateur par ORM (`django.setup()` ; `User.objects.get_or_create(username=...)`, `set_password`, `is_staff = is_superuser = True` pour pouvoir appeler `release-models`, `Profile.objects.filter(user=u).update(wallet_balance=100_000)`). `env` = `nvidia-smi --query-gpu=name --format=csv,noheader`, `LLM_MODEL_NAME`, `LOCAL_VLM_MODEL_ID`, `LOCAL_VIDEO_VLM_MODEL_ID`, `LOCAL_DIFFUSION_MODEL`, versions `torch`/`transformers`/`diffusers`, `git rev-parse --short HEAD`.

- [ ] **Step 4 : Vert** — les 6 tests + dry-run.

- [ ] **Step 5 : Lint, commit** — `feat(probe): mesure live, verdicts et rapport de la sonde des labos`.

---

### Task 7 : environnement 8 Go et PREMIÈRE passe

**Files:**
- Modify: `.env` (checkout principal — **non versionné**, ne pas committer) : ajouter le bloc ci-dessous
- Create: `docs/analysis/2026-09-11-labs-local-e2e.md` (première version, brute)

- [ ] **Step 1 : Poser les substitutions** (dans `.env`, à la fin)

```
# --- sonde locale des labos (spec 2026-09-11), poste 8 Go ---
LLM_MODEL_NAME=qwen2.5:7b-instruct
LOCAL_VLM_MODEL_ID=Qwen/Qwen2-VL-2B-Instruct
LOCAL_VIDEO_VLM_MODEL_ID=Qwen/Qwen2-VL-2B-Instruct
LOCAL_DIFFUSION_MODEL=stabilityai/sd-turbo
HF_HOME=D:\hf-cache
```

- [ ] **Step 2 : Vérifier les dépendances du poste** — `python -c "import TTS, diffusers, transformers; print('ok')"` avec le venv. Si `TTS` (coqui) manque : `pip install coqui-tts==0.27.5` dans le venv (version de `requirements-brain.txt`) ; si ça échoue (conflit), noter la raison : les labos TTS seront `UNAVAILABLE` et le rapport le dira. Ne pas modifier `requirements.txt` du web pour ça.

- [ ] **Step 3 : Lancer la pile** (deux terminaux, checkout principal — la sonde tourne depuis le worktree mais frappe ce serveur)

```powershell
$env:OLLAMA_CONTEXT_LENGTH="8192"; $env:OLLAMA_MODELS="D:\.ollama\models"; $env:OLLAMA_KEEP_ALIVE="10m"; ollama serve
# et
cd backend\api; ..\..\.venv\Scripts\python.exe manage.py runserver 8000 --noreload
```

Vérifier `nvidia-smi` : pas de `llama-server.exe` zombie avant de commencer.

- [ ] **Step 4 : Première passe** — `python -m scripts.probe.labs_e2e --report docs/analysis/2026-09-11-labs-local-e2e.md` (depuis le worktree, `.venv` du principal). Attendu : A vert, B vert, C largement `BROKEN` — c'est la mesure.

- [ ] **Step 5 : Committer le rapport brut** — `docs(analysis): premiere passe de la sonde locale des labos` (le rapport dit « première passe, avant correctifs » dans son en-tête ; un paragraphe par `BROKEN` avec la cause lue dans le log du serveur).

---

### Task 8 : triage des `BROKEN` (un commit par défaut)

**Files:** ceux que chaque défaut désigne ; test à côté du précédent le plus proche (`tests/api/labs/`, `tests/adapters/`).

Pour **chaque** ligne `BROKEN` du rapport, dans l'ordre A → B → C, appliquer la règle :

- [ ] **Step 1 : Lire la cause** dans le log du serveur (traceback) et dans la vue. Classer : *câblage* (champ, forme, ordre, modèle mal nommé, exception avalée) · *capacité absente / modèle trop gros sans remplaçant* · *trop long*.

- [ ] **Step 2 : Câblage → test rouge puis correctif.** Modèle de test de contrat côté vue (adapter le nom de vue, la route et le champ) :

```python
# tests/api/labs/test_<lab>_contract.py
"""<Lab> : la vue rend le champ que la page lit (trouvé par la sonde locale du 2026-09-11)."""
from unittest.mock import MagicMock

import pytest
from animetix.containers import get_container
from animetix.models import Profile
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient


@pytest.fixture
def client(db):
    c = APIClient()
    u = User.objects.create_user("u", password="pw")
    Profile.objects.filter(user=u).update(wallet_balance=500)
    c.force_authenticate(u)
    return c, u


@pytest.fixture
def engine():
    m = MagicMock()
    container = get_container()
    container.inference.inference_engine.override(m)
    yield m
    container.inference.inference_engine.reset_last_overriding()


@pytest.mark.django_db
def test_the_response_carries_the_field_the_page_reads(client, engine):
    c, u = client
    engine.<capacite>.return_value = <valeur plausible>
    r = c.post("/api/v1/<route>", {"image": SimpleUploadedFile("p.png", b"x", content_type="image/png")}, format="multipart")
    assert r.status_code == 200
    assert r.data["<champ lu par la page>"]
    assert Profile.objects.get(user=u).wallet_balance == 500 - <cout>
```

- [ ] **Step 3 : Capacité absente / modèle sans remplaçant → 503 honnête.** Dans la vue, avant `ensure_berrix` :

```python
        if not self.inference_engine.has_capability("<methode>"):   # ou registre équivalent — vérifier l'API réelle du fallback (`_capabilities.for_method`)
            return Response(
                {"error": "<lab>_unavailable",
                 "message": "<Ce que le visiteur doit comprendre : quelle capacité manque, et que ce n'est pas lui.>"},
                status=503,
            )
```

Test : le registre sans moteur pour la capacité → 503 avec `message`, solde intact. La sonde reclasse alors la ligne en `UNAVAILABLE`.

- [ ] **Step 4 : Trop long → rien à corriger** ; noter le temps par unité dans le rapport.

- [ ] **Step 5 : Relancer `--only <lab>`**, puis lint/mypy/commit : `fix(labs): <lab> — <cause en une ligne>`.

---

### Task 9 : `labs/availability/` — la source unique

**Files:**
- Create: `backend/api/animetix/api/labs/availability.py`
- Modify: `backend/api/animetix/api/labs/__init__.py`, `backend/api/animetix/urls/domains/ai_ml_urls.py`
- Test: `tests/api/labs/test_availability.py`

**Interfaces:**
- Consumes: `FallbackInferenceAdapter._capabilities.for_method(name) -> list` (vérifier le nom exact ; exposer une méthode publique `capable_of(name) -> bool` sur le fallback si elle n'existe pas) ; `VideoRAGService.is_available()`.
- Produces: `LAB_REQUIREMENTS: dict[str, tuple[str, ...]]` (id de `labHubData.ts` → capacités du port) ; `GET /api/v1/labs/availability/` → `{id: {"available": bool, "reason": str|None}}` ; nom `api_labs_availability`.

- [ ] **Step 1 : Tests rouges**

```python
# tests/api/labs/test_availability.py
"""Le hub et les pages lourdes lisent ICI si un lab peut être servi.
Statique : aucun modèle n'est chargé, on lit le registre de capacités."""
import json
import re
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from animetix.api.labs.availability import LAB_REQUIREMENTS
from animetix.containers import get_container
from django.urls import reverse
from rest_framework.test import APIClient

HUB = Path(__file__).resolve().parents[3] / "frontend" / "src" / "pages" / "labs" / "labHubData.ts"
HEAVY_HUB_IDS = {"manga-lab", "manga-voice", "voice-lab", "audio-lab", "soundscape", "s2s",
                 "spatial-lab", "cinematic", "video-lab"}  # à aligner sur les `id:` réels du fichier


def test_every_heavy_hub_entry_declares_its_capabilities():
    ids = set(re.findall(r"id: '([a-z0-9-]+)'", HUB.read_text(encoding="utf-8")))
    missing = (HEAVY_HUB_IDS & ids) - set(LAB_REQUIREMENTS)
    assert missing == set(), f"labs lourds sans declaration : {sorted(missing)}"


@pytest.fixture
def engine():
    m = MagicMock()
    container = get_container()
    container.inference.inference_engine.override(m)
    yield m
    container.inference.inference_engine.reset_last_overriding()


@pytest.mark.django_db
def test_a_capability_without_engine_makes_the_lab_unavailable_with_a_reason(engine):
    engine.capable_of.side_effect = lambda name: name != "clone_voice"
    r = APIClient().get(reverse("api_labs_availability"))
    assert r.status_code == 200
    assert r.data["voice-lab"] == {"available": False, "reason": "aucun moteur configure pour clone_voice"}
    assert r.data["spatial-lab"]["available"] is True
```

- [ ] **Step 2 : Rouge.**

- [ ] **Step 3 : Implémenter**

```python
# backend/api/animetix/api/labs/availability.py
"""Disponibilité STATIQUE des labos lourds : quelle capacité du port chaque lab
exige, et si un moteur configuré la porte. Aucun modèle n'est chargé ici — un
modèle qui plante au chargement est dit par le 503 de la vue, pas prédit."""
from dependency_injector.wiring import Provide, inject
from django.core.cache import cache
from rest_framework import permissions
from rest_framework.response import Response
from rest_framework.views import APIView

from ...containers import Container

LAB_REQUIREMENTS = {
    "manga-lab": ("process_manga_page", "inpaint_text_bubbles"),
    "manga-voice": ("process_manga_page", "clone_voice"),
    "voice-lab": ("clone_voice",),
    "audio-lab": ("clone_voice",),
    "soundscape": ("generate_soundscape",),
    "s2s": ("speech_to_speech",),
    "spatial-lab": ("estimate_depth", "generate_3d_scene"),
    "cinematic": ("estimate_depth",),
    "video-lab": ("transform_video_to_anime",),
}
CACHE_KEY = "labs:availability:v1"


class LabsAvailabilityView(APIView):
    permission_classes = [permissions.AllowAny]

    @inject
    def __init__(self, inference_engine=Provide[Container.inference.inference_engine], **kwargs):
        super().__init__(**kwargs)
        self.inference_engine = inference_engine

    def get(self, request):
        cached = cache.get(CACHE_KEY)
        if cached is not None:
            return Response(cached)
        out = {}
        for lab, needs in LAB_REQUIREMENTS.items():
            missing = [n for n in needs if not self.inference_engine.capable_of(n)]
            out[lab] = {"available": not missing,
                        "reason": None if not missing else f"aucun moteur configure pour {missing[0]}"}
        cache.set(CACHE_KEY, out, 300)
        return Response(out)
```

Ajouter sur `FallbackInferenceAdapter` : `def capable_of(self, method_name: str) -> bool: return bool(self._capabilities.for_method(method_name))` (test dans `tests/adapters/test_fallback_capability_delegation.py`). Aligner `HEAVY_HUB_IDS` et les clés sur les `id:` réels de `labHubData.ts` (les lire, ne pas deviner).

- [ ] **Step 4 : Vert** + garde d'URL + `test_throttles.py`.

- [ ] **Step 5 : Lint, mypy, commit** — `feat(labs): labs/availability, source unique de ce qu un moteur configure peut servir`.

---

### Task 10 : le hub et les pages lourdes lisent la disponibilité

**Files:**
- Create: `frontend/src/features/labs/hooks/useLabsAvailability.ts`
- Modify: `frontend/src/pages/labs/LabHubPage.tsx`
- Modify: chaque page du groupe C dont la sonde a rendu `UNAVAILABLE` (au minimum : celles listées dans `LAB_REQUIREMENTS`)
- Test: `frontend/src/features/labs/hooks/__tests__/useLabsAvailability.test.tsx`, `frontend/src/pages/labs/__tests__/LabHubPage.test.tsx` (modifier), un test par page modifiée

**Interfaces:**
- Produces: `useLabsAvailability(): { data?: Record<string, {available: boolean; reason: string|null}> }` sous `queryKey: ['labs-availability']`, `staleTime: 5 min` ; `isLabUnavailable(data, id): boolean` (vrai **seulement** si `available === false` — drapeau absent = formulaire intact).

- [ ] **Step 1 : Tests rouges**

```tsx
// frontend/src/features/labs/hooks/__tests__/useLabsAvailability.test.tsx
import { describe, it, expect, vi } from 'vitest';
import { renderHook, waitFor } from '@testing-library/react';
import React from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { useLabsAvailability, isLabUnavailable } from '../useLabsAvailability';
import { apiClient } from '../../../../utils/apiClient';

vi.mock('../../../../utils/apiClient', () => ({ apiClient: vi.fn() }));

const wrapper = ({ children }: { children: React.ReactNode }) => (
  <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    {children}
  </QueryClientProvider>
);

describe('useLabsAvailability', () => {
  it('lit /api/v1/labs/availability/ une fois', async () => {
    vi.mocked(apiClient).mockResolvedValue({ 'voice-lab': { available: false, reason: 'x' } });
    const { result } = renderHook(() => useLabsAvailability(), { wrapper });
    await waitFor(() => expect(result.current.data).toBeDefined());
    expect(vi.mocked(apiClient)).toHaveBeenCalledWith('/api/v1/labs/availability/');
  });

  it("n'est indisponible que sur un faux explicite", () => {
    expect(isLabUnavailable(undefined, 'voice-lab')).toBe(false);
    expect(isLabUnavailable({ 'voice-lab': { available: true, reason: null } }, 'voice-lab')).toBe(false);
    expect(isLabUnavailable({ 'voice-lab': { available: false, reason: 'x' } }, 'voice-lab')).toBe(true);
  });
});
```

Test du hub (dans le fichier existant) : avec `apiClient` rendant `{ 'voice-lab': { available: false, reason: 'aucun moteur' } }`, la carte `voice-lab` porte le texte « Indisponible » et reste un lien ; les autres cartes n'ont pas ce badge. Test par page lourde : `available: false` → le texte de raison est affiché et **aucun bouton de soumission** n'est rendu ; `available: true` → le formulaire est là (même motif que `VisualNexusPage.test.tsx`).

- [ ] **Step 2 : Rouge.**

- [ ] **Step 3 : Implémenter**

```ts
// frontend/src/features/labs/hooks/useLabsAvailability.ts
import { useQuery } from '@tanstack/react-query';
import { apiClient } from '../../../utils/apiClient';

export type LabAvailability = Record<string, { available: boolean; reason: string | null }>;

/** Source unique, statique côté serveur : quelles capacités un moteur configuré
 *  porte. Même clé pour le hub et les pages : une requête pour tous. */
export function useLabsAvailability() {
  return useQuery<LabAvailability>({
    queryKey: ['labs-availability'],
    queryFn: () => apiClient('/api/v1/labs/availability/'),
    staleTime: 5 * 60 * 1000,
  });
}

/** Vrai seulement sur un faux explicite : drapeau absent (chargement, erreur)
 *  = la page garde son formulaire, l'API garde son 503. */
export function isLabUnavailable(data: LabAvailability | undefined, id: string): boolean {
  return data?.[id]?.available === false;
}
```

Hub : dans le rendu des cartes, `const { data: availability } = useLabsAvailability();` puis, sur chaque carte, `isLabUnavailable(availability, lab.id) && <span className="rounded-full bg-surface-text/10 px-2 py-0.5 text-[8px] font-black tracking-widest text-surface-muted">Indisponible</span>` (même style que le badge « Bientôt » de `UniversalSearchHubPage.tsx:167-177`). Pages : `const unavailable = isLabUnavailable(availability, '<id>');` et rendu conditionnel exactement comme `VisualNexusPage.tsx:88-106` (un `LabPanel` + `LabEmpty` avec `title="<Lab> — indisponible"` et `hint={availability?.['<id>']?.reason ?? '...'}`, le formulaire sous `!unavailable`).

- [ ] **Step 4 : Vert** — `npx vitest run src/features/labs src/pages/labs --project unit`, eslint, tsc.

- [ ] **Step 5 : Commit** — `feat(labs): le hub et les pages lourdes disent ce qu aucun moteur ne peut servir`.

---

### Task 11 : passe finale, rapport, README, TODO, mémoire

**Files:**
- Modify: `docs/analysis/2026-09-11-labs-local-e2e.md` (version finale)
- Modify: `README.md` (section labs « Not currently functional in the browser » et voisines)
- Modify: `TODO.md` (items 🟠 « Cinq labos réparés… reste la vérification », 🟡 « Quatre labos… », et « défaut isFormData / entrée README »)
- Create: `C:\Users\bahma\.claude\projects\...\memory\labs-local-8gb-stack.md` + ligne dans `MEMORY.md`

- [ ] **Step 1 : Passe complète** — `python -m scripts.probe.labs_e2e --report docs/analysis/2026-09-11-labs-local-e2e.md` sur la pile relancée à froid (Ollama déchargé, serveur redémarré) pour mesurer les chargements. Attendu : zéro `BROKEN`. S'il en reste, retour Task 8.

- [ ] **Step 2 : Rapport final** — en tête : « passe finale du <date>, après <n> correctifs (commits …) » ; sections : Environnement, Résultats (table), Ce qui est `UNAVAILABLE` et pourquoi, Limites (qualité des substituts, temps par image FateZero, OCR sur planche imprimée), Ce qui n'est pas prouvé (le brain distant, `/vision/manga/translate` en live).

- [ ] **Step 3 : README** — remplacer la liste « not currently functional » par une table **copiée du rapport** (lab → état sur le poste au <date>), avec le lien vers le rapport et la phrase « mesuré, pas affirmé ».

- [ ] **Step 4 : TODO** — cocher/annoter les trois items avec les chiffres du rapport ; lister ce qui reste (groupe D, prod).

- [ ] **Step 5 : Mémoire** — `labs-local-8gb-stack.md` : les cinq variables d'env de substitution, la séquence B → décharger Ollama → C, `release-models`, ce qui n'a pas tenu et pourquoi.

- [ ] **Step 6 : Commit** — `docs(labs): rapport final de la preuve locale, README et TODO reecrits depuis la mesure`.

---

## Auto-revue du plan

- **Couverture de la spec** : §1 pile (Task 7) ; §2 sonde (Tasks 4–6) ; §3 substitutions (Task 7) ; §4 `release_models` (Tasks 1–2), brain translate (Task 3), règle de tri (Task 8) ; §5 disponibilité (Tasks 9–10) ; §6 tests dans chaque tâche, livrables (Task 11), hors périmètre respecté (aucune tâche ne touche au groupe D ni au déploiement).
- **Cohérence des noms** : `release_models()` (Tasks 1, 2, 6) ; `capable_of()` (Tasks 8, 9) ; `Probe`, `PROBES`, `Result`, `verdict_for`, `write_report`, `dry_run` (Tasks 5, 6) ; `useLabsAvailability` / `isLabUnavailable` / `['labs-availability']` (Task 10) ; `LAB_REQUIREMENTS` (Tasks 9, 10).
- **Points à vérifier dans le code avant d'écrire, nommés dans les tâches** : nom du champ de solde de `WalletMineView` ; signature de `generate()` ; ids réels de `labHubData.ts` ; `expected_field` de chaque sonde contre la vue ET la page ; nom exact du registre de capacités sur le fallback.
