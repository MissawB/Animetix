# Le repli d'inférence — plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Faire en sorte que l'orchestrateur de repli distingue une panne d'une réponse vide, n'envoie plus de trafic à un moteur dégradé quand un moteur sain existe, et ne déguise plus une capacité absente en panne.

**Architecture:** Un pilote de repli unique (`_route` + `_attempt` + `_fallback_call`) remplace six boucles divergentes dans `FallbackInferenceAdapter`. Deux nouveaux modules le portent : `result_policy.py` déclare par méthode si un résultat vide est une réponse ou une panne, `call_conventions.py` met en cache le sniffing de signature. Côté `BrainAPIAdapter`, ~25 méthodes HTTP du même moule se replient sur un `_post` unique qui appelle enfin `raise_for_status()`.

**Tech Stack:** Python 3.12, pydantic v2, httpx, pytest. Pas de nouvelle dépendance.

**Spec :** [2026-08-10-adapters-inference-repli-design.md](2026-08-10-adapters-inference-repli-design.md)

## Global Constraints

- **Chemin des sources** : `backend/adapters/inference/`. Les imports sont absolus depuis `backend/` (`from adapters.inference...`, `from core.ports...`), jamais `from backend.…` — banni par `TID251`.
- **Commande de test dans ce worktree** : le worktree n'a pas de `.venv`. Utiliser le python du checkout principal, qui résout `pythonpath` relativement au rootdir :

  ```bash
  PY="C:/Users/bahma/PycharmProjects/Projet solo/Double_scenario_Project/.venv/Scripts/python.exe"
  ```

  Toutes les commandes `pytest` ci-dessous s'écrivent `"$PY" -m pytest …` depuis la racine du worktree.
- **Lint** : `ruff` et `black` se lancent depuis `.venv-tools`, **jamais** `.venv` (conflit `pathspec`). Ligne à 88 colonnes, `E501` ignoré.
- **Commit** : `git -c core.autocrlf=false commit` — sinon le hook `lint-staged` boucle sur les fins de ligne. Terminer chaque message par `Co-Authored-By: Claude Opus 5 (1M context) <noreply@anthropic.com>`.
- **Style de test du dépôt** : les doubles sont de **vraies sous-classes** d'`InferencePort`, jamais des `MagicMock` — `CapabilityRegistry.is_method_overridden` ignore explicitement les mocks, donc un mock n'est jamais détecté comme capable et le test ne prouverait rien.
- **Baseline mesurée le 2026-08-10** : 357 tests verts sur les suites concernées. Un rouge connu et hors sujet : `tests/adapters/inference/test_local_text_adapter.py::TestLocalTextAdapter::test_get_text_embedding_load_failure_raises_inference_error` (`ArrowKeyError`, artefact de double-import `datasets` en worktree). Ne pas chercher à le corriger.
- **Français** dans les docstrings et messages d'erreur destinés aux opérateurs, comme le reste du module.

---

### Task 1: `call_conventions.py` — la signature calculée une fois

**Files:**
- Create: `backend/adapters/inference/call_conventions.py`
- Create: `tests/adapters/test_call_conventions.py`
- Modify: `backend/adapters/inference/fallback_adapter.py:159-169`, `:233-243`, `:307-331`

**Interfaces:**
- Consumes: rien.
- Produces: `optional_kwargs(adapter: Any, method_name: str, **candidates: Any) -> Dict[str, Any]` — ne garde que les candidats dont le nom apparaît dans la signature de `adapter.method_name`.

**Contexte :** `fallback_adapter` appelle `inspect.signature(adapter.generate)` à **chaque** appel, dans trois blocs identiques, pour décider s'il peut passer `include_logprobs`. Une signature est une propriété de la classe, pas de l'appel.

- [ ] **Step 1: Write the failing test**

Créer `tests/adapters/test_call_conventions.py` :

```python
"""`optional_kwargs` ne passe un kwarg optionnel que si la méthode le déclare.

Reproduit à l'identique la règle que trois blocs de `fallback_adapter`
écrivaient à la main (`if "include_logprobs" in sig.parameters`), mais en
mettant la réponse en cache sur la fonction non liée.
"""

import inspect
from unittest.mock import MagicMock

from adapters.inference.call_conventions import optional_kwargs


class Declares:
    def generate(self, prompt, include_logprobs=False):
        return prompt


class SwallowsKwargs:
    def generate(self, prompt, **kwargs):
        return prompt


def test_kwarg_passed_when_declared():
    assert optional_kwargs(Declares(), "generate", include_logprobs=True) == {
        "include_logprobs": True
    }


def test_kwarg_dropped_when_only_var_kwargs():
    # **kwargs ne DÉCLARE aucun paramètre nommé : même règle qu'avant.
    assert optional_kwargs(SwallowsKwargs(), "generate", include_logprobs=True) == {}


def test_unknown_method_yields_nothing():
    assert optional_kwargs(Declares(), "no_such_method", include_logprobs=True) == {}


def test_signature_is_computed_once_per_class(monkeypatch):
    """La classe est définie ICI : `_PARAM_CACHE` est global au module, donc
    une classe partagée avec les autres tests serait déjà amorcée et ce test
    compterait zéro appel."""

    class OnlyUsedHere:
        def generate(self, prompt, include_logprobs=False):
            return prompt

    calls = []
    real_signature = inspect.signature

    def counting_signature(obj, *args, **kwargs):
        calls.append(obj)
        return real_signature(obj, *args, **kwargs)

    monkeypatch.setattr(
        "adapters.inference.call_conventions.inspect.signature", counting_signature
    )
    a, b = OnlyUsedHere(), OnlyUsedHere()
    optional_kwargs(a, "generate", include_logprobs=True)
    optional_kwargs(b, "generate", include_logprobs=True)
    optional_kwargs(a, "generate", include_logprobs=False)
    assert len(calls) == 1


def test_mocks_do_not_share_a_cache_entry():
    """Une clé sur `type(adapter)` ferait partager UNE entrée à tous les Mock du
    dépôt, et changerait en silence ce que les tests exercent."""
    permissive = MagicMock()
    optional_kwargs(permissive, "generate", include_logprobs=True)

    strict = MagicMock()
    strict.generate = lambda prompt, system_prompt="s": prompt
    assert optional_kwargs(strict, "generate", include_logprobs=True) == {}
```

- [ ] **Step 2: Run test to verify it fails**

```bash
"$PY" -m pytest tests/adapters/test_call_conventions.py -v
```

Attendu : `ModuleNotFoundError: No module named 'adapters.inference.call_conventions'`.

- [ ] **Step 3: Write the module**

Créer `backend/adapters/inference/call_conventions.py` :

```python
"""Quels kwargs optionnels une méthode d'adaptateur accepte-t-elle vraiment ?

`FallbackInferenceAdapter` appelle des adaptateurs aux signatures différentes :
certains acceptent `include_logprobs`, d'autres non, et passer un kwarg non
supporté est un `TypeError`. L'orchestrateur doit donc demander — il le
demandait avec `inspect.signature` à CHAQUE appel, dans trois blocs identiques.

Une signature est une propriété de la classe, pas de l'appel : la réponse est
mise en cache sur la fonction non liée.
"""

import inspect
from typing import Any, Callable, Dict, FrozenSet, Optional

_PARAM_CACHE: Dict[Callable[..., Any], FrozenSet[str]] = {}


def _params_of(func: Any) -> FrozenSet[str]:
    try:
        return frozenset(inspect.signature(func).parameters)
    except (TypeError, ValueError):
        # Objet non introspectable (built-in, C-extension) : on ne passe rien
        # d'optionnel plutôt que de risquer un TypeError à l'appel.
        return frozenset()


def _accepted(adapter: Any, method_name: str) -> FrozenSet[str]:
    unbound: Optional[Callable[..., Any]] = getattr(
        type(adapter), method_name, None
    )
    if unbound is None or not callable(unbound):
        # Non résolvable sur la classe : attribut posé sur l'instance, Mock,
        # functools.partial. On répond en direct et on NE MET PAS en cache —
        # une clé sur `type(adapter)` ferait partager une seule entrée à tous
        # les `unittest.mock.Mock` et changerait en silence ce que les tests
        # exercent.
        bound = getattr(adapter, method_name, None)
        return _params_of(bound) if bound is not None else frozenset()

    cached = _PARAM_CACHE.get(unbound)
    if cached is None:
        # La fonction non liée porte `self` en premier paramètre ; sans
        # importance, on ne fait qu'un test d'appartenance par nom.
        cached = _params_of(unbound)
        _PARAM_CACHE[unbound] = cached
    return cached


def optional_kwargs(
    adapter: Any, method_name: str, **candidates: Any
) -> Dict[str, Any]:
    """Ne garde que les candidats que cette méthode déclare nommément.

    Une méthode qui absorbe tout par `**kwargs` ne déclare aucun paramètre
    nommé : elle ne reçoit donc pas le kwarg optionnel. C'est exactement la
    règle qu'appliquaient les trois blocs manuels.
    """
    accepted = _accepted(adapter, method_name)
    return {k: v for k, v in candidates.items() if k in accepted}
```

- [ ] **Step 4: Run test to verify it passes**

