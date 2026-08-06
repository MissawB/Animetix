# Akinetix EIG Question Selection — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Remplacer l'heuristique de sélection de question d'Akinetix (split-balance tronqué à 200 + tiebreak CFR bruité) par le gain d'information attendu (EIG) bayésien exact, calculé en forme fermée sur tout le pool, avec variété via tirage dans la bande des quasi-optimaux.

**Architecture:** Un nouveau module pur `backend/core/domain/services/akinetix/eig.py` (numpy + stdlib, zéro état, zéro LLM) fournit agrégats, EIG en O(1)/attribut et sélection dans la bande. `AkinetixEngine._propose_classical_question` lui délègue ; le paramètre `cfr_solver` et `get_next_question` disparaissent du moteur (le `CFRGameSolver` et son provider DI restent pour le endpoint démo cognition). Posterior, table à 5 réponses, confiance, conditions d'arrêt, API et frontend inchangés.

**Tech Stack:** Python 3.11, numpy, pytest. Spec : `docs/specs/2026-08-06-akinetix-eig-selection-design.md`.

## Global Constraints

- 100 % CPU, aucun appel LLM/GPU : akinetix classic reste `AllowAny` (mémoire projet).
- Zéro changement de contrat API (endpoints, sérialiseurs, shapes de réponse) ni de frontend.
- Constantes de bruit **uniques** : `P_TRUE_POSITIVE = 0.9`, `P_FALSE_POSITIVE = 0.1` définies dans `eig.py`, consommées par la table de vraisemblance du moteur ET par le scoring EIG.
- Bande de variété : `VARIETY_BAND = 0.9` (tirage uniforme parmi les attributs avec `EIG ≥ 0.9 × EIG_max`).
- Worktree : `.claude/worktrees/akinetix-eig`, branche `worktree-akinetix-eig`. Tout se fait dedans, ne pas `cd` vers le repo principal.
- Tests backend depuis la racine du worktree via le venv du repo principal (vérifié fonctionnel) :
  `"C:\Users\bahma\PycharmProjects\Projet solo\Double_scenario_Project\.venv\Scripts\python.exe" -m pytest <fichiers> -q`
- Commits : `git -c core.autocrlf=false commit ...` (boucle CRLF de lint-staged sinon, mémoire projet). Ne jamais utiliser `--no-verify`.
- mypy/black locaux cassés dans le venv (mémoire projet) : ne pas essayer de les lancer à la main, pre-commit gère.

---

### Task 1: Module `eig.py` — entropie, agrégats, EIG forme fermée, sélection en bande

**Files:**
- Create: `backend/core/domain/services/akinetix/eig.py`
- Test: `tests/core/test_akinetix_eig.py` (nouveau)

**Interfaces:**
- Consumes: rien (module feuille, numpy + math + random stdlib).
- Produces (utilisé par Task 2 et Task 3) :
  - `P_TRUE_POSITIVE: float = 0.9`, `P_FALSE_POSITIVE: float = 0.1`, `VARIETY_BAND: float = 0.9`
  - `total_entropy(probs: np.ndarray) -> float`
  - `attribute_aggregates(probs: np.ndarray, attr_to_indices: Dict[str, List[int]]) -> Dict[str, Tuple[float, float]]` — `{attr: (masse, entropie_partielle)}`
  - `expected_information_gain(mass: float, h_partial: float, h_total: float, p_tp: float = P_TRUE_POSITIVE, p_fp: float = P_FALSE_POSITIVE) -> float`
  - `select_question(scores: Dict[str, float], rng: random.Random, band: float = VARIETY_BAND) -> Optional[str]`

- [ ] **Step 1: Écrire les tests qui échouent**

Créer `tests/core/test_akinetix_eig.py` :

```python
"""Tests du module EIG (sélection de question par gain d'information exact).

Espace d'hypothèses fini => EIG bayésien calculable en forme fermée, sans LLM
(spec docs/specs/2026-08-06-akinetix-eig-selection-design.md).
"""

import math
import random

import numpy as np
import pytest
from core.domain.services.akinetix import eig


@pytest.fixture
def uniform4():
    """Posterior uniforme sur 4 candidats."""
    return np.full(4, 0.25)


def test_total_entropy_uniform(uniform4):
    assert eig.total_entropy(uniform4) == pytest.approx(math.log(4))


def test_total_entropy_ignores_zeros():
    probs = np.array([0.5, 0.5, 0.0])
    assert eig.total_entropy(probs) == pytest.approx(math.log(2))


def test_attribute_aggregates(uniform4):
    agg = eig.attribute_aggregates(uniform4, {"genre:Action": [0, 1], "tag:ninja": [3]})
    m, h = agg["genre:Action"]
    assert m == pytest.approx(0.5)
    assert h == pytest.approx(-2 * 0.25 * math.log(0.25))
    m, h = agg["tag:ninja"]
    assert m == pytest.approx(0.25)


def test_eig_perfect_split_no_noise_is_log2(uniform4):
    """Split 50/50, réponses parfaites : on gagne exactement 1 bit."""
    h_total = eig.total_entropy(uniform4)
    gain = eig.expected_information_gain(
        0.5, h_total / 2, h_total, p_tp=1.0, p_fp=0.0
    )
    assert gain == pytest.approx(math.log(2))


def test_eig_noise_reduces_gain(uniform4):
    """Avec le bruit 0.9/0.1 le gain reste positif mais < 1 bit."""
    h_total = eig.total_entropy(uniform4)
    noisy = eig.expected_information_gain(0.5, h_total / 2, h_total)
    assert 0.0 < noisy < math.log(2)


def test_eig_degenerate_attribute_is_zero(uniform4):
    """Attribut possédé par tous (ou personne) : aucune information."""
    h_total = eig.total_entropy(uniform4)
    assert eig.expected_information_gain(1.0, h_total, h_total) == pytest.approx(
        0.0, abs=1e-9
    )
    assert eig.expected_information_gain(0.0, 0.0, h_total) == pytest.approx(
        0.0, abs=1e-9
    )


def test_eig_balanced_split_beats_lopsided(uniform4):
    """Le split 2/2 domine le split 1/3 (le coeur du chantier)."""
    h_total = eig.total_entropy(uniform4)
    h_item = -0.25 * math.log(0.25)
    balanced = eig.expected_information_gain(0.5, 2 * h_item, h_total)
    lopsided = eig.expected_information_gain(0.25, h_item, h_total)
    assert balanced > lopsided


def test_eig_never_negative():
    rng = random.Random(42)
    for _ in range(50):
        n = rng.randint(2, 30)
        raw = np.array([rng.random() for _ in range(n)])
        probs = raw / raw.sum()
        members = [i for i in range(n) if rng.random() < 0.5]
        h_total = eig.total_entropy(probs)
        m = float(probs[members].sum()) if members else 0.0
        # h_partial = contribution partielle -sum(p*log p), pas entropie normalisée :
        h_p = float(-(probs[members] * np.log(probs[members])).sum()) if members else 0.0
        assert eig.expected_information_gain(m, h_p, h_total) >= -1e-12


def test_select_question_stays_in_band():
    scores = {"a": 1.0, "b": 0.95, "c": 0.5, "d": 0.1}
    rng = random.Random(0)
    picked = {eig.select_question(scores, rng) for _ in range(50)}
    assert picked == {"a", "b"}


def test_select_question_deterministic_with_seed():
    scores = {"a": 1.0, "b": 0.95, "c": 0.5}
    assert eig.select_question(scores, random.Random(7)) == eig.select_question(
        scores, random.Random(7)
    )


def test_select_question_empty_returns_none():
    assert eig.select_question({}, random.Random(0)) is None


def test_select_question_all_zero_scores_picks_any():
    scores = {"a": 0.0, "b": 0.0}
    assert eig.select_question(scores, random.Random(0)) in {"a", "b"}
```

- [ ] **Step 2: Vérifier que les tests échouent**