```bash
"$PY" -m pytest tests/adapters/test_call_conventions.py -v
```

Attendu : 5 passed.

- [ ] **Step 5: Wire the three call sites in `fallback_adapter.py`**

Dans `generate` (bloc `:159-169`), remplacer :

```python
                # Signature check for backward compatibility (optional but safer)
                import inspect  # noqa: E402

                sig = inspect.signature(adapter.generate)
                call_kwargs: Dict[str, Any] = {
                    "thinking_budget": thinking_budget,
                    "thinking_mode": thinking_mode,
                }
                if "include_logprobs" in sig.parameters:
                    call_kwargs["include_logprobs"] = include_logprobs
                call_kwargs.update(kwargs)
```

par :

```python
                call_kwargs: Dict[str, Any] = {
                    "thinking_budget": thinking_budget,
                    "thinking_mode": thinking_mode,
                }
                call_kwargs.update(
                    optional_kwargs(
                        adapter, "generate", include_logprobs=include_logprobs
                    )
                )
                call_kwargs.update(kwargs)
```

Faire la même substitution dans `stream_generate` (`:233-243`, méthode `"stream_generate"`) et dans `astream_generate` (`:324-331`, méthode `"astream_generate"`). Dans `astream_generate`, retirer aussi `import inspect` de la ligne `:308` — `asyncio` y reste utilisé.

En tête de fichier, ajouter :

```python
from adapters.inference.call_conventions import optional_kwargs
```

- [ ] **Step 6: Run the full fallback suite**

```bash
"$PY" -m pytest tests/adapters/test_fallback_adapter.py tests/adapters/test_fallback_structured.py \
  tests/adapters/test_fallback_capability_delegation.py tests/adapters/test_fallback_health_ttl.py \
  tests/adapters/test_async_stream.py -q
```

Attendu : tout vert, aucun changement de comportement. `test_generate_passes_include_logprobs_only_when_supported` (`test_fallback_adapter.py:184`) est le témoin direct.

- [ ] **Step 7: Commit**

```bash
git add backend/adapters/inference/call_conventions.py tests/adapters/test_call_conventions.py backend/adapters/inference/fallback_adapter.py
git -c core.autocrlf=false commit -m "refactor(inference): la signature d'un adaptateur se calcule une fois, pas a chaque appel

Co-Authored-By: Claude Opus 5 (1M context) <noreply@anthropic.com>"
```

---

### Task 2: `result_policy.py` — le contrat de résultat, déclaré

**Files:**
- Create: `backend/adapters/inference/result_policy.py`
- Create: `tests/adapters/test_result_policy.py`

**Interfaces:**
- Consumes: `core.ports.inference_port.InferencePort` (pour le test de cohérence).
- Produces:
  - `EMPTY_IS_FAILURE: FrozenSet[str]`
  - `DEFAULT_WHEN_EXHAUSTED: Dict[str, Any]`
  - `FAILURE_HINT: Dict[str, str]`
  - `is_empty(value: Any) -> bool`
  - `default_for(method_name: str) -> Any`

Module pur, aucun câblage à cette étape. La Task 4 le branche.

- [ ] **Step 1: Write the failing test**

Créer `tests/adapters/test_result_policy.py` :

```python
"""La table qui décide si un résultat vide est une réponse ou une panne.

Ces tests gardent surtout la COHÉRENCE de la table : une méthode ne peut pas
être dans les deux camps, ni nommer une méthode qui n'existe pas sur le port.
"""

import pytest
from adapters.inference.result_policy import (
    DEFAULT_WHEN_EXHAUSTED,
    EMPTY_IS_FAILURE,
    FAILURE_HINT,
    default_for,
    is_empty,
)
from core.ports.inference_port import InferencePort


@pytest.mark.parametrize("value", [None, [], {}, "", b"", set()])
def test_empty_values_are_empty(value):
    assert is_empty(value) is True


@pytest.mark.parametrize("value", [0.0, 0, False, [0.0], {"a": 1}, "x", b"\x00"])
def test_non_sized_falsy_values_are_not_empty(value):
    """`not value` serait faux ici : `calculate_visual_similarity` rend
    légitimement `0.0` — « ces deux choses ne se ressemblent pas » est une
    réponse, pas un vide."""
    assert is_empty(value) is False


def test_the_two_camps_are_disjoint():
    assert not (EMPTY_IS_FAILURE & set(DEFAULT_WHEN_EXHAUSTED))


def test_every_declared_method_exists_on_the_port():
    declared = EMPTY_IS_FAILURE | set(DEFAULT_WHEN_EXHAUSTED) | set(FAILURE_HINT)
    missing = [name for name in declared if not hasattr(InferencePort, name)]
    assert missing == []


def test_hints_only_describe_failing_methods():
    assert set(FAILURE_HINT) <= EMPTY_IS_FAILURE


def test_default_for_returns_a_fresh_mutable():
    """Le défaut de `moderate_content` est un dict : le rendre tel quel
    laisserait un appelant qui le mute empoisonner la table pour tous les
    appels suivants du process."""
    first = default_for("moderate_content")
    first["is_safe"] = False
    assert default_for("moderate_content") == {"is_safe": True}


def test_default_for_unknown_method_is_none():
    assert default_for("rerank_documents") is None
```

- [ ] **Step 2: Run test to verify it fails**

```bash
"$PY" -m pytest tests/adapters/test_result_policy.py -v
```

Attendu : `ModuleNotFoundError: No module named 'adapters.inference.result_policy'`.

- [ ] **Step 3: Write the module**

Créer `backend/adapters/inference/result_policy.py` :

```python
"""Un résultat vide est-il une réponse, ou une panne déguisée en réponse ?

`FallbackInferenceAdapter._fallback_call` s'arrêtait au premier résultat
non-`None`. Un moteur qui rend `[]` — ce que fait
`UnifiedInferenceAdapter.get_text_embedding` sur un HTTP 200 au corps
inattendu — gagnait donc la course contre un moteur qui marche, et la chaîne
s'arrêtait là.

Ce module tranche, méthode par méthode. La règle : on conserve le défaut
d'aujourd'hui partout où c'est un remplissage documenté que l'appelant sait
lire ; on bascule en panne uniquement là où la valeur vide n'est utilisable par
AUCUN consommateur.

La table ne gouverne que les méthodes servies par `_fallback_call`.
`generate`, `stream_generate`, `astream_generate` ont leur propre sentinelle
typée (`InferenceResponse.is_error`) ; `rerank_documents` calcule son défaut à
partir de la longueur de son entrée.
"""

import copy
from typing import Any, Dict, FrozenSet, Sized

# Un vide ici est une panne déguisée : on passe au moteur suivant, et on lève
# `InferenceError` si aucun ne sert.
EMPTY_IS_FAILURE: FrozenSet[str] = frozenset(
    {
        "get_text_embedding",
        "get_image_embedding",
        "get_text_embedding_clip",
        "get_character_embedding",
        "get_multimodal_late_interaction",
        "process_manga_page",
        "translate_manga_page",
        "inpaint_text_bubbles",
        "transform_image_to_anime",
        "transform_video_to_anime",
        "generate_image_description",
        "generate_video_description",
        "generate_soundscape",
        "clone_voice",
        "speech_to_speech",
        "estimate_depth",
        "generate_3d_scene",
    }
)

# Un vide ici est une réponse légitime (« aucun objet trouvé »), ou un
# remplissage documenté. La valeur est ce que rend la façade une fois tous les
# moteurs épuisés.
DEFAULT_WHEN_EXHAUSTED: Dict[str, Any] = {
    "detect_objects": [],
    "classify_image": {},
    "visual_rerank": [],
    "get_video_temporal_embeddings": [],
    "localize_video_actions": [],
    "get_diagnostics": {},
    "calculate_uncertainty": {},
    "calculate_visual_similarity": 0.0,
    # Remplissage DÉLIBÉRÉ : `inference_port` documente que l'absence de clé
    # "source" signale une preuve manquante, et `GuardrailService.
    # _is_model_verdict` s'en sert pour refaire le contrôle sémantique.
    "moderate_content": {"is_safe": True},
}

# Le premier indice de l'opérateur quand toute la chaîne a échoué.
FAILURE_HINT: Dict[str, str] = {
    "get_image_embedding": "impossible d'encoder cette image",
    "get_text_embedding": "impossible d'encoder ce texte",
    "get_text_embedding_clip": "la recherche texte sur cet espace est impossible",
    "get_character_embedding": "impossible d'encoder ce personnage",
    "process_manga_page": "impossible d'analyser cette planche",
    "translate_manga_page": "impossible de traduire cette planche",
    "inpaint_text_bubbles": "impossible de réincruster le texte traduit",
}


def is_empty(value: Any) -> bool:
    """La vacuité se mesure à la TAILLE, jamais à la véracité.

    `not value` serait faux ici : `calculate_visual_similarity` rend
    légitimement `0.0`, et `False` est une réponse booléenne valide.
    """
    return value is None or (isinstance(value, Sized) and len(value) == 0)


def default_for(method_name: str) -> Any:
    """Copie fraîche du défaut d'épuisement.

    Rendre l'objet de la table tel quel laisserait un appelant qui le mute
    empoisonner tous les appels suivants du process.
    """
    value = DEFAULT_WHEN_EXHAUSTED.get(method_name)
    return copy.deepcopy(value) if isinstance(value, (list, dict, set)) else value