Run: `"C:\Users\bahma\PycharmProjects\Projet solo\Double_scenario_Project\.venv\Scripts\python.exe" -m pytest tests/core/test_akinetix_eig.py -q`
Expected: FAIL — `ImportError: cannot import name 'eig'` (module inexistant).

- [ ] **Step 3: Implémenter `eig.py`**

Créer `backend/core/domain/services/akinetix/eig.py` :

```python
"""Sélection de question par gain d'information attendu (EIG) exact.

L'espace d'hypothèses d'Akinetix est fini (catalogue + matrice d'attributs) :
le principe de BED-LLM (arXiv:2508.21184) — maximiser l'EIG sous le modèle
prédictif — se calcule ici en forme fermée, sans LLM, sous le même modèle de
vraisemblance bruité que la mise à jour du posterior. Comme la vraisemblance
ne dépend que de l'appartenance à l'attribut, l'EIG d'un attribut ne dépend
que de deux agrégats : la masse postérieure de ses membres et leur
contribution d'entropie partielle — d'où un scoring O(1) par attribut qui
permet d'évaluer tout le pool.
Spec : docs/specs/2026-08-06-akinetix-eig-selection-design.md
"""

import math
import random
from typing import Dict, List, Optional, Tuple

import numpy as np

# Modèle de bruit des réponses oui/non — unique source de vérité, partagée
# avec la table de vraisemblance de AkinetixEngine._update_classical_probs :
# le modèle qui sélectionne la question est le modèle qui met à jour.
P_TRUE_POSITIVE = 0.9
P_FALSE_POSITIVE = 0.1

# Un argmax pur poserait la même première question à chaque partie ; on tire
# uniformément parmi les attributs quasi-optimaux (>= band * EIG max).
VARIETY_BAND = 0.9


def total_entropy(probs: np.ndarray) -> float:
    """Entropie de Shannon du posterior (nats), termes nuls ignorés."""
    positive = probs[probs > 0]
    if positive.size == 0:
        return 0.0
    return float(-np.sum(positive * np.log(positive)))


def attribute_aggregates(
    probs: np.ndarray, attr_to_indices: Dict[str, List[int]]
) -> Dict[str, Tuple[float, float]]:
    """Pour chaque attribut : (masse postérieure, entropie partielle) de ses membres.

    L'entropie partielle est la contribution -sum(p*log p) des membres, pas
    l'entropie de la distribution renormalisée.
    """
    aggregates: Dict[str, Tuple[float, float]] = {}
    for attr, indices in attr_to_indices.items():
        member_probs = probs[indices]
        positive = member_probs[member_probs > 0]
        mass = float(member_probs.sum())
        h_partial = float(-np.sum(positive * np.log(positive))) if positive.size else 0.0
        aggregates[attr] = (mass, h_partial)
    return aggregates


def _posterior_entropy_part(
    likelihood: float, mass: float, h_partial: float, evidence: float
) -> float:
    """Contribution d'un groupe (membres ou non-membres) à H(posterior|réponse)."""
    if likelihood <= 0.0 or evidence <= 0.0:
        return 0.0
    ratio = likelihood / evidence
    return ratio * (h_partial - mass * math.log(ratio))


def expected_information_gain(
    mass: float,
    h_partial: float,
    h_total: float,
    p_tp: float = P_TRUE_POSITIVE,
    p_fp: float = P_FALSE_POSITIVE,
) -> float:
    """EIG exact d'une question binaire bruitée, en forme fermée.

    EIG = H(prior) - E_réponse[H(posterior | réponse)], avec
    P(oui|membre) = p_tp et P(oui|non-membre) = p_fp.
    """
    m = min(max(mass, 0.0), 1.0)
    h_in = max(h_partial, 0.0)
    h_out = max(h_total - h_in, 0.0)

    expected_posterior_entropy = 0.0
    for lik_member, lik_other in ((p_tp, p_fp), (1.0 - p_tp, 1.0 - p_fp)):
        evidence = lik_member * m + lik_other * (1.0 - m)
        if evidence <= 1e-12:
            continue
        h_post = _posterior_entropy_part(
            lik_member, m, h_in, evidence
        ) + _posterior_entropy_part(lik_other, 1.0 - m, h_out, evidence)
        expected_posterior_entropy += evidence * h_post

    return max(h_total - expected_posterior_entropy, 0.0)


def select_question(
    scores: Dict[str, float],
    rng: random.Random,
    band: float = VARIETY_BAND,
) -> Optional[str]:
    """Tire un attribut parmi les quasi-optimaux (EIG >= band * max)."""
    if not scores:
        return None
    best = max(scores.values())
    if best <= 0.0:
        return rng.choice(sorted(scores))
    shortlist = sorted(a for a, s in scores.items() if s >= band * best)
    return rng.choice(shortlist)
```

- [ ] **Step 4: Vérifier que les tests passent**

Run: `"C:\Users\bahma\PycharmProjects\Projet solo\Double_scenario_Project\.venv\Scripts\python.exe" -m pytest tests/core/test_akinetix_eig.py -q`
Expected: PASS (12 tests).

- [ ] **Step 5: Commit**

```bash
git add backend/core/domain/services/akinetix/eig.py tests/core/test_akinetix_eig.py
git -c core.autocrlf=false commit -m "feat(akinetix): module EIG exact (forme fermee, selection en bande)

Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>"
```

---

### Task 2: Brancher l'EIG dans le moteur, débrancher le CFR

**Files:**
- Modify: `backend/core/domain/services/akinetix_engine.py` (constructeur :36-44, `get_next_question` :46-57, `_update_classical_probs` :248-254, `_propose_classical_question` :314-360)
- Modify: `backend/api/animetix/containers/core_services.py:169-173` (provider `akinetix_engine`)
- Delete: `tests/core/test_akinetix_cfr.py` (ne teste que la délégation moteur→CFR supprimée ; contient du commentaire d'auteur résiduel)
- Test: `tests/core/test_akinetix_engine.py` (ajouts)

**Interfaces:**
- Consumes (Task 1) : `from .akinetix import eig` — `eig.total_entropy(probs)`, `eig.attribute_aggregates(probs, attr_to_indices)`, `eig.expected_information_gain(mass, h_partial, h_total)`, `eig.select_question(scores, rng)`, `eig.P_TRUE_POSITIVE`, `eig.P_FALSE_POSITIVE`.
- Produces : `AkinetixEngine.__init__(catalog_service, formatter=None, rng=None)` — le paramètre `cfr_solver` disparaît, `rng: Optional[random.Random]` injectable pour les tests. `get_next_question` n'existe plus (aucun autre appelant dans `backend/`, vérifié par grep).

- [ ] **Step 1: Écrire les tests moteur qui échouent**

Ajouter à la fin de `tests/core/test_akinetix_engine.py` :

```python
def test_engine_has_no_cfr_dependency():
    """Le tiebreak CFR (utilités = hash de longueur) est retiré de la sélection."""
    import inspect

    from core.domain.services import akinetix_engine as engine_module

    assert not hasattr(AkinetixEngine, "get_next_question")
    assert "cfr" not in inspect.getsource(engine_module).lower()


def test_selection_prefers_balanced_split(mock_catalog_service):
    """4 items : 'genre:Moitie' splitte 2/2, 'genre:Rare' 1/3 -> EIG choisit 2/2."""
    import random

    db = [
        {"id": "1", "title": "A", "genres": ["Moitie", "Rare"], "micro_tags": []},
        {"id": "2", "title": "B", "genres": ["Moitie"], "micro_tags": []},
        {"id": "3", "title": "C", "genres": ["Autre"], "micro_tags": []},
        {"id": "4", "title": "D", "genres": ["Autre"], "micro_tags": []},
    ]
    engine = AkinetixEngine(mock_catalog_service, rng=random.Random(0))
    state = engine.start_game(db, mode="classical")
    # 'Moitie' et 'Autre' splittent 2/2 (EIG max) ; 'Rare' 1/3 est hors bande.
    assert state.current_attr in {"genre:Moitie", "genre:Autre"}


def test_selection_scores_full_pool_no_truncation(mock_catalog_service):
    """Le meilleur attribut est choisi même au-delà des 200 premiers (ex-[:200])."""
    import random

    # 210 tags junk portés chacun par le seul item 1 (EIG quasi nul, tries
    # avant 'zz_split' dans l'ordre alphabétique), plus un split parfait 2/4
    # nommé pour arriver en dernier.
    junk = [f"junk_{i:03d}" for i in range(210)]
    db = [
        {"id": "1", "title": "A", "genres": [], "micro_tags": junk + ["zz_split"]},
        {"id": "2", "title": "B", "genres": [], "micro_tags": ["zz_split"]},
        {"id": "3", "title": "C", "genres": [], "micro_tags": ["junk_000"]},
        {"id": "4", "title": "D", "genres": [], "micro_tags": ["junk_001"]},
    ]
    engine = AkinetixEngine(mock_catalog_service, rng=random.Random(0))
    state = engine.start_game(db, mode="classical")
    assert state.current_attr == "tag:zz_split"


def test_selection_excludes_asked_attributes(mock_catalog_service, sample_db):
    import random

    engine = AkinetixEngine(mock_catalog_service, rng=random.Random(0))
    state = engine.start_game(sample_db, mode="classical")
    first = state.current_attr
    new_state = engine.process_answer(sample_db, state, "OUI", mode="classical")
    if not new_state.game_over:
        assert new_state.current_attr != first
```

- [ ] **Step 2: Vérifier que les nouveaux tests échouent**

Run: `"C:\Users\bahma\PycharmProjects\Projet solo\Double_scenario_Project\.venv\Scripts\python.exe" -m pytest tests/core/test_akinetix_engine.py -q`
Expected: FAIL — `test_engine_has_no_cfr_dependency` (l'attribut `get_next_question` existe encore), `TypeError: unexpected keyword argument 'rng'` sur les autres.

- [ ] **Step 3: Modifier le moteur**

Dans `backend/core/domain/services/akinetix_engine.py` :

a) Imports (en tête, après les imports existants) :

```python
import random
```
et ajouter `from .akinetix import eig` à côté de l'import de `question_formatter`.

b) Constructeur — remplacer `cfr_solver: Any = None` :