```

- [ ] **Step 4: Run test to verify it passes**

```bash
"$PY" -m pytest tests/adapters/test_result_policy.py -v
```

Attendu : 16 passed (les deux `parametrize` comptent 6 + 7).

- [ ] **Step 5: Commit**

```bash
git add backend/adapters/inference/result_policy.py tests/adapters/test_result_policy.py
git -c core.autocrlf=false commit -m "feat(inference): declare, par methode, si un resultat vide est une reponse

Co-Authored-By: Claude Opus 5 (1M context) <noreply@anthropic.com>"
```

---

### Task 3: `_route` — un seul chemin, et le dégradé hors rotation

**Files:**
- Modify: `backend/core/domain/entities/ai_schemas.py:293-299`
- Modify: `backend/adapters/inference/fallback_adapter.py:95-103` (remplace `_get_ordered_adapters`), `:144-148`, `:221-225`, `:310-316`, `:468-472`, `:765`, `:809`
- Modify: `backend/adapters/inference/unified_inference_adapter.py:646-656` (docstring)
- Modify: `tests/adapters/test_fallback_health_ttl.py:91-118`
- Create: `tests/adapters/test_fallback_routing.py`

**Interfaces:**
- Consumes: rien des tâches précédentes.
- Produces: `FallbackInferenceAdapter._route(method_name: str) -> tuple[List[InferencePort], bool]` — les adaptateurs à essayer, et `True` si on sert depuis l'ensemble dégradé. `_get_ordered_adapters` **disparaît**. `InferenceMetadata.degraded: bool = False`.

**Contexte :** `_get_ordered_adapters` fait `online + offline` : il réordonne sans jamais exclure. Le docstring de `UnifiedInferenceAdapter._downgrade_if_model_unserved` affirme pourtant que dégrader « sort le moteur de la rotation ». Un brain qui 404 sur chaque génération est simplement mis en dernier — et reçoit tout le trafic dès qu'il est seul.

- [ ] **Step 1: Write the failing test**

Créer `tests/adapters/test_fallback_routing.py` :

```python
"""Le routage : un seul chemin, et le dégradé hors rotation.

`_get_ordered_adapters` faisait `online + offline` — il réordonnait sans
jamais exclure, contre ce qu'affirmait le docstring de
`UnifiedInferenceAdapter._downgrade_if_model_unserved`.
"""

from adapters.inference.fallback_adapter import FallbackInferenceAdapter
from core.domain.entities.ai_schemas import InferenceResponse
from core.ports.inference_port import InferencePort


class BaseFake(InferencePort):
    def __init__(self, name="Fake", online=True):
        super().__init__()
        self._name = name
        self._online = online
        self.calls = []

    def health_check(self) -> dict:
        return {"status": "online" if self._online else "offline"}

    def generate(self, prompt, system_prompt="sys", **kwargs):
        self.calls.append(prompt)
        return InferenceResponse(text=f"from {self._name}")

    def stream_generate(self, prompt, system_prompt="sys", **kwargs):  # noqa
        raise NotImplementedError

    def get_text_embedding(self, text):
        self.calls.append(text)
        return [1.0]


def test_degraded_engine_gets_no_traffic_while_a_healthy_one_serves():
    healthy = BaseFake("healthy", online=True)
    degraded = BaseFake("degraded", online=False)
    fb = FallbackInferenceAdapter([healthy, degraded])

    adapters, is_degraded = fb._route("generate")

    assert adapters == [healthy]
    assert is_degraded is False


def test_degraded_engine_still_serves_a_capability_no_healthy_engine_has():
    """Le filtrage est PAR APPEL. Un moteur sain qui n'implémente pas la
    méthode demandée ne doit pas faire disparaître le seul qui l'implémente."""

    class NoEmbeddings(BaseFake):
        pass

    class WithClip(BaseFake):
        def get_text_embedding_clip(self, text, model_id):
            return [0.5]

    healthy = NoEmbeddings("healthy", online=True)
    degraded = WithClip("degraded", online=False)
    fb = FallbackInferenceAdapter([healthy, degraded])

    adapters, is_degraded = fb._route("get_text_embedding_clip")

    assert adapters == [degraded]
    assert is_degraded is True


def test_all_degraded_still_serves_but_says_so():
    a = BaseFake("A", online=False)
    b = BaseFake("B", online=False)
    fb = FallbackInferenceAdapter([a, b])

    adapters, is_degraded = fb._route("generate")

    assert adapters == [a, b]
    assert is_degraded is True


def test_generate_marks_the_response_when_served_by_a_degraded_engine():
    fb = FallbackInferenceAdapter([BaseFake("only", online=False)])
    assert fb.generate("Q").metadata.degraded is True


def test_generate_does_not_mark_a_healthy_response():
    fb = FallbackInferenceAdapter([BaseFake("only", online=True)])
    assert fb.generate("Q").metadata.degraded is False


def test_degraded_routing_is_reported_to_observability():
    class _Obs:
        def __init__(self):
            self.errors = []
            self.inference_logs = []

        def log_error(self, error_type, message):
            self.errors.append({"type": error_type, "message": message})

        def log_inference(self, model_id, latency, tokens, metadata=None):
            self.inference_logs.append({"model_id": model_id})

    obs = _Obs()
    fb = FallbackInferenceAdapter([BaseFake("only", online=False)], obs_service=obs)
    fb.get_text_embedding("hi")
    assert any(e["type"] == "DegradedRouting" for e in obs.errors)


def test_rerank_documents_goes_through_the_capability_registry():
    """`rerank_documents` itérait `self.adapters` brut, sans passer par
    `_capabilities.for_method` — deux politiques de routage dans la même
    classe."""

    class NoRerank(BaseFake):
        pass

    class WithRerank(BaseFake):
        def rerank_documents(self, query, documents):
            self.calls.append(query)
            return [0.9, 0.1]

    silent = NoRerank("silent", online=True)
    ranker = WithRerank("ranker", online=True)
    fb = FallbackInferenceAdapter([silent, ranker])

    assert fb.rerank_documents("q", ["d1", "d2"]) == [0.9, 0.1]
    # Le moteur qui n'implémente pas la méthode n'a jamais été appelé.
    assert silent.calls == []
```

- [ ] **Step 2: Run test to verify it fails**

```bash
"$PY" -m pytest tests/adapters/test_fallback_routing.py -v
```

Attendu : `AttributeError: 'FallbackInferenceAdapter' object has no attribute '_route'` sur les six premiers, et le septième échoue sur `metadata.degraded` inexistant.

- [ ] **Step 3: Add the `degraded` field to `InferenceMetadata`**

Dans `backend/core/domain/entities/ai_schemas.py`, la classe `InferenceMetadata` devient :

```python
class InferenceMetadata(BaseModel):
    """Metadata for an inference call, including token logprobs and usage statistics."""

    logprobs: Optional[List[TokenLogProb]] = None
    usage: Optional[Dict[str, int]] = None
    thinking: Optional[str] = None
    diagnostics: Optional[Dict[str, Any]] = None
    degraded: bool = Field(
        default=False,
        description=(
            "Vrai quand l'orchestrateur n'avait plus aucun moteur sain et a servi "
            "depuis l'ensemble dégradé. La réponse est réelle, mais produite par un "
            "moteur qui s'est lui-même déclaré malade."
        ),
    )
```

`Field` est déjà importé en tête de fichier.

- [ ] **Step 4: Replace `_get_ordered_adapters` with `_route`**

Dans `backend/adapters/inference/fallback_adapter.py`, supprimer `_get_ordered_adapters` (`:95-103`) et écrire à la place :

```python
    def _route(self, method_name: str) -> tuple[List[InferencePort], bool]:
        """Adaptateurs à essayer pour `method_name`, et si on sert en dégradé.

        Un moteur qui s'est déclaré `degraded` ou `offline` ne reçoit plus de
        trafic tant qu'un moteur SAIN sert la même méthode. C'est ce que le
        docstring de `UnifiedInferenceAdapter._downgrade_if_model_unserved`
        affirmait déjà, et que le tri `online + offline` d'avant ne faisait
        pas : il mettait le moteur malade en dernier, donc lui donnait tout le
        trafic dès qu'il était seul.

        Le filtrage est PAR APPEL : un moteur sain qui n'implémente pas la
        méthode demandée ne doit pas faire disparaître le seul qui
        l'implémente. Si plus rien de sain ne reste, on sert quand même — mais
        en le disant.

        `_refresh_health_if_stale` a son propre filet : si AUCUN moteur ne
        s'est déclaré sain, il admet tout le monde dans `_online_adapters`
        (`:89-91`) pour ne jamais laisser la liste de routage vide. Ce filet
        est correct pour lui-même, mais s'y fier ici masquerait justement le
        cas qu'on veut détecter : `_online_adapters` contiendrait alors tout
        le monde, et on ne verrait jamais le dégradé total. `_cached_statuses`
        n'est pas repeint par ce filet : on s'en sert pour savoir si un moteur
        est *réellement* en ligne avant de faire confiance à
        `_online_adapters`.

        L'exclusion est STRICTE, délibérément : un moteur `degraded` ne
        reprend pas de trafic tant qu'un autre se déclare sain — même si ce
        sain vient d'échouer À CET APPEL. Le prix, c'est une fenêtre
        d'aveuglement : la santé est en cache `_health_ttl` secondes (10s par
        défaut), donc entre deux sondes, un moteur qui répond "online" mais
        échoue en réalité à chaque appel (le cas même que
        `UnifiedInferenceAdapter._downgrade_if_model_unserved` documente :
        sonde "online", génération 404) absorbe tout le trafic sans repli
        possible sur le dégradé. `_report_failure` réduit cette fenêtre : un
        échec à l'appel invalide le cache de santé (`_last_health_ts = None`),
        donc le `_route` suivant resonde immédiatement au lieu d'attendre la
        fin du TTL.
        """
        candidates = self._capabilities.for_method(method_name) or self.adapters
        self._refresh_health_if_stale()
        genuinely_online = any(
            s.get("status") == "online" for s in self._cached_statuses
        )
        healthy = (
            [a for a in candidates if a in self._online_adapters]
            if genuinely_online
            else []
        )
        if healthy:
            return healthy, False
        if candidates and self.obs_service:
            self.obs_service.log_error(
                error_type="DegradedRouting",
                message=(
                    f"Aucun moteur sain pour {method_name} : "
                    "service assuré depuis l'ensemble dégradé."
                ),
            )
        return list(candidates), True