```python
    def __init__(
        self,
        catalog_service: CatalogService,
        formatter: Optional[QuestionFormatter] = None,
        rng: Optional[random.Random] = None,
    ):
        self.catalog_service = catalog_service
        self.formatter = formatter or QuestionFormatter()
        self._rng = rng or random.Random()
```

c) Supprimer entièrement la méthode `get_next_question` (lignes 46-57).

d) Dans `_update_classical_probs`, remplacer la table littérale par les constantes partagées :

```python
        likelihoods = {
            "yes": (eig.P_TRUE_POSITIVE, eig.P_FALSE_POSITIVE),
            "no": (eig.P_FALSE_POSITIVE, eig.P_TRUE_POSITIVE),
            "dont_know": (0.5, 0.5),
            "probably": (0.75, 0.25),
            "probably_not": (0.25, 0.75),
        }
```

e) Remplacer tout le corps de `_propose_classical_question` :

```python
    def _propose_classical_question(
        self,
        items: List[Dict],
        attributes: List[str],
        probs: np.ndarray,
        asked_attrs: set,
        fine_attributes: Optional[Dict] = None,
    ) -> Optional[str]:
        candidates = [a for a in attributes if a not in asked_attrs]
        if not candidates or probs.size == 0:
            return None

        # Index inversé attribut -> indices d'items, une passe sur le catalogue.
        candidate_set = set(candidates)
        attr_to_indices: Dict[str, List[int]] = {}
        for i, item in enumerate(items):
            for attr in self._item_attribute_set(item, fine_attributes or {}):
                if attr in candidate_set:
                    attr_to_indices.setdefault(attr, []).append(i)

        # EIG exact en O(1) par attribut après agrégation : tout le pool est
        # scoré, plus de troncature.
        h_total = eig.total_entropy(probs)
        aggregates = eig.attribute_aggregates(probs, attr_to_indices)
        scores = {
            attr: eig.expected_information_gain(mass, h_partial, h_total)
            for attr, (mass, h_partial) in aggregates.items()
        }
        # Les candidats portés par aucun item n'apparaissent pas dans scores :
        # EIG nul, on ne les propose que s'il ne reste qu'eux.
        return eig.select_question(scores, self._rng) or candidates[0]
```

f) Nettoyer l'import `Tuple`/`Any` si plus utilisés (vérifier : `Tuple` reste utilisé par `_get_classical_best_guess` et `_prepare_classical_data` ; `Any` reste utilisé par `_rl_filter_candidates`).

Dans `backend/api/animetix/containers/core_services.py`, provider `akinetix_engine` (lignes 169-173) — retirer la ligne `cfr_solver=cfr_game_solver,` (le provider `cfr_game_solver` lui-même reste, consommé par `api/cognition.py`) :

```python
    akinetix_engine = providers.Singleton(
        LazyClass("core.domain.services.akinetix_engine", "AkinetixEngine"),
        catalog_service=catalog_service,
    )
```

Supprimer le fichier `tests/core/test_akinetix_cfr.py` :

```bash
git rm tests/core/test_akinetix_cfr.py
```

- [ ] **Step 4: Vérifier que tout passe**

Run: `"C:\Users\bahma\PycharmProjects\Projet solo\Double_scenario_Project\.venv\Scripts\python.exe" -m pytest tests/core/test_akinetix_eig.py tests/core/test_akinetix_engine.py tests/core/test_classical_akinetix.py tests/core/test_akinetix_service.py -q`
Expected: PASS (les tests existants passent sans modification ; seuls ceux de `test_akinetix_cfr.py` disparaissent).