```

**Le prix de l'exclusion stricte, et sa contrepartie.** Avant `_route`, un
moteur offline restait essayé en dernier recours quand le sain échouait à
l'appel — l'exclusion stricte supprime ce filet-là sans le remplacer : les
six boucles n'itèrent plus que sur `healthy`. Deux volets remboursent la
fenêtre d'aveuglement que ça ouvre, plutôt que de rouvrir l'exclusion :

1. `_report_failure` (l'entonnoir unique des échecs à l'appel, exception ou
   résultat vide/`is_error`) pose `self._last_health_ts = None` sous
   `self._health_lock` — le `_route` suivant resonde immédiatement au lieu
   d'attendre la fin du TTL.
2. Le TTL par défaut (`FALLBACK_HEALTH_TTL_SECONDS`, `__init__`) passe de
   30 s à 10 s — il ne borne plus que la détection d'un moteur qui *guérit*,
   le volet 1 couvrant le cas aigu.

- [ ] **Step 5: Route every caller through `_route`**

Six sites appelaient `_get_ordered_adapters` ou filtraient à la main. Chacun devient un appel à `_route` :

1. `generate` (`:144-148`) — remplacer les quatre lignes `capable_adapters = …` / `ordered_adapters = self._get_ordered_adapters(capable_adapters)` par :

   ```python
        ordered_adapters, degraded = self._route("generate")
   ```

2. `stream_generate` (`:221-225`) — idem avec `self._route("stream_generate")`.

3. `astream_generate` (`:310-316`) — la version async doit garder le passage par un thread, le rafraîchissement de santé faisant des appels réseau :

   ```python
        ordered_adapters, degraded = await asyncio.to_thread(
            self._route, "stream_generate"
        )
   ```

   (`"stream_generate"` et non `"astream_generate"` : c'est la clé de capacité qu'utilisait déjà le code.)

4. `_fallback_call` (`:468-472`) — idem avec `self._route(method_name)`.

5. `rerank_documents` (`:765`) — remplacer `ordered_adapters = self._get_ordered_adapters(self.adapters)` par `ordered_adapters, _ = self._route("rerank_documents")`. **C'est ce qui ferme la divergence de routage** : la méthode passait auparavant à côté du registre de capacités.

6. `generate_structured` (`:809`) — idem avec `self._route("generate_structured")`.

**Un effet de bord à surveiller sur ce sixième site.** `generate_structured`
testait `hasattr(adapter, "generate_structured")`, ce qui est **toujours vrai** :
le port en fournit une implémentation concrète (`inference_port.py:142-171`) qui
passe par `self.generate`. Tous les adaptateurs étaient donc essayés. Après
bascule sur `_route`, seuls ceux qui **redéfinissent** la méthode le sont — dès
qu'au moins un la redéfinit. En prod la chaîne est `[brain_api, google_genai,
unified]` et les trois la redéfinissent, donc aucun changement ; si aucun ne la
redéfinit, `_route` retombe sur `self.adapters` et le comportement d'avant est
conservé. Lancer `tests/adapters/test_fallback_structured.py` juste après cette
substitution : si un double du test ne redéfinit pas la méthode, **rapporter**
plutôt que d'écraser le test.

- [ ] **Step 6: Mark the degraded responses**

Dans `generate`, juste avant le `return result` du chemin de succès (`:197`) :

```python
                if degraded:
                    result = result.model_copy(
                        update={
                            "metadata": result.metadata.model_copy(
                                update={"degraded": True}
                            )
                        }
                    )
                return result
```

`model_copy` plutôt qu'une affectation : le modèle appartient à l'adaptateur appelé, et rien ne garantit qu'il ne soit pas figé.

Dans `stream_generate`, marquer **le premier chunk seulement** — marquer chaque chunk d'un flux serait du bruit. Juste avant la définition de `success_gen` (`:257`) :

```python
                    if degraded:
                        first_chunk = first_chunk.model_copy(
                            update={
                                "metadata": first_chunk.metadata.model_copy(
                                    update={"degraded": True}
                                )
                            }
                        )
```

Faire la même chose dans `astream_generate`, juste avant `yield first_chunk` (`:342`).

- [ ] **Step 7: Make the `unified` docstring true**

Dans `backend/adapters/inference/unified_inference_adapter.py`, dans le docstring de `_downgrade_if_model_unserved`, remplacer la phrase finale :

```text
        "online", so degrading here takes the engine out of rotation instead of
        sending it traffic it cannot serve.
```

par :

```text
        "online", so degrading here takes the engine out of rotation whenever a
        healthy engine can serve the same method. Until 2026-08-10 that was a
        claim this file made and `FallbackInferenceAdapter` did not honour: its
        ordering was `online + offline`, which merely put the sick engine LAST
        and therefore handed it every request as soon as it was alone.
```

- [ ] **Step 8: Update the two TTL tests that drove the old helper**

Dans `tests/adapters/test_fallback_health_ttl.py`, `test_recovered_adapter_rejoins_online_segment_after_ttl` (`:91-104`) devient :

```python
def test_recovered_adapter_rejoins_online_segment_after_ttl():
    clock = FakeClock()
    a = SpyAdapter("A", online=True)
    b = SpyAdapter("B", online=False)  # offline at init
    fb = FallbackInferenceAdapter([a, b], health_ttl=30.0, clock=clock)
    # At init, only A is healthy -> B is out of rotation entirely.
    assert fb._route("generate") == ([a], False)
    assert b not in fb._online_adapters

    b._online = True  # B recovers
    clock.advance(31.0)  # cross the TTL boundary
    adapters, degraded = fb._route("generate")
    assert set(adapters) == {a, b}  # both online now
    assert degraded is False
    assert b in fb._online_adapters
```

et `test_failed_adapter_drops_to_offline_segment_after_ttl` (`:107-118`) devient :

```python
def test_failed_adapter_is_dropped_from_routing_after_ttl():
    """Changement délibéré du 2026-08-10 : un moteur malade ne reçoit plus de
    trafic tant qu'un moteur sain sert la même méthode. Avant, l'ordre
    `online + offline` le mettait simplement en dernier."""
    clock = FakeClock()
    a = SpyAdapter("A", online=True)
    b = SpyAdapter("B", online=True)
    fb = FallbackInferenceAdapter([a, b], health_ttl=30.0, clock=clock)
    assert b in fb._online_adapters

    b._online = False  # B dies
    clock.advance(31.0)
    assert fb._route("generate") == ([a], False)
    assert b not in fb._online_adapters
```

Mettre aussi à jour le docstring de tête du fichier (`:3-5`) : « Routing (`_online_adapters`) » devient « Routing (`_route`) ».

- [ ] **Step 9: Run the tests**

```bash
"$PY" -m pytest tests/adapters/test_fallback_routing.py tests/adapters/test_fallback_health_ttl.py -v
```

Attendu : tout vert.

```bash
"$PY" -m pytest tests/adapters/ tests/api/ -q
```

Attendu : aucune régression. Si un test hors de ces fichiers casse, ne pas l'écraser : lire ce qu'il affirme et rapporter avant de le modifier.

- [ ] **Step 10: Commit**

```bash
git add backend/core/domain/entities/ai_schemas.py backend/adapters/inference/fallback_adapter.py backend/adapters/inference/unified_inference_adapter.py tests/adapters/test_fallback_routing.py tests/adapters/test_fallback_health_ttl.py
git -c core.autocrlf=false commit -m "fix(inference): un moteur degrade ne recoit plus de trafic s'il en reste un sain

Le docstring de _downgrade_if_model_unserved affirmait deja que degrader
sortait le moteur de la rotation. L'ordre online+offline ne faisait que le
mettre en dernier, donc lui donnait tout le trafic des qu'il etait seul.

Co-Authored-By: Claude Opus 5 (1M context) <noreply@anthropic.com>"
```

---

### Task 4: `_attempt` + `_fallback_call` — le vide cesse d'être un succès

**Files:**
- Modify: `backend/adapters/inference/fallback_adapter.py:467-510` (`_fallback_call`), `:512-734` (les façades)
- Create: `tests/adapters/test_fallback_result_contract.py`

**Interfaces:**
- Consumes: `result_policy.{EMPTY_IS_FAILURE, FAILURE_HINT, is_empty, default_for}` (Task 2), `_route` (Task 3).
- Produces: `FallbackInferenceAdapter._attempt(adapter, method_name, args, kwargs, *, empty_is_failure, validate=None) -> Outcome`, où `Outcome` est un `NamedTuple` `(ok: bool, value: Any, error: str)`.

- [ ] **Step 1: Write the failing test**

Créer `tests/adapters/test_fallback_result_contract.py` :

```python
"""Un moteur muet ne doit pas gagner la course contre un moteur qui marche.

`_fallback_call` s'arrêtait au premier résultat non-`None`. Un `[]` comptait
donc pour une réponse, la chaîne s'arrêtait, et les gardes « échoue fort » des
façades levaient trop tard — quand le repli n'avait déjà plus lieu.
"""

import pytest
from adapters.inference.fallback_adapter import FallbackInferenceAdapter
from core.domain.entities.ai_schemas import InferenceResponse
from core.domain.exceptions import InferenceError
from core.ports.inference_port import InferenceNotImplementedError, InferencePort


class BaseFake(InferencePort):
    def __init__(self, name="Fake", online=True):
        super().__init__()
        self._name = name
        self._online = online
        self.calls = []

    def health_check(self) -> dict:
        return {"status": "online" if self._online else "offline"}

    def generate(self, prompt, system_prompt="sys", **kwargs):  # pragma: no cover
        raise NotImplementedError

    def stream_generate(self, prompt, system_prompt="sys", **kwargs):  # noqa
        raise NotImplementedError

    def get_text_embedding(self, text):  # pragma: no cover
        raise NotImplementedError


class _Obs:
    def __init__(self):
        self.errors = []
        self.inference_logs = []

    def log_error(self, error_type, message):
        self.errors.append({"type": error_type, "message": message})

    def log_inference(self, model_id, latency, tokens, metadata=None):
        self.inference_logs.append({"model_id": model_id, "metadata": metadata})


# === le défaut central : un vide arrêtait la chaîne ==========================


def test_an_empty_embedding_no_longer_wins_the_race():
    class Mute(BaseFake):
        def get_text_embedding(self, text):
            self.calls.append(text)
            return []          # HTTP 200, corps inattendu

    class Working(BaseFake):
        def get_text_embedding(self, text):
            self.calls.append(text)
            return [0.1, 0.2]

    mute, working = Mute("mute"), Working("working")
    fb = FallbackInferenceAdapter([mute, working])

    assert fb.get_text_embedding("hi") == [0.1, 0.2]
    assert mute.calls == ["hi"]      # il a bien été essayé
    assert working.calls == ["hi"]   # et le suivant l'a été aussi


def test_an_empty_image_embedding_no_longer_wins_the_race():
    class Mute(BaseFake):
        def get_image_embedding(self, image_data, model_id=None):
            return []

    class Working(BaseFake):
        def get_image_embedding(self, image_data, model_id=None):
            return [0.3]

    fb = FallbackInferenceAdapter([Mute("mute"), Working("working")])
    assert fb.get_image_embedding(b"img") == [0.3]


def test_an_empty_manga_page_no_longer_wins_the_race():
    class Mute(BaseFake):
        def process_manga_page(self, image_data):
            return {}

    class Working(BaseFake):
        def process_manga_page(self, image_data):
            return {"status": "ok", "text": []}

    fb = FallbackInferenceAdapter([Mute("mute"), Working("working")])
    assert fb.process_manga_page(b"img") == {"status": "ok", "text": []}


def test_every_engine_empty_raises_with_the_method_name():
    class Mute(BaseFake):
        def get_text_embedding(self, text):
            return []

    fb = FallbackInferenceAdapter([Mute("a"), Mute("b")])
    with pytest.raises(InferenceError, match="get_text_embedding"):
        fb.get_text_embedding("hi")


# === le vide légitime reste légitime =========================================


def test_no_objects_found_is_an_answer_and_stops_the_chain():
    class NoneFound(BaseFake):
        def detect_objects(self, image_data, candidate_queries, model_id=None):
            self.calls.append("asked")
            return []

    class WouldFind(BaseFake):
        def detect_objects(self, image_data, candidate_queries, model_id=None):
            self.calls.append("asked")
            return [{"label": "person"}]

    first, second = NoneFound("first"), WouldFind("second")
    fb = FallbackInferenceAdapter([first, second])

    assert fb.detect_objects(b"img", ["person"]) == []
    assert second.calls == []   # « aucun objet » est une réponse, pas une panne


def test_a_zero_similarity_is_an_answer_not_a_void():
    class Distant(BaseFake):
        def calculate_visual_similarity(self, query, item_id, media_type):
            return 0.0

    class Never(BaseFake):
        def calculate_visual_similarity(self, query, item_id, media_type):
            raise AssertionError("le moteur suivant n'aurait pas dû être consulté")

    fb = FallbackInferenceAdapter([Distant("d"), Never("n")])
    assert fb.calculate_visual_similarity("q", "i", "anime") == 0.0


def test_moderation_filler_survives_exhaustion_without_a_source_key():
    class Down(BaseFake):
        def moderate_content(self, text, categories):
            raise RuntimeError("brain down")

    fb = FallbackInferenceAdapter([Down("a")])
    verdict = fb.moderate_content("texte", ["nsfw"])
    assert verdict == {"is_safe": True}
    assert "source" not in verdict   # preuve manquante, pas bonne nouvelle


def test_the_exhaustion_default_is_a_fresh_object_each_time():
    class Down(BaseFake):
        def classify_image(self, image_data, candidate_labels, model_id=None):
            raise RuntimeError("x")

    fb = FallbackInferenceAdapter([Down("a")])
    first = fb.classify_image(b"img", ["cat"])
    first["poisoned"] = True
    assert fb.classify_image(b"img", ["cat"]) == {}


# === une capacité absente n'est pas une panne ================================


def test_not_implemented_is_not_reported_as_an_engine_failure():
    """`GoogleGenAIAdapter.generate` lève `InferenceNotImplementedError` dès que
    le client n'a pas de credentials — c'est-à-dire à chaque appel dans tout
    environnement sans clé Gemini. Compté comme une panne de moteur, ça noyait
    les vraies."""
    obs = _Obs()

    class NoCredentials(BaseFake):
        def get_diagnostics(self, prompt, completion):
            raise InferenceNotImplementedError("client non initialisé")

    class Working(BaseFake):
        def get_diagnostics(self, prompt, completion):
            return {"attention_map": []}

    fb = FallbackInferenceAdapter(
        [NoCredentials("gemini"), Working("brain")], obs_service=obs
    )
    assert fb.get_diagnostics("p", "c") == {"attention_map": []}
    assert obs.errors == []


def test_a_real_crash_is_still_reported():
    obs = _Obs()

    class Broken(BaseFake):
        def get_diagnostics(self, prompt, completion):
            raise RuntimeError("segfault")

    class Working(BaseFake):
        def get_diagnostics(self, prompt, completion):
            return {"attention_map": []}

    fb = FallbackInferenceAdapter([Broken("a"), Working("b")], obs_service=obs)
    fb.get_diagnostics("p", "c")
    assert any(e["type"] == "InferenceAdapterFailure" for e in obs.errors)
```

- [ ] **Step 2: Run test to verify it fails**

```bash
"$PY" -m pytest tests/adapters/test_fallback_result_contract.py -v
```

Attendu : rouges sur `test_an_empty_embedding_no_longer_wins_the_race`, `test_an_empty_image_embedding_no_longer_wins_the_race`, `test_an_empty_manga_page_no_longer_wins_the_race`, `test_the_exhaustion_default_is_a_fresh_object_each_time`, `test_not_implemented_is_not_reported_as_an_engine_failure`. Les autres sont déjà verts et servent de garde-fous.

- [ ] **Step 3: Write `_attempt` and rewrite `_fallback_call`**

En tête de `fallback_adapter.py`, ajouter :

```python
from typing import Any, Callable, Dict, List, NamedTuple, Optional

from adapters.inference.result_policy import (
    EMPTY_IS_FAILURE,
    FAILURE_HINT,
    default_for,
    is_empty,
)
```

Puis, au niveau module (juste après le `logger`) :

```python
class Outcome(NamedTuple):
    """Issue d'un appel à UN adaptateur : servi, ou pas — et pourquoi."""

    ok: bool
    value: Any = None
    error: str = ""