Puis les vues API (mock du container, pas de backend d'inférence requis — ne PAS lancer tout `tests/api`, cf. mémoire projet) :

Run: `"C:\Users\bahma\PycharmProjects\Projet solo\Double_scenario_Project\.venv\Scripts\python.exe" -m pytest tests/api/games/test_akinetix_coverage.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/core/domain/services/akinetix_engine.py backend/api/animetix/containers/core_services.py tests/core/test_akinetix_engine.py
git -c core.autocrlf=false commit -m "feat(akinetix): selection de question par EIG exact, CFR debranche

Tout le pool est score (fin du [:200]) ; variete via bande des
quasi-optimaux ; constantes de bruit partagees avec le posterior.
CFRGameSolver reste pour la demo cognition.

Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>"
```

---

### Task 3: Script de mesure ancienne vs nouvelle sélection

**Files:**
- Create: `backend/scripts/benchmark_akinetix_eig.py`

**Interfaces:**
- Consumes (Task 1 + 2) : `AkinetixEngine(catalog_service, rng=...)` (nouvelle signature), `engine.start_game(db, mode="classical")`, `engine.process_answer(db, state, raw_answer, mode="classical")`, `eig.P_TRUE_POSITIVE`, `eig.P_FALSE_POSITIVE`.
- Produces : script CLI autonome, hors CI. Sortie texte : tours moyens et taux de réussite (≤ 25 tours) pour `eig` vs `legacy`.

- [ ] **Step 1: Écrire le script**

Créer `backend/scripts/benchmark_akinetix_eig.py` :

```python
"""Mesure l'apport de la selection EIG vs l'ancienne heuristique split-balance.

Simule des parties completes sur un catalogue synthetique realiste : une cible
est tiree, un oracle repond OUI/NON avec le bruit du modele (0.9/0.1), et on
compte les tours jusqu'a la bonne devinette. Hors CI (stochastique) ; les
resultats se consignent dans le message de commit.

Usage :
    python backend/scripts/benchmark_akinetix_eig.py --games 200 --items 500 --seed 42
"""

import argparse
import random
import sys
from pathlib import Path
from unittest.mock import MagicMock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.domain.services.akinetix import eig  # noqa: E402
from core.domain.services.akinetix_engine import AkinetixEngine  # noqa: E402

GENRES = [f"Genre{i}" for i in range(18)]
TAGS = [f"tag_{i}" for i in range(380)]
STUDIOS = [f"Studio{i}" for i in range(40)]


def build_catalog(n_items: int, rng: random.Random) -> list:
    """Catalogue synthetique avec la sparsite du vrai (peu de studios/tags rares)."""
    items = []
    for i in range(n_items):
        items.append(
            {
                "id": str(i),
                "title": f"Oeuvre {i}",
                "genres": rng.sample(GENRES, k=rng.randint(1, 4)),
                "micro_tags": rng.sample(TAGS, k=rng.randint(2, 10)),
                "tags": [],
                "studios": [rng.choice(STUDIOS)] if rng.random() < 0.6 else [],
                "year": rng.randint(1985, 2026),
                "metadata": {},
            }
        )
    return items


def legacy_propose(engine, items, attributes, probs, asked_attrs, fine_attrs):
    """Copie figee de l'ancienne heuristique (split-balance, tronquee a 200)."""
    candidates = [a for a in attributes if a not in asked_attrs]
    if not candidates:
        return None
    considered = candidates[:200]
    considered_set = set(considered)
    attr_to_indices = {}
    for i, item in enumerate(items):
        for attr in engine._item_attribute_set(item, fine_attrs or {}):
            if attr in considered_set:
                attr_to_indices.setdefault(attr, []).append(i)
    scored = []
    for attr in considered:
        idx = attr_to_indices.get(attr)
        p_yes = float(probs[idx].sum()) if idx else 0.0
        scored.append((attr, 1.0 - abs(p_yes - 0.5) * 2))
    scored.sort(key=lambda x: x[1], reverse=True)
    return scored[0][0] if scored else None


def play_game(engine, db, target, oracle_rng) -> tuple:
    """Retourne (tours, gagne) pour une partie contre l'oracle bruite."""
    fine_attrs = engine.catalog_service.get_akinetix_attributes()
    state = engine.start_game(db, mode="classical")
    turns = 0
    while not state.game_over:
        has_attr = engine._check_attribute_instance(
            target, state.current_attr, fine_attrs
        )
        p_yes = eig.P_TRUE_POSITIVE if has_attr else eig.P_FALSE_POSITIVE
        answer = "OUI" if oracle_rng.random() < p_yes else "NON"
        state = engine.process_answer(db, state, answer, mode="classical")
        turns += 1
    return turns, state.ai_guess == target["title"]


def run(policy: str, db, seed: int, games: int) -> tuple:
    rng = random.Random(seed)
    catalog_service = MagicMock()
    catalog_service.get_akinetix_attributes.return_value = {}
    engine = AkinetixEngine(catalog_service, rng=random.Random(seed))
    if policy == "legacy":
        engine._propose_classical_question = (
            lambda items, attributes, probs, asked, fine=None: legacy_propose(
                engine, items, attributes, probs, asked, fine
            )
        )
    total_turns, wins = 0, 0
    for _ in range(games):
        target = rng.choice(db)
        turns, won = play_game(engine, db, target, random.Random(rng.random()))
        total_turns += turns
        wins += int(won)
    return total_turns / games, wins / games


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--games", type=int, default=200)
    parser.add_argument("--items", type=int, default=500)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    db = build_catalog(args.items, random.Random(args.seed))
    for policy in ("legacy", "eig"):
        avg_turns, win_rate = run(policy, db, args.seed, args.games)
        print(
            f"{policy:>6} : {avg_turns:5.1f} tours en moyenne, "
            f"{win_rate:6.1%} de reussite (n={args.games}, items={args.items})"
        )


if __name__ == "__main__":
    main()
```

- [ ] **Step 2: Lancer le benchmark et consigner les chiffres**

Run: `"C:\Users\bahma\PycharmProjects\Projet solo\Double_scenario_Project\.venv\Scripts\python.exe" backend/scripts/benchmark_akinetix_eig.py --games 200 --items 500 --seed 42`
Expected: les deux lignes s'affichent ; l'EIG doit faire **moins de tours en moyenne et/ou un meilleur taux de réussite** que legacy. Si l'EIG est moins bon, STOP : ne pas committer, investiguer avec superpowers:systematic-debugging (c'est le critère de succès du chantier).