```

Remplacer intégralement `_fallback_call` (`:467-510`) par :

```python
    def _attempt(
        self,
        adapter: InferencePort,
        method_name: str,
        args: tuple,
        kwargs: dict,
        *,
        empty_is_failure: bool,
        validate: Optional[Callable[[Any], bool]] = None,
    ) -> Outcome:
        """Appelle UN adaptateur et classe l'issue, une fois pour toutes.

        C'est le seul endroit où l'on décide si une exception est une panne ou
        une capacité absente, et si un résultat vide est une réponse. Les six
        boucles d'avant en décidaient chacune à sa façon : `_fallback_call`
        traitait `InferenceNotImplementedError` en `debug`, tandis que
        `generate`, `rerank_documents` et `generate_structured` la recevaient
        dans un `except Exception` nu et la remontaient en `❌ CRASH` avec une
        alerte d'observabilité.
        """
        method = getattr(adapter, method_name, None)
        if method is None or not callable(method):
            return Outcome(False)

        start_time = time.time()
        try:
            value = method(*args, **kwargs)
        except (InferenceNotImplementedError, NotImplementedError) as e:
            # Capacité absente : ce n'est pas une panne de ce moteur.
            logger.debug(
                "⚙️ [Fallback] %s.%s n'implémente pas cette capacité : %s",
                adapter.__class__.__name__,
                method_name,
                e,
            )
            return Outcome(False, error=str(e))
        except Exception as e:  # noqa: BLE001 - on reporte puis on passe au suivant
            self._report_failure(
                adapter, method_name, f"CRASH: {e}", time.time() - start_time
            )
            return Outcome(False, error=str(e))

        latency = time.time() - start_time

        # `None` a toujours été un échec, pour toute méthode.
        if value is None:
            self._report_failure(adapter, method_name, "Résultat None", latency)
            return Outcome(False, error="Résultat None")

        # Un vide de TAILLE nulle n'est une panne que là où la table le déclare.
        if empty_is_failure and is_empty(value):
            self._report_failure(adapter, method_name, "Résultat vide", latency)
            return Outcome(False, error="Résultat vide")

        if validate is not None and not validate(value):
            self._report_failure(adapter, method_name, "Résultat invalide", latency)
            return Outcome(False, error="Résultat invalide")

        logger.info(
            "✅ [Fallback] %s.%s success in %.2fs",
            adapter.__class__.__name__,
            method_name,
            latency,
        )
        return Outcome(True, value)

    def _fallback_call(
        self,
        method_name: str,
        *args,
        validate: Optional[Callable[[Any], bool]] = None,
        **kwargs,
    ):
        """Essaie les moteurs dans l'ordre, et rend le premier qui SERT.

        « Sert » se lit dans `result_policy` : pour dix-sept méthodes, un
        résultat vide est une panne déguisée et la chaîne continue ; pour les
        autres, un vide est une réponse et la chaîne s'arrête.
        """
        adapters, _degraded = self._route(method_name)
        empty_is_failure = method_name in EMPTY_IS_FAILURE
        last_error = ""
        for adapter in adapters:
            outcome = self._attempt(
                adapter,
                method_name,
                args,
                kwargs,
                empty_is_failure=empty_is_failure,
                validate=validate,
            )
            if outcome.ok:
                if last_error:
                    logger.warning(
                        "⚠️ [Fallback] %s a pris le relais pour %s après un échec. "
                        "Dernière raison : %s",
                        adapter.__class__.__name__,
                        method_name,
                        last_error,
                    )
                return outcome.value
            if outcome.error:
                last_error = outcome.error

        if empty_is_failure:
            hint = FAILURE_HINT.get(method_name)
            raise InferenceError(
                f"Aucun moteur d'inférence n'a servi {method_name}"
                + (f" : {hint}" if hint else "")
                + f". Dernière erreur : {last_error or 'aucune'}."
            )
        return default_for(method_name)
```

- [ ] **Step 4: Collapse the facades onto the policy**

Les vingt-sept méthodes de façade (`:512-734`) perdent leurs défauts écrits à la main et leurs six blocs `raise InferenceError` : la table les porte désormais. Les remplacer par des appels nus. Exemples représentatifs — appliquer le même traitement à chacune :

```python
    # --- Text Modality ---
    def get_text_embedding(self, text: str) -> List[float]:
        return self._fallback_call("get_text_embedding", text)

    def moderate_content(self, text: str, categories: List[str]) -> Dict[str, Any]:
        return self._fallback_call("moderate_content", text, categories)

    # --- Vision Modality ---
    def get_image_embedding(
        self, image_data: bytes, model_id: Optional[str] = None
    ) -> List[float]:
        """Une panne se lève, elle ne se déguise pas en `[]` — et le repli a
        lieu AVANT la levée : voir `result_policy.EMPTY_IS_FAILURE`."""
        return self._fallback_call("get_image_embedding", image_data, model_id)

    def detect_objects(
        self,
        image_data: bytes,
        candidate_queries: List[str],
        model_id: Optional[str] = None,
    ) -> List[Dict]:
        return self._fallback_call(
            "detect_objects", image_data, candidate_queries, model_id
        )
```

**La liste exhaustive des façades à réduire à un appel nu** — aucune ne garde de `or …` ni de `raise` écrit à la main :

`get_text_embedding`, `moderate_content`, `get_diagnostics`, `get_image_embedding`, `get_text_embedding_clip`, `get_character_embedding`, `classify_image`, `detect_objects`, `get_video_temporal_embeddings`, `localize_video_actions`, `transform_image_to_anime`, `transform_video_to_anime`, `process_manga_page`, `translate_manga_page`, `inpaint_text_bubbles`, `generate_image_description`, `generate_video_description`, `visual_rerank`, `get_multimodal_late_interaction`, `generate_soundscape`, `clone_voice`, `speech_to_speech`, `estimate_depth`, `generate_3d_scene`.

Garder les docstrings existants — ils expliquent _pourquoi_ une panne se lève au lieu de se déguiser, et cette raison ne change pas. Ajouter seulement, dans les six qui levaient à la main, la phrase « et le repli a lieu AVANT la levée », comme dans l'exemple `get_image_embedding` ci-dessus.

**Deux façades gardent une ligne de traitement au point d'appel.**

`calculate_visual_similarity` — le cast survit, car un adaptateur peut rendre un `int` là où le port promet un `float` (`test_calculate_visual_similarity_casts_to_float`). Elle ne peut pas recevoir `None` : `default_for` rend `0.0` pour elle.

```python
    def calculate_visual_similarity(
        self, query: str, item_id: str, media_type: str
    ) -> float:
        res = self._fallback_call(
            "calculate_visual_similarity", query, item_id, media_type
        )
        return float(res)
```

`calculate_uncertainty` — le bloc de cache des logprobs reste **inchangé et prioritaire** sur la chaîne de repli ; seule la dernière ligne perd son `or {}` :

```python
    def calculate_uncertainty(self, prompt: str, completion: str) -> Dict[str, float]:
        if self._last_completion == completion and self._last_logprobs:
            logprobs = [
                lp.logprob for lp in self._last_logprobs if lp.logprob is not None
            ]
            if logprobs:
                import numpy as np  # noqa: E402

                avg_entropy = -sum(logprobs) / len(logprobs)
                confidence = max(0.0, min(1.0, 1.0 - (avg_entropy / 10.8)))
                perplexity = float(np.exp(avg_entropy))
                logger.info(
                    "📊 FallbackInferenceAdapter: Using real logprobs from cache."
                )
                return {
                    "entropy": round(avg_entropy, 4),
                    "perplexity": round(perplexity, 4),
                    "confidence": round(confidence, 4),
                }
        return self._fallback_call("calculate_uncertainty", prompt, completion)
```

- [ ] **Step 5: Run the tests**

```bash
"$PY" -m pytest tests/adapters/test_fallback_result_contract.py tests/adapters/test_fallback_adapter.py -v
```

Attendu : tout vert. `test_get_image_embedding_raises_when_the_only_backend_returns_an_empty_vector` et ses jumelles étaient déjà verts par les gardes des façades ; ils doivent le rester par la table.

```bash
"$PY" -m pytest tests/adapters/ tests/api/ tests/core/ -q
```

Attendu : aucune régression.

- [ ] **Step 6: Commit**

```bash
git add backend/adapters/inference/fallback_adapter.py tests/adapters/test_fallback_result_contract.py
git -c core.autocrlf=false commit -m "fix(inference): un moteur qui rend du vide ne gagne plus contre un moteur qui marche

_fallback_call s'arretait au premier resultat non-None, donc un [] comptait
pour une reponse. Les gardes 'echoue fort' des facades levaient apres coup,
quand le repli n'avait deja plus lieu.

Co-Authored-By: Claude Opus 5 (1M context) <noreply@anthropic.com>"
```

---

### Task 5: les trois boucles restantes rejoignent le pilote

**Files:**
- Modify: `backend/adapters/inference/fallback_adapter.py` — `generate`, `rerank_documents`, `generate_structured`
- Modify: `tests/adapters/test_fallback_result_contract.py` (ajouts)

**Interfaces:**
- Consumes: `_attempt` et `Outcome` (Task 4), `_route` (Task 3).
- Produces: aucune nouvelle interface publique.

**Contexte :** après la Task 4, `generate`, `rerank_documents` et `generate_structured` gardent leur `except Exception` nu, donc remontent encore `InferenceNotImplementedError` en `❌ CRASH`.

- [ ] **Step 1: Write the failing test**

Ajouter à la fin de `tests/adapters/test_fallback_result_contract.py` :

```python
# === generate / rerank / structured : même classement des issues =============


def test_generate_does_not_alert_on_a_missing_capability():
    obs = _Obs()

    class NoCredentials(BaseFake):
        def generate(self, prompt, system_prompt="sys", **kwargs):
            raise InferenceNotImplementedError("Google GenAI client not initialized")

    class Working(BaseFake):
        def generate(self, prompt, system_prompt="sys", **kwargs):
            return InferenceResponse(text="ok")

    fb = FallbackInferenceAdapter(
        [NoCredentials("gemini"), Working("brain")], obs_service=obs
    )
    assert fb.generate("Q").text == "ok"
    assert obs.errors == []


def test_rerank_does_not_alert_on_a_missing_capability():
    obs = _Obs()

    class NoRerank(BaseFake):
        def rerank_documents(self, query, documents):
            raise InferenceNotImplementedError("pas de reranker ici")

    class Working(BaseFake):
        def rerank_documents(self, query, documents):
            return [0.9, 0.1]

    fb = FallbackInferenceAdapter([NoRerank("a"), Working("b")], obs_service=obs)
    assert fb.rerank_documents("q", ["d1", "d2"]) == [0.9, 0.1]
    assert obs.errors == []


def test_structured_does_not_alert_on_a_missing_capability():
    obs = _Obs()

    class NoStructured(BaseFake):
        def generate_structured(
            self, prompt, response_model, system_prompt="sys", max_retries=3
        ):
            raise InferenceNotImplementedError("pas de mode structuré")

    class Working(BaseFake):
        def generate_structured(
            self, prompt, response_model, system_prompt="sys", max_retries=3
        ):
            return {"ok": True}

    fb = FallbackInferenceAdapter([NoStructured("a"), Working("b")], obs_service=obs)
    assert fb.generate_structured("p", dict) == {"ok": True}
    assert obs.errors == []
```

- [ ] **Step 2: Run test to verify it fails**

```bash
"$PY" -m pytest tests/adapters/test_fallback_result_contract.py -k missing_capability -v
```

Attendu : trois rouges, chacun sur `assert obs.errors == []`.

- [ ] **Step 3: Migrate `rerank_documents`**

Remplacer le corps de la boucle (`:759-798`) par :

```python
    def rerank_documents(self, query: str, documents: List[str]) -> List[float]:
        """Ré-ordonne les documents avec repli si nécessaire.

        Le contrôle de longueur reste DANS la boucle : un score de mauvaise
        taille doit faire tomber sur le moteur suivant, pas sortir de la
        chaîne.
        """
        if not documents:
            return []

        scores = self._fallback_call(
            "rerank_documents",
            query,
            documents,
            validate=lambda s: len(s) == len(documents),
        )
        if scores is None:
            logger.warning(
                "⚠️ Tous les rerankers ont échoué. Repli sur un score neutre (0.0)."
            )
            return [0.0] * len(documents)
        return scores
```

`rerank_documents` n'est ni dans `EMPTY_IS_FAILURE` ni dans `DEFAULT_WHEN_EXHAUSTED` : `_fallback_call` rend donc `None` à l'épuisement, et la méthode fournit son défaut calculé.

- [ ] **Step 4: Migrate `generate_structured`**

Remplacer le corps (`:800-848`) par :

```python
    def generate_structured(
        self,
        prompt: str,
        response_model: type,
        system_prompt: str = "Tu es un expert en extraction de données structurées.",
        max_retries: int = 3,
    ) -> Any:
        """Génération structurée avec repli."""
        result = self._fallback_call(
            "generate_structured", prompt, response_model, system_prompt, max_retries
        )
        if result is None:
            raise InferenceError(
                "Échec critique : aucun adaptateur n'a servi la génération "
                "structurée."
            )
        return result
```

**Attention** : ce chemin levait un `Exception` nu. `InferenceError` en est une sous-classe pour tout appelant qui écrit `except Exception`, mais un test qui attend `Exception` **exactement** casserait. Vérifier `tests/adapters/test_fallback_structured.py` avant de commiter, et rapporter si un test attend autre chose plutôt que de l'écraser.

- [ ] **Step 5: Migrate `generate`**

`generate` garde son corps propre — sa sentinelle est `InferenceResponse.is_error`, pas la vacuité — mais son `except Exception` nu doit laisser passer la capacité absente. Insérer, **avant** le `except Exception as e` (`:199`) :

```python
            except (InferenceNotImplementedError, NotImplementedError) as e:
                # Capacité absente : moteur suivant, sans alerte de panne.
                logger.debug(
                    "⚙️ [Fallback] %s.generate n'implémente pas cette capacité : %s",
                    adapter_name,
                    e,
                )
                last_error = str(e)
                continue
```

Appliquer la même insertion dans `stream_generate` (avant `:279`) et `astream_generate` (avant `:363`), en adaptant le nom de méthode dans le message.

- [ ] **Step 6: Run the tests**

```bash
"$PY" -m pytest tests/adapters/test_fallback_result_contract.py tests/adapters/test_fallback_adapter.py \
  tests/adapters/test_fallback_structured.py tests/adapters/test_fallback_capability_delegation.py \
  tests/adapters/test_async_stream.py -v
```

Attendu : tout vert.

```bash
"$PY" -m pytest tests/adapters/ tests/api/ tests/core/ -q
```

- [ ] **Step 7: Commit**

```bash
git add backend/adapters/inference/fallback_adapter.py tests/adapters/test_fallback_result_contract.py
git -c core.autocrlf=false commit -m "fix(inference): une capacite absente n'est plus comptee comme une panne moteur

GoogleGenAIAdapter.generate leve InferenceNotImplementedError des que le
client n'a pas de credentials. Trois chemins la recevaient dans un except
Exception nu et la remontaient en CRASH avec alerte, a chaque appel.

Co-Authored-By: Claude Opus 5 (1M context) <noreply@anthropic.com>"
```

---

### Task 6: `BrainAPIAdapter._post` — le `raise_for_status` manquant

**Files:**
- Modify: `backend/adapters/inference/brain_api_adapter.py`
- Create: `tests/adapters/test_brain_api_http_status.py`

**Interfaces:**
- Consumes: rien des tâches précédentes.
- Produces: `BrainAPIAdapter._post(path: str, body: dict, key: Optional[str] = None, *, what: str) -> Any` et `BrainAPIAdapter._b64(data: bytes) -> str`.

**Contexte :** `safe_http_request` ne vérifie jamais le code de retour, et `brain_api_adapter` n'appelle `raise_for_status()` nulle part. Un brain qui répond **404** — l'incident « tag non baké » vu du côté web — traverse jusqu'à `data["text"]` et ressort en `KeyError`, indiscernable d'un changement de format côté serveur.

**Le piège de cette tâche :** les tests brain existants montent leurs réponses en `Mock`. `mock_res.raise_for_status()` rend alors un `Mock` et ne lève **jamais** — le garde-fou serait livré inerte et vert. Les tests ci-dessous utilisent de vraies `httpx.Response`.

- [ ] **Step 1: Write the failing test**

Créer `tests/adapters/test_brain_api_http_status.py` :

```python
"""Un brain qui répond 404 doit le dire, pas produire un KeyError fortuit.

`safe_http_request` rend la réponse telle quelle sans vérifier le code, et
`brain_api_adapter` n'appelait `raise_for_status()` nulle part : un 404 —
exactement ce que produisait le tag de modèle non baké en prod — traversait
jusqu'à `data["text"]`.

Ces tests montent de VRAIES `httpx.Response`. Un `Mock` rendrait un `Mock` sur
`raise_for_status()` sans jamais lever, et le garde-fou passerait pour vert
tout en étant inerte.
"""

from unittest.mock import patch

import httpx
import pytest
from adapters.inference.brain_api_adapter import BrainAPIAdapter


@pytest.fixture
def adapter(monkeypatch):
    monkeypatch.setenv("BRAIN_API_URL", "http://brain.internal")
    monkeypatch.setenv("BRAIN_API_KEY", "k")
    return BrainAPIAdapter()


def _response(status: int, payload: dict) -> httpx.Response:
    return httpx.Response(
        status_code=status,
        json=payload,
        request=httpx.Request("POST", "http://brain.internal/generate"),
    )


def test_a_404_raises_instead_of_producing_a_key_error(adapter):
    not_found = _response(404, {"detail": "model 'qwen3.5:9b' not found"})
    with patch(
        "adapters.inference.brain_api_adapter.safe_http_request",
        return_value=not_found,
    ):
        with pytest.raises(httpx.HTTPStatusError):
            adapter.generate("Q")


def test_a_404_on_an_embedding_raises_too(adapter):
    not_found = _response(404, {"detail": "nope"})
    with patch(
        "adapters.inference.brain_api_adapter.safe_http_request",
        return_value=not_found,
    ):
        with pytest.raises(httpx.HTTPStatusError):
            adapter.get_text_embedding("hi")


def test_a_500_raises(adapter):
    boom = _response(500, {"detail": "internal"})
    with patch(
        "adapters.inference.brain_api_adapter.safe_http_request", return_value=boom
    ):
        with pytest.raises(httpx.HTTPStatusError):
            adapter.classify_image(b"img", ["cat"])