- [ ] **Step 3: Commit avec les chiffres**

```bash
git add backend/scripts/benchmark_akinetix_eig.py
git -c core.autocrlf=false commit -m "feat(akinetix): benchmark simulation EIG vs heuristique legacy

<coller ici les deux lignes de sortie du benchmark>

Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>"
```

---

### Task 4: Mise à jour du TODO et vérification finale

**Files:**
- Modify: `TODO.md` (item « Akinetix : choisir la question par gain d'information », lignes ~69-71)

**Interfaces:**
- Consumes : résultats des Tasks 1-3 (chiffres du benchmark).
- Produces : rien (documentation).

- [ ] **Step 1: Mettre à jour TODO.md**

Cocher l'item « Akinetix : choisir la question par gain d'information, au lieu d'agrandir le pool » (`- [ ]` → `- [x]`) et remplacer la sous-puce « À vérifier avant de chiffrer » par le verdict et le résultat, en gardant le style du fichier :

```markdown
- [x] **Akinetix : choisir la question par gain d'information, au lieu d'agrandir le pool** — fait (2026-08-06, spec `docs/specs/2026-08-06-akinetix-eig-selection-design.md`). Point levé : **BED-LLM est inference-only** (pas de fine-tuning), donc chantier applicatif. L'espace d'hypothèses étant fini, l'EIG se calcule **exactement, sans LLM** : `eig.py` (forme fermée, O(1)/attribut, tout le pool scoré, fin du `[:200]`), variété par tirage dans la bande ≥ 0,9×max, tiebreak CFR (bruit) débranché. Benchmark : <chiffres du benchmark>.
```

Ajouter à la section dette du TODO (près des autres items backend) la dette observée pendant l'exploration :

```markdown
- [ ] **Akinetix RL : les vues facturent des Bx sans GPU derrière** — `akinetix_rl.py` injecte `Container.core.akinetix_service` (chemin classique CPU, `mode="rl"` jamais passé) tout en déduisant `FEATURE_BX_COSTS["akinetix_rl"]` et en loggant `engine=akinetix-rl-agent`. Soit brancher un vrai chemin expert, soit arrêter de facturer.
```

- [ ] **Step 2: Suite complète ciblée + lint**

Run: `"C:\Users\bahma\PycharmProjects\Projet solo\Double_scenario_Project\.venv\Scripts\python.exe" -m pytest tests/core/test_akinetix_eig.py tests/core/test_akinetix_engine.py tests/core/test_akinetix_service.py tests/core/test_classical_akinetix.py tests/core/test_akinetix_rl_env.py tests/core/test_akinetix_rl_service_coverage.py tests/api/games/test_akinetix_coverage.py tests/api/games/test_quiz_who_coverage.py -q`
Expected: PASS (quiz_who réutilise le moteur — vérifier qu'il n'est pas cassé par la nouvelle signature).

Run: `"C:\Users\bahma\PycharmProjects\Projet solo\Double_scenario_Project\.venv\Scripts\python.exe" -m ruff check backend/core/domain/services/akinetix/eig.py backend/core/domain/services/akinetix_engine.py backend/scripts/benchmark_akinetix_eig.py`
Expected: aucun avertissement (mypy/black locaux cassés — ne pas les lancer, la CI s'en charge).

- [ ] **Step 3: Commit**

```bash
git add TODO.md
git -c core.autocrlf=false commit -m "docs(todo): akinetix EIG fait, dette Bx du mode RL consignee

Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>"
```

- [ ] **Step 4: Fin de branche**

Utiliser superpowers:finishing-a-development-branch (merge vers main : cf. mémoire projet « Worktree merge to main » — merger depuis le worktree puis `git branch -f main`, ne pas checkout main dans le repo principal s'il a du WIP).