def test_a_200_still_serves(adapter):
    ok = _response(200, {"labels": {"cat": 0.9}})
    with patch(
        "adapters.inference.brain_api_adapter.safe_http_request", return_value=ok
    ):
        assert adapter.classify_image(b"img", ["cat"]) == {"cat": 0.9}
```

- [ ] **Step 2: Run test to verify it fails**

```bash
"$PY" -m pytest tests/adapters/test_brain_api_http_status.py -v
```

Attendu : les trois premiers rouges — `KeyError: 'text'`, `KeyError: 'embedding'`, `KeyError: 'labels'` au lieu de `HTTPStatusError`. Le quatrième est vert.

- [ ] **Step 3: Add `_post` and `_b64`**

Dans `backend/adapters/inference/brain_api_adapter.py`, juste après `_get_headers` (`:45-46`) :

```python
    @staticmethod
    def _b64(data: bytes) -> str:
        return base64.b64encode(data).decode("utf-8")

    def _post(
        self,
        path: str,
        body: Dict[str, Any],
        key: Optional[str] = None,
        *,
        what: str,
    ) -> Any:
        """Le seul point de sortie HTTP de cet adaptateur.

        `safe_http_request` ne vérifie pas le code de retour, et cette classe ne
        l'a jamais fait non plus : un brain qui 404 — le tag de modèle non baké
        de l'incident prod — traversait jusqu'à `data["clé"]` et ressortait en
        `KeyError`, indiscernable d'un changement de format côté serveur.

        L'exception est re-levée TELLE QUELLE, jamais enveloppée : les
        appelants de `FallbackInferenceAdapter` distinguent une panne de
        transport d'un `InferenceNotImplementedError`, et les tests de cet
        adaptateur attendent l'exception d'origine.
        """
        try:
            response = safe_http_request(
                "POST",
                f"{self.api_url}{path}",
                json=body,
                headers=self._get_headers(),
            )
            response.raise_for_status()
            data = response.json()
            return data if key is None else data[key]
        except Exception as e:
            logger.error(f"BrainAPI {what} failed: {e}")
            raise
```

- [ ] **Step 4: Collapse the methods onto `_post`**

Les méthodes suivantes deviennent une seule expression. Le nom passé à `what=` reprend mot pour mot celui qui était déjà dans le message de log, pour ne pas casser une recherche d'exploitation :

```python
    def get_text_embedding(self, text: str) -> List[float]:
        embedding = self._post(
            "/v1/embeddings", {"text": text}, key="embedding", what="Embedding"
        )
        self._log_usage(engine="brain:embeddings", units=1)
        return embedding

    def generate_image(self, prompt: str, style: str = "") -> str:
        return self._post(
            "/vision/generate",
            {"prompt": prompt, "style": style},
            key="image_url_or_b64",
            what="Image Generation",
        )

    def classify_image(
        self,
        image_data: bytes,
        candidate_labels: List[str],
        model_id: Optional[str] = None,
    ) -> Dict[str, float]:
        return self._post(
            "/vision/classify",
            {
                "image": self._b64(image_data),
                "candidate_labels": candidate_labels,
                "model_id": model_id,
            },
            key="labels",
            what="Image Classify",
        )

    def clone_voice(
        self, text: str, reference_audio: bytes, language: str = "fr"
    ) -> bytes:
        audio_b64 = self._post(
            "/audio/clone-voice",
            {
                "text": text,
                "reference_audio": self._b64(reference_audio),
                "language": language,
            },
            key="audio_b64",
            what="Voice Cloning",
        )
        return base64.b64decode(audio_b64)
```

Appliquer le même traitement, en conservant chemin / clé / message existants, à : `detect_objects`, `get_video_temporal_embeddings`, `localize_video_actions`, `transform_image_to_anime`, `transform_video_to_anime`, `generate_soundscape`, `speech_to_speech`, `estimate_depth`, `generate_3d_scene`, `process_manga_page` (`key=None`), `translate_manga_page` (`key=None`), `inpaint_text_bubbles`, `generate_image_description`, `generate_video_description`, `rerank_documents`, `get_diagnostics`, `calculate_uncertainty`, `visual_rerank`, `get_multimodal_late_interaction`.

Les trois méthodes vectorielles gardent leur emballage au point d'appel — leurs tests l'exigent (`test_brain_api_adapter_extra.py:278`) :

```python
    def get_character_embedding(self, image_data: bytes) -> List[float]:
        """Embedding CCIP -- « est-ce le MÊME personnage ? ». Pas de `model_id` :
        CCIP est un modèle unique."""
        try:
            vector = self._post(
                "/vision/character/embedding",
                {"image": self._b64(image_data)},
                key="embedding",
                what="CCIP Embedding",
            )
        except Exception as e:
            raise InferenceError(f"BrainAPI CCIP embedding failed: {e}") from e
        return self._checked_vector(vector, "BrainAPI CCIP embedding")
```

Même forme pour `get_image_embedding` et `get_text_embedding_clip`, en gardant leurs messages actuels.

Restent écrites à la main, hors du moule : `generate` (usage + mapping des logprobs — mais elle passe désormais par `_post("/generate", payload, what="Generation")` pour l'aller-retour HTTP), `stream_generate`, `astream_generate` (`httpx.stream`), `moderate_content` (repli sur `super()`), `generate_sprite`, `health_check`, `generate_structured`.

- [ ] **Step 5: Run the tests**

```bash
"$PY" -m pytest tests/adapters/test_brain_api_http_status.py tests/adapters/test_brain_api_adapter_v2.py \
  tests/adapters/test_brain_api_adapter_extra.py tests/adapters/test_brain_api_structured.py \
  tests/adapters/test_brain_json_mode_contract.py -v
```

Attendu : tout vert, y compris `test_generate_reraises_http_error` (`:115`) et `test_get_text_embedding_reraises` (`:223`), qui attendent le `RuntimeError` de transport **nu** — c'est ce que garantit le `raise` sans enveloppe.

- [ ] **Step 6: Commit**

```bash
git add backend/adapters/inference/brain_api_adapter.py tests/adapters/test_brain_api_http_status.py
git -c core.autocrlf=false commit -m "fix(inference): un brain qui repond 404 le dit, au lieu d'un KeyError fortuit

safe_http_request ne verifie pas le code de retour et cet adaptateur ne
l'a jamais fait non plus. Les ~25 methodes du meme moule se replient sur
un _post unique, ou raise_for_status() vit une seule fois.

Co-Authored-By: Claude Opus 5 (1M context) <noreply@anthropic.com>"
```

---

### Task 7: la barrière complète et les reliquats

**Files:**
- Modify: `TODO.md`
- Modify: `docs/plans/2026-08-10-adapters-inference-repli-design.md` (si un écart au spec a été constaté)

- [ ] **Step 1: Run the repo-wide gate**

```bash
"$PY" -m pytest -m "not integration" --cov=backend --cov-fail-under=76 -q
```

Attendu : vert, avec le seul rouge connu de `tests/adapters/inference/test_local_text_adapter.py` (artefact `ArrowKeyError` de worktree). Si la couverture tombe sous 76 %, ajouter les tests manquants — ne pas baisser la barrière.

- [ ] **Step 2: Lint**

```bash
python scripts/run_in_venv.py --venv .venv-tools -m ruff check backend tests
python scripts/run_in_venv.py --venv .venv-tools -m black --check backend tests
python scripts/run_in_venv.py --venv .venv-tools --cwd backend -m mypy . --config-file ../pyproject.toml --no-site-packages
```

- [ ] **Step 3: Update `TODO.md`**

Remplacer l'entrée « Complexité concentrée dans `adapters/inference/` » (ligne 13) par un état partiel, en consignant les reliquats :

```markdown
- [/] **Complexité `adapters/inference/` — orchestrateur et chemin brain soldés** _(2026-08-10 ; design + plan : `docs/plans/2026-08-10-adapters-inference-repli-*.md`)_
  - **Fait** : le repli distingue une panne d'un vide (`result_policy`), un moteur dégradé sort de la rotation tant qu'un sain sert, une capacité absente n'est plus comptée comme une panne, `BrainAPIAdapter` appelle enfin `raise_for_status()`.
  - **Reste** : `brain_service.py` (30 routes du même moule — inerte tant que l'image brain n'est pas reconstruite et redéployée à la main) ; `google_genai_adapter.py` (`config_args` recopié 3×, 6 extractions JSON par regex là où `unified` a son propre `_extract_json_object`) ; les jumeaux `stream_generate`/`astream_generate` d'`unified` (~100 lignes, parsing des logprobs 3×).
  - **Note** : le chiffre « 81 fonctions au-dessus du seuil C901 » de l'audit n'est reproduit par aucun outil installé — il n'y a ni `C90` dans `ruff.select`, ni flake8, ni radon dans les dépendances.
```

- [ ] **Step 4: Commit**

```bash
git add TODO.md docs/plans/
git -c core.autocrlf=false commit -m "docs(todo): l'orchestrateur de repli est solde, brain_service et genai restent

Co-Authored-By: Claude Opus 5 (1M context) <noreply@anthropic.com>"
```
