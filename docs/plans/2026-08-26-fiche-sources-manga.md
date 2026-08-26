# Manga depuis les fiches, par extension et par langue — plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** rendre chaque fiche manga lisible depuis les sources Suwayomi où
l'œuvre existe, rangées par extension et par langue, avec une source active à la
fois.

**Architecture:** une table `MangaSourceBinding` relie une fiche à plusieurs
manga Suwayomi. La découverte est déclenchée par un bouton, éventaillée côté
serveur sur les représentants d'extension que le client fournit, et persistée.
Activer une liaison resynchronise les chapitres par numéro, sans jamais les
supprimer — ce qui préserve la progression.

**Tech Stack:** Django/DRF, `dependency_injector`, `ThreadPoolExecutor`,
React/TypeScript + Vitest.

**Spec:** [docs/specs/2026-08-26-fiche-sources-manga-design.md](../specs/2026-08-26-fiche-sources-manga-design.md)

## Global Constraints

- **Branche de départ.** L'arbre de travail partagé est actuellement sur
  `feat/llm-service-extraction`, qui appartient à un **processus concurrent**.
  Commencer par `git fetch origin main && git checkout -b feat/fiche-sources-manga origin/main`.
  Ne jamais commiter sur sa branche ni toucher à ses fichiers non commités.
- **`manga_id` est un `external_id`, pas une clé primaire.**
  `get_manga` fait `MediaItem.objects.get(external_id=manga_id, media_type="Manga")`.
  Les routes portent donc l'`external_id`.
- **Zéro appel réseau réel ajouté aux tests.** L'adaptateur Suwayomi est doublé
  partout.
- **`pytest` SANS argument depuis la racine** avant toute annonce de succès
  (~4671 tests, ~40 min) : `tests/test_di_hygiene.py` et
  `tests/scripts/test_vault_generate_map.py` vivent hors de `tests/api`.
- **Jamais `provider.reset_override()` dans un test** — il détache les liaisons
  de sous-conteneur et casse les tests suivants, en CI seulement. Utiliser
  `reset_last_overriding()`.
- **`schema.yaml` se régénère par `python scripts/sync_api.py`**, qui force
  SQLite.
- **La carte Obsidian se régénère** par `python -m scripts.vault.generate_map`
  dès qu'un fichier est ajouté dans un répertoire indexé.
- **Commits :** `git -c core.autocrlf=false commit`.
- **black/mypy depuis `.venv-tools/`**, jamais `.venv`.
- Plafond ESLint de 500 lignes par fichier dans `frontend/`.

---

## Structure des fichiers

**Créés — backend**

| Fichier | Responsabilité |
| --- | --- |
| `backend/api/animetix/models/source_binding.py` | le modèle `MangaSourceBinding` |
| `backend/api/animetix/migrations/0064_manga_source_binding.py` | table + `is_available` |
| `backend/core/domain/title_matching.py` | normalisation et correspondance exacte (pur) |
| `backend/core/domain/services/source_discovery_service.py` | éventail borné, création des liaisons |
| `backend/core/domain/services/source_activation_service.py` | bascule transactionnelle |
| `backend/api/animetix/api/core/manga/source_bindings.py` | les trois vues |
| `backend/api/animetix/serializers/source_binding.py` | sérialisation des liaisons |
| `tests/core/test_title_matching.py` | table de correspondance |
| `tests/api/test_source_bindings_model.py` | contraintes du modèle |
| `tests/api/test_source_discovery.py` | éventail, plafond, pannes partielles |
| `tests/api/test_source_activation.py` | bascule, progression, pages |
| `tests/api/test_source_bindings_views.py` | routes et permissions |

**Créés — frontend**

| Fichier | Responsabilité |
| --- | --- |
| `frontend/src/features/media/sources/sourceBindingsService.ts` | appels HTTP |
| `frontend/src/features/media/sources/groupBindings.ts` | extension → langues (pur) |
| `frontend/src/features/media/sources/SourceBindingsSection.tsx` | affichage |
| `frontend/src/features/media/sources/useSourceBindings.ts` | état, découverte, bascule |
| `frontend/src/features/media/sources/__tests__/groupBindings.test.ts` | groupement |
| `frontend/src/features/media/sources/__tests__/SourceBindingsSection.test.tsx` | rendu et absence d'appel réseau |

**Modifiés**

| Fichier | Nature |
| --- | --- |
| `backend/api/animetix/models/catalog.py:39-58` | `is_available` sur `MangaChapter` |
| `backend/api/animetix/models/__init__.py:15` | export du nouveau modèle |
| `backend/adapters/persistence/django_manga_repository_adapter.py:35-49` | `get_or_create` → `update_or_create` |
| `backend/core/domain/services/manga_service.py:60-92` | résolution par liaison active |
| `backend/api/animetix/containers/core_services.py:554-558` | deux nouveaux services |
| `backend/api/animetix/urls/domains/manga_urls.py` | trois routes |
| `backend/api/animetix/api/core/__init__.py` | exports |
| `backend/api/animetix/serializers/__init__.py` | export du sérialiseur |
| `frontend/src/pages/media/MediaDetailPage.tsx:281-286` | insertion de la section |
| `schema.yaml`, `frontend/src/types/api.d.ts` | régénérés |
| `vault/carte/` | régénérée |

---

### Task 1: Modèle de liaison et migration

**Files:**
- Create: `backend/api/animetix/models/source_binding.py`
- Create: `backend/api/animetix/migrations/0064_manga_source_binding.py`
- Modify: `backend/api/animetix/models/catalog.py:39-58`
- Modify: `backend/api/animetix/models/__init__.py:15`
- Test: `tests/api/test_source_bindings_model.py`

**Interfaces:**
- Consumes: rien
- Produces:
  - `MangaSourceBinding` avec les champs `manga`, `source_id`,
    `suwayomi_manga_id`, `source_name`, `extension_pkg`, `lang`,
    `matched_title`, `chapter_count`, `is_active`, `discovered_at`,
    `last_synced_at`
  - `MangaChapter.is_available` (`BooleanField`, défaut `True`)

- [ ] **Step 1: Écrire les tests qui échouent**

Créer `tests/api/test_source_bindings_model.py` :

```python
"""Contraintes de la table de liaison fiche <-> sources Suwayomi.

Les deux règles verrouillées ici sont dans la BASE et pas dans du code
applicatif : une seconde vue qui oublierait de les respecter ne pourrait pas
corrompre les données.
"""

import pytest
from animetix.models import MangaSourceBinding, MediaItem
from django.db import IntegrityError, transaction


@pytest.fixture
def manga(db):
    return MediaItem.objects.create(
        external_id="one-piece", media_type="Manga", title="One Piece"
    )


def _binding(manga, **kwargs):
    defaults = dict(
        source_id="111",
        suwayomi_manga_id="42",
        source_name="Scan VF",
        extension_pkg="eu.kanade.tachiyomi.extension.fr.scanvf",
        lang="fr",
        matched_title="One Piece",
    )
    defaults.update(kwargs)
    return MangaSourceBinding.objects.create(manga=manga, **defaults)


@pytest.mark.django_db
def test_une_meme_source_ne_peut_etre_liee_deux_fois(manga):
    _binding(manga)
    with pytest.raises(IntegrityError), transaction.atomic():
        _binding(manga)


@pytest.mark.django_db
def test_deux_sources_differentes_cohabitent(manga):
    _binding(manga, source_id="111")
    _binding(manga, source_id="222", source_name="Mangakawaii")
    assert manga.source_bindings.count() == 2


@pytest.mark.django_db
def test_une_seule_source_active_par_fiche(manga):
    """La contrainte partielle rend l'incoherence IMPOSSIBLE en base. Sans elle,
    deux vues concurrentes pourraient activer chacune la leur, et la
    ChapterList servirait des chapitres de deux sources melangees."""
    _binding(manga, source_id="111", is_active=True)
    with pytest.raises(IntegrityError), transaction.atomic():
        _binding(manga, source_id="222", is_active=True)


@pytest.mark.django_db
def test_plusieurs_liaisons_inactives_cohabitent(manga):
    _binding(manga, source_id="111", is_active=False)
    _binding(manga, source_id="222", is_active=False)
    assert manga.source_bindings.filter(is_active=False).count() == 2


@pytest.mark.django_db
def test_deux_fiches_ont_chacune_leur_source_active(manga):
    """La contrainte porte sur (manga, is_active=True), pas sur is_active seul :
    ce test rougit si quelqu'un l'ecrit sans le champ `fields`."""
    autre = MediaItem.objects.create(
        external_id="naruto", media_type="Manga", title="Naruto"
    )
    _binding(manga, is_active=True)
    _binding(autre, is_active=True)
    assert MangaSourceBinding.objects.filter(is_active=True).count() == 2


@pytest.mark.django_db
def test_un_chapitre_est_disponible_par_defaut(manga):
    """`is_available` n'existe que pour marquer une ABSENCE : un chapitre
    ordinaire ne doit rien avoir a declarer."""
    from animetix.models import MangaChapter

    chapitre = MangaChapter.objects.create(manga=manga, number=1.0, title="Ch.1")
    assert chapitre.is_available is True
```

- [ ] **Step 2: Lancer les tests pour vérifier qu'ils échouent**

Run: `.venv/Scripts/python -m pytest tests/api/test_source_bindings_model.py -q`
Expected: FAIL — `ImportError: cannot import name 'MangaSourceBinding'`

- [ ] **Step 3: Écrire le modèle**

Créer `backend/api/animetix/models/source_binding.py` :

```python
from django.db import models

from .catalog import MediaItem


class MangaSourceBinding(models.Model):
    """Une fiche manga, et les sources Suwayomi où l'œuvre a été trouvée.

    `source_name`, `extension_pkg` et `lang` sont DÉNORMALISÉS à dessein. La VM
    Suwayomi dort par défaut : si la fiche devait lui demander le nom et la
    langue de chaque source pour s'afficher, ouvrir une fiche réveillerait la
    machine — exactement le levier de coût que le réveil à la demande sert à
    éviter. Avec ces colonnes, la fiche rend « Mangakawaii (fr) — 308 chapitres »
    sans un seul appel à Suwayomi.
    """

    manga = models.ForeignKey(
        MediaItem,
        on_delete=models.CASCADE,
        related_name="source_bindings",
        limit_choices_to={"media_type": "Manga"},
    )
    source_id = models.CharField(max_length=64)
    suwayomi_manga_id = models.CharField(max_length=64)

    source_name = models.CharField(max_length=128)
    extension_pkg = models.CharField(max_length=200, db_index=True)
    lang = models.CharField(max_length=16)

    # Le titre TEL QU'IL APPARAÎT DANS LA SOURCE. Les sources renomment
    # beaucoup : une correspondance douteuse doit être visible AVANT le clic,
    # pas découverte en ouvrant un chapitre.
    matched_title = models.CharField(max_length=255)
    chapter_count = models.IntegerField(null=True, blank=True)

    is_active = models.BooleanField(default=False)
    discovered_at = models.DateTimeField(auto_now_add=True)
    last_synced_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        unique_together = ("manga", "source_id")
        constraints = [
            # La règle « une seule source active » vit dans la BASE. En code
            # applicatif, une seconde vue oublierait de la respecter et la
            # ChapterList servirait un mélange de deux sources.
            models.UniqueConstraint(
                fields=["manga"],
                condition=models.Q(is_active=True),
                name="one_active_binding_per_manga",
            )
        ]

    def __str__(self):
        return f"{self.manga.title} @ {self.source_name} ({self.lang})"
```

- [ ] **Step 4: Ajouter `is_available` sur `MangaChapter`**

Dans `backend/api/animetix/models/catalog.py`, à l'intérieur de la classe
`MangaChapter`, juste après le champ `external_id` :

```python
    # Un chapitre connu localement mais ABSENT de la source active. On ne le
    # supprime pas : `MangaReadingProgress` est en CASCADE sur le chapitre, donc
    # une suppression emporterait la progression de lecture. On le marque, la
    # fiche le grise, et sa progression attend un retour à la source d'avant.
    # `db_default` en plus de `default`, comme `is_bookmarked` : une révision
    # candidate migre pendant que l'ancienne sert 100 % du trafic, et tout
    # INSERT de l'ancien code (qui ignore la colonne) violerait le NOT NULL.
    is_available = models.BooleanField(default=True, db_default=True)
```

- [ ] **Step 5: Exporter le modèle**

Dans `backend/api/animetix/models/__init__.py`, après la ligne d'import de
`.catalog` :

```python
from .source_binding import MangaSourceBinding  # noqa: F401
```

Ajouter `"MangaSourceBinding"` à `__all__` s'il existe dans ce fichier.

- [ ] **Step 6: Générer la migration**

```bash
.venv/Scripts/python backend/api/manage.py makemigrations animetix --name manga_source_binding
```

Vérifier que le fichier produit est bien `0064_manga_source_binding.py` et qu'il
contient la `CreateModel` **et** l'`AddField` de `is_available`.

- [ ] **Step 7: Lancer les tests pour vérifier qu'ils passent**

Run: `.venv/Scripts/python -m pytest tests/api/test_source_bindings_model.py -q`
Expected: PASS (6 tests)

- [ ] **Step 8: Commit**

```bash
.venv-tools/Scripts/black backend/api/animetix/models/ tests/api/test_source_bindings_model.py
python -m scripts.vault.generate_map
git add backend/api/animetix/models/ backend/api/animetix/migrations/ tests/api/test_source_bindings_model.py vault/carte/
git -c core.autocrlf=false commit -m "feat(manga): une fiche peut connaitre plusieurs sources, une seule active"
```

---

### Task 2: Correspondance de titres

**Files:**
- Create: `backend/core/domain/title_matching.py`
- Test: `tests/core/test_title_matching.py`

**Interfaces:**
- Consumes: rien
- Produces:
  - `normalize_title(raw: str) -> str`
  - `titles_match(candidate: str, known_titles: Iterable[str]) -> bool`

- [ ] **Step 1: Écrire les tests qui échouent**

Créer `tests/core/test_title_matching.py` :

```python
"""Correspondance des titres entre le catalogue et les sources Suwayomi.

C'est la SEULE partie de cette fonctionnalite ou une erreur est invisible : une
regle trop laxiste lie la mauvaise oeuvre sans rien signaler, et personne ne s'en
apercoit avant d'ouvrir un chapitre. D'ou une fonction pure, testee en table.
"""

import pytest
from core.domain.title_matching import normalize_title, titles_match


@pytest.mark.parametrize(
    "brut,attendu",
    [
        ("One Piece", "one piece"),
        ("ONE PIECE", "one piece"),
        ("  One   Piece  ", "one piece"),
        ("L'Attaque des Titans", "lattaque des titans"),
        ("Fullmetal Alchemist: Brotherhood", "fullmetal alchemist brotherhood"),
        ("Re:Zero", "rezero"),
        ("Démon Slayer", "demon slayer"),
        ("", ""),
    ],
)
def test_normalisation(brut, attendu):
    assert normalize_title(brut) == attendu


def test_correspondance_exacte_apres_normalisation():
    assert titles_match("ONE PIECE", ["One Piece"]) is True
    assert titles_match("one   piece", ["One Piece"]) is True


def test_correspondance_sur_un_titre_alternatif():
    assert titles_match("L'Attaque des Titans", ["Shingeki no Kyojin", "L'Attaque des Titans"]) is True


def test_un_sur_titre_n_est_PAS_une_correspondance():
    """Le piege central. « One Piece Digital Colored Comics » commence par
    « One Piece » : l'accepter lierait la fiche a une autre oeuvre, et ca ne se
    verrait qu'en ouvrant un chapitre."""
    assert titles_match("One Piece Digital Colored Comics", ["One Piece"]) is False


def test_un_sous_titre_n_est_PAS_une_correspondance():
    assert titles_match("One", ["One Piece"]) is False


def test_aucun_titre_connu_ne_correspond_jamais():
    assert titles_match("One Piece", []) is False


def test_les_titres_vides_ne_correspondent_a_rien():
    """Sans ce garde, un `title_native` nul normalise en chaine vide ferait
    correspondre TOUTE source qui rend un titre vide."""
    assert titles_match("", ["One Piece", ""]) is False
    assert titles_match("One Piece", ["", None]) is False


def test_les_valeurs_nulles_sont_tolerees():
    """`title_english` et `title_native` sont nullables : les recevoir tels
    quels ne doit pas lever."""
    assert titles_match("One Piece", [None, "One Piece"]) is True
```

- [ ] **Step 2: Lancer les tests pour vérifier qu'ils échouent**

Run: `.venv/Scripts/python -m pytest tests/core/test_title_matching.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'core.domain.title_matching'`

- [ ] **Step 3: Écrire le module**

Créer `backend/core/domain/title_matching.py` :

```python
"""Correspondance de titres entre le catalogue et une source Suwayomi.

Fonctions pures, sans dépendance : la table de tests EST la spécification.
"""

import re
import unicodedata
from typing import Iterable, Optional

# Tout ce qui n'est ni lettre, ni chiffre, ni espace. Les sources ponctuent au
# petit bonheur (`Re:Zero`, `Re Zero`, `Re-Zero`) sans que ce soit une œuvre
# différente.
_NON_ALNUM = re.compile(r"[^\w\s]", re.UNICODE)
_SPACES = re.compile(r"\s+")


def normalize_title(raw: Optional[str]) -> str:
    """Minuscules, accents et ponctuation retirés, espaces compactés."""
    if not raw:
        return ""
    # NFKD sépare la lettre de son accent ; le filtre retire les accents seuls.
    decomposed = unicodedata.normalize("NFKD", raw)
    without_accents = "".join(c for c in decomposed if not unicodedata.combining(c))
    stripped = _NON_ALNUM.sub("", without_accents.lower())
    return _SPACES.sub(" ", stripped).strip()


def titles_match(candidate: Optional[str], known_titles: Iterable[Optional[str]]) -> bool:
    """Correspondance EXACTE après normalisation, jamais approximative.

    Volontairement strict. Accepter un sur-titre lierait la fiche « One Piece »
    à « One Piece Digital Colored Comics » sans que rien ne le signale — et une
    liaison fausse est pire qu'une liaison absente : l'absence se voit, l'erreur
    se lit.

    Un titre vide ne correspond à rien : sans ce garde, un `title_native` nul
    ferait correspondre toute source rendant un titre vide.
    """
    normalized_candidate = normalize_title(candidate)
    if not normalized_candidate:
        return False
    return any(
        normalize_title(known) == normalized_candidate
        for known in known_titles
        if normalize_title(known)
    )
```

- [ ] **Step 4: Lancer les tests pour vérifier qu'ils passent**

Run: `.venv/Scripts/python -m pytest tests/core/test_title_matching.py -q`
Expected: PASS (15 tests)

- [ ] **Step 5: Commit**

```bash
.venv-tools/Scripts/black backend/core/domain/title_matching.py tests/core/test_title_matching.py
.venv-tools/Scripts/mypy backend/core/domain/title_matching.py
git add backend/core/domain/title_matching.py tests/core/test_title_matching.py
git -c core.autocrlf=false commit -m "feat(manga): n accepter qu une correspondance exacte, une liaison fausse est pire qu une absente"
```

---

### Task 3: Service de découverte

**Files:**
- Create: `backend/core/domain/services/source_discovery_service.py`
- Modify: `backend/api/animetix/containers/core_services.py:554-558`
- Test: `tests/api/test_source_discovery.py`

**Interfaces:**
- Consumes: `titles_match` (Task 2), `MangaSourceBinding` (Task 1)
- Produces:
  - `SourceDiscoveryService(suwayomi_adapter, manga_repository)`
  - `.discover(manga_id: str, sources: list[dict], max_sources: int = 40) -> dict`
    rendant `{"bindings": [...], "suggestions": [...], "unreachable": [...]}`
  - `TooManySourcesError`

- [ ] **Step 1: Écrire les tests qui échouent**

Créer `tests/api/test_source_discovery.py` :

```python
"""Découverte des sources d'une fiche.

Aucun appel réseau : l'adaptateur Suwayomi est doublé. Ce qui est vérifié ici
est le COMPORTEMENT de l'éventail — plafond, pannes partielles, refus de
deviner — pas la capacité à joindre un serveur.
"""

from unittest.mock import MagicMock

import pytest
from animetix.models import MangaSourceBinding, MediaItem
from core.domain.services.source_discovery_service import (
    SourceDiscoveryService,
    TooManySourcesError,
)

SOURCES = [
    {
        "id": "111",
        "name": "Scan VF",
        "lang": "fr",
        "pkg": "eu.kanade.tachiyomi.extension.fr.scanvf",
    },
    {
        "id": "222",
        "name": "Mangakawaii",
        "lang": "fr",
        "pkg": "eu.kanade.tachiyomi.extension.fr.mangakawaii",
    },
]


@pytest.fixture
def manga(db):
    return MediaItem.objects.create(
        external_id="one-piece",
        media_type="Manga",
        title="One Piece",
        alternative_titles=["Wan Pisu"],
    )


def _service(search_results, repo_manga):
    adapter = MagicMock()
    adapter.search_manga.side_effect = lambda source_id, **kw: search_results[source_id]
    repository = MagicMock()
    repository.get_manga.return_value = repo_manga
    return SourceDiscoveryService(
        suwayomi_adapter=adapter, manga_repository=repository
    ), adapter


@pytest.mark.django_db
def test_une_correspondance_exacte_cree_une_liaison(manga):
    service, _ = _service(
        {
            "111": {"mangas": [{"id": "42", "title": "One Piece"}]},
            "222": {"mangas": []},
        },
        manga,
    )

    result = service.discover("one-piece", SOURCES)

    assert len(result["bindings"]) == 1
    binding = MangaSourceBinding.objects.get(manga=manga, source_id="111")
    assert binding.suwayomi_manga_id == "42"
    assert binding.source_name == "Scan VF"
    assert binding.lang == "fr"
    assert binding.matched_title == "One Piece"


@pytest.mark.django_db
def test_une_correspondance_approximative_ne_cree_RIEN(manga):
    """Elle part en suggestion. Persister ici lierait la fiche a une autre
    oeuvre sans que personne ne le voie."""
    service, _ = _service(
        {
            "111": {"mangas": [{"id": "99", "title": "One Piece Digital Colored Comics"}]},
            "222": {"mangas": []},
        },
        manga,
    )

    result = service.discover("one-piece", SOURCES)

    assert result["bindings"] == []
    assert len(result["suggestions"]) == 1
    assert result["suggestions"][0]["matched_title"] == "One Piece Digital Colored Comics"
    assert MangaSourceBinding.objects.count() == 0


@pytest.mark.django_db
def test_un_titre_alternatif_suffit(manga):
    service, _ = _service(
        {"111": {"mangas": [{"id": "42", "title": "Wan Pisu"}]}, "222": {"mangas": []}},
        manga,
    )

    result = service.discover("one-piece", SOURCES)

    assert len(result["bindings"]) == 1


@pytest.mark.django_db
def test_une_source_en_panne_n_emporte_pas_les_autres(manga):
    """Une decouverte partielle est un RESULTAT, pas un echec — et les sources
    muettes sont nommees, pas tues."""
    def search(source_id, **kwargs):
        if source_id == "111":
            raise RuntimeError("connexion refusee")
        return {"mangas": [{"id": "7", "title": "One Piece"}]}

    adapter = MagicMock()
    adapter.search_manga.side_effect = search
    repository = MagicMock()
    repository.get_manga.return_value = manga
    service = SourceDiscoveryService(
        suwayomi_adapter=adapter, manga_repository=repository
    )

    result = service.discover("one-piece", SOURCES)

    assert len(result["bindings"]) == 1
    assert result["bindings"][0]["source_id"] == "222"
    assert [u["source_id"] for u in result["unreachable"]] == ["111"]


@pytest.mark.django_db
def test_au_dela_du_plafond_la_demande_est_refusee(manga):
    """Sans plafond, rien n'empeche un client de demander 106 sources et de
    faire payer la machine."""
    service, adapter = _service({}, manga)
    trop = [dict(SOURCES[0], id=str(i)) for i in range(41)]

    with pytest.raises(TooManySourcesError):
        service.discover("one-piece", trop)

    adapter.search_manga.assert_not_called()


@pytest.mark.django_db
def test_relancer_la_decouverte_ne_duplique_pas(manga):
    service, _ = _service(
        {"111": {"mangas": [{"id": "42", "title": "One Piece"}]}, "222": {"mangas": []}},
        manga,
    )

    service.discover("one-piece", SOURCES)
    service.discover("one-piece", SOURCES)

    assert MangaSourceBinding.objects.filter(manga=manga, source_id="111").count() == 1


@pytest.mark.django_db
def test_une_fiche_inconnue_ne_cherche_rien(db):
    service, adapter = _service({}, None)

    result = service.discover("fiche-absente", SOURCES)

    assert result["bindings"] == []
    adapter.search_manga.assert_not_called()
```

- [ ] **Step 2: Lancer les tests pour vérifier qu'ils échouent**

Run: `.venv/Scripts/python -m pytest tests/api/test_source_discovery.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'core.domain.services.source_discovery_service'`

- [ ] **Step 3: Écrire le service**

Créer `backend/core/domain/services/source_discovery_service.py` :

```python
"""Trouve sur quelles sources Suwayomi une fiche existe.

L'éventail vit ici et non côté client — contrairement à `useGlobalSearch`, qui
sert l'explorateur. La différence est le livrable : là-bas un affichage vivant,
ici une liaison DURABLE partagée par tous les visiteurs, qui doit survivre à une
navigation et n'être faite qu'une fois.
"""

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any, Dict, List, Optional

from core.domain.title_matching import titles_match

logger = logging.getLogger("animetix.manga.discovery")

# Huit requêtes de front : ~25 recherches à 1-3 s tiennent alors en ~10 s, sans
# noyer un Suwayomi qui tourne sur une machine à 2 vCPU.
_MAX_WORKERS = 8


class TooManySourcesError(ValueError):
    """Le client a demandé plus de sources que le plafond."""


class SourceDiscoveryService:
    def __init__(self, suwayomi_adapter: Any, manga_repository: Any) -> None:
        self.suwayomi_adapter = suwayomi_adapter
        self.manga_repository = manga_repository

    def discover(
        self,
        manga_id: str,
        sources: List[Dict[str, Any]],
        max_sources: int = 40,
    ) -> Dict[str, List[Dict[str, Any]]]:
        if len(sources) > max_sources:
            raise TooManySourcesError(
                f"{len(sources)} sources demandées, plafond {max_sources}"
            )

        manga = self.manga_repository.get_manga(manga_id)
        if manga is None:
            logger.info("découverte demandée pour une fiche inconnue: %s", manga_id)
            return {"bindings": [], "suggestions": [], "unreachable": []}

        known_titles = self._known_titles(manga)
        bindings: List[Dict[str, Any]] = []
        suggestions: List[Dict[str, Any]] = []
        unreachable: List[Dict[str, Any]] = []

        with ThreadPoolExecutor(max_workers=_MAX_WORKERS) as pool:
            futures = {
                pool.submit(self._search, source, manga.title): source
                for source in sources
            }
            for future in as_completed(futures):
                source = futures[future]
                try:
                    candidates = future.result()
                except Exception as exc:  # noqa: BLE001
                    # Une source en panne n'emporte pas les autres : une
                    # découverte partielle est un résultat, pas un échec.
                    logger.info("source %s muette: %s", source.get("id"), exc)
                    unreachable.append(
                        {"source_id": source.get("id"), "name": source.get("name")}
                    )
                    continue
                self._classify(
                    manga, source, candidates, known_titles, bindings, suggestions
                )

        return {
            "bindings": bindings,
            "suggestions": suggestions,
            "unreachable": unreachable,
        }

    def _search(self, source: Dict[str, Any], query: str) -> List[Dict[str, Any]]:
        response = self.suwayomi_adapter.search_manga(
            source_id=str(source.get("id")), query=query, page=1
        )
        return (response or {}).get("mangas") or []

    @staticmethod
    def _known_titles(manga: Any) -> List[Optional[str]]:
        titles = [
            getattr(manga, "title", None),
            getattr(manga, "title_english", None),
            getattr(manga, "title_native", None),
        ]
        titles.extend(getattr(manga, "alternative_titles", None) or [])
        return titles

    def _classify(
        self,
        manga: Any,
        source: Dict[str, Any],
        candidates: List[Dict[str, Any]],
        known_titles: List[Optional[str]],
        bindings: List[Dict[str, Any]],
        suggestions: List[Dict[str, Any]],
    ) -> None:
        from animetix.models import MangaSourceBinding

        exact = next(
            (c for c in candidates if titles_match(c.get("title"), known_titles)), None
        )
        if exact is None:
            # On rend le MEILLEUR candidat comme suggestion, sans le persister :
            # confirmer est un geste de l'utilisateur, pas une supposition.
            if candidates:
                suggestions.append(self._payload(source, candidates[0]))
            return

        binding, _created = MangaSourceBinding.objects.update_or_create(
            manga=manga,
            source_id=str(source.get("id")),
            defaults={
                "suwayomi_manga_id": str(exact.get("id")),
                "source_name": source.get("name") or "",
                "extension_pkg": source.get("pkg") or "",
                "lang": source.get("lang") or "",
                "matched_title": exact.get("title") or "",
            },
        )
        bindings.append(self._payload(source, exact, binding_id=binding.id))

    @staticmethod
    def _payload(
        source: Dict[str, Any],
        candidate: Dict[str, Any],
        binding_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        return {
            "id": binding_id,
            "source_id": str(source.get("id")),
            "source_name": source.get("name") or "",
            "extension_pkg": source.get("pkg") or "",
            "lang": source.get("lang") or "",
            "suwayomi_manga_id": str(candidate.get("id")),
            "matched_title": candidate.get("title") or "",
        }
```

- [ ] **Step 4: Câbler le service**

Dans `backend/api/animetix/containers/core_services.py`, juste après le bloc
`manga_service` (lignes 554-558) :

```python
    source_discovery_service = providers.Singleton(
        LazyClass(
            "core.domain.services.source_discovery_service",
            "SourceDiscoveryService",
        ),
        suwayomi_adapter=persistence.suwayomi_adapter,
        manga_repository=persistence.manga_repository_adapter,
    )
```

- [ ] **Step 5: Lancer les tests pour vérifier qu'ils passent**

Run: `.venv/Scripts/python -m pytest tests/api/test_source_discovery.py -q`
Expected: PASS (7 tests)

- [ ] **Step 6: Commit**

```bash
.venv-tools/Scripts/black backend/core/domain/services/source_discovery_service.py backend/api/animetix/containers/core_services.py tests/api/test_source_discovery.py
git add backend/core/ backend/api/animetix/containers/ tests/api/test_source_discovery.py
git -c core.autocrlf=false commit -m "feat(manga): eventailler la recherche sur les sources, une panne partielle reste un resultat"
```

---

### Task 4: `upsert_chapter` doit actualiser `external_id`

**Files:**
- Modify: `backend/adapters/persistence/django_manga_repository_adapter.py:35-49`
- Test: `tests/adapters/test_manga_repository_upsert.py`

**Interfaces:**
- Consumes: rien
- Produces: `upsert_chapter` met à jour `title` et `external_id` sur un chapitre
  existant

- [ ] **Step 1: Écrire les tests qui échouent**

Créer `tests/adapters/test_manga_repository_upsert.py` :

```python
"""`upsert_chapter` doit ACTUALISER, pas seulement créer.

Bug existant : `get_or_create` ignore les `defaults` sur une ligne déjà
présente, donc `external_id` ne bougeait jamais. Conséquence directe une fois la
bascule de source livrée : on lirait l'ANCIENNE source en croyant lire la
nouvelle.
"""

import pytest
from adapters.persistence.django_manga_repository_adapter import (
    DjangoMangaRepositoryAdapter,
)
from animetix.models import MangaChapter, MediaItem


@pytest.fixture
def manga(db):
    return MediaItem.objects.create(
        external_id="one-piece", media_type="Manga", title="One Piece"
    )


@pytest.mark.django_db
def test_un_chapitre_neuf_est_cree(manga):
    repo = DjangoMangaRepositoryAdapter()
    chapitre, created = repo.upsert_chapter(manga, 1.0, "Romance Dawn", external_id="a1")
    assert created is True
    assert chapitre.external_id == "a1"


@pytest.mark.django_db
def test_un_chapitre_existant_change_de_source(manga):
    """Le test central. Sans lui, basculer de source laisse les chapitres
    pointer vers l'ancienne et personne ne le voit."""
    repo = DjangoMangaRepositoryAdapter()
    repo.upsert_chapter(manga, 1.0, "Romance Dawn", external_id="scanvf-1")

    chapitre, created = repo.upsert_chapter(
        manga, 1.0, "Chapitre 1", external_id="mangakawaii-1"
    )

    assert created is False
    assert chapitre.external_id == "mangakawaii-1"
    assert chapitre.title == "Chapitre 1"
    assert MangaChapter.objects.filter(manga=manga, number=1.0).count() == 1


@pytest.mark.django_db
def test_un_external_id_nul_n_efface_pas_l_existant(manga):
    """Une source qui ne rend pas d'identifiant ne doit pas effacer un
    identifiant valide — sinon le chapitre devient illisible."""
    repo = DjangoMangaRepositoryAdapter()
    repo.upsert_chapter(manga, 1.0, "Romance Dawn", external_id="scanvf-1")

    chapitre, _ = repo.upsert_chapter(manga, 1.0, "Romance Dawn", external_id=None)

    assert chapitre.external_id == "scanvf-1"
```

- [ ] **Step 2: Lancer les tests pour vérifier qu'ils échouent**

Run: `.venv/Scripts/python -m pytest tests/adapters/test_manga_repository_upsert.py -q`
Expected: FAIL sur `test_un_chapitre_existant_change_de_source` —
`assert 'scanvf-1' == 'mangakawaii-1'`

- [ ] **Step 3: Corriger l'adaptateur**

Dans `backend/adapters/persistence/django_manga_repository_adapter.py`, remplacer
le corps de `upsert_chapter` :

```python
        from animetix.models import MangaChapter

        defaults: dict = {"title": title}
        if external_id is not None:
            defaults["external_id"] = external_id
        # `update_or_create` et NON `get_or_create` : ce dernier ignore les
        # `defaults` sur une ligne existante, donc `external_id` ne bougeait
        # jamais. Après une bascule de source, les chapitres pointaient encore
        # vers l'ancienne — on lisait Scan VF en croyant lire Mangakawaii.
        # Le garde `is not None` reste indispensable : une source qui ne rend
        # pas d'identifiant effacerait sinon un identifiant valide.
        return MangaChapter.objects.update_or_create(
            manga=manga, number=number, defaults=defaults
        )
```

- [ ] **Step 4: Lancer les tests pour vérifier qu'ils passent**

Run: `.venv/Scripts/python -m pytest tests/adapters/test_manga_repository_upsert.py -q`
Expected: PASS (3 tests)

- [ ] **Step 5: Vérifier l'absence de régression sur la synchronisation**

Run: `.venv/Scripts/python -m pytest tests/api -q -k "manga or chapter"`
Expected: PASS

- [ ] **Step 6: Commit**

```bash
.venv-tools/Scripts/black backend/adapters/persistence/django_manga_repository_adapter.py tests/adapters/test_manga_repository_upsert.py
git add backend/adapters/persistence/django_manga_repository_adapter.py tests/adapters/test_manga_repository_upsert.py
git -c core.autocrlf=false commit -m "fix(manga): get_or_create n actualisait jamais external_id, on lisait l ancienne source"
```

---

### Task 5: Résolution de la source dans `manga_service`

**Files:**
- Modify: `backend/core/domain/services/manga_service.py:60-92`
- Test: `tests/api/test_manga_source_resolution.py`

**Interfaces:**
- Consumes: `MangaSourceBinding` (Task 1)
- Produces: `MangaService._resolve_suwayomi_manga_id(manga_id, manga) -> Optional[str]`

- [ ] **Step 1: Écrire les tests qui échouent**

Créer `tests/api/test_manga_source_resolution.py` :

```python
"""Quelle source alimente la ChapterList d'une fiche.

`_sync_chapters_from_external` extrayait la source de l'identifiant
(`suwayomi:<source>:<id>`). Une fiche AniList n'a rien a extraire — c'est
precisement le cas que cette fonctionnalite ouvre.
"""

from unittest.mock import MagicMock

import pytest
from animetix.models import MangaSourceBinding, MediaItem
from core.domain.services.manga_service import MangaService


@pytest.fixture
def service():
    adapter = MagicMock()
    adapter.get_chapters.return_value = []
    repository = MagicMock()
    return MangaService(manga_repository=repository, suwayomi_adapter=adapter), adapter


@pytest.mark.django_db
def test_la_liaison_active_prime_sur_l_identifiant(service):
    """Une oeuvre importee peut etre rebasculee sur une autre source sans que
    son identifiant historique la ramene en arriere au rafraichissement."""
    svc, adapter = service
    manga = MediaItem.objects.create(
        external_id="suwayomi:111:42", media_type="Manga", title="One Piece"
    )
    MangaSourceBinding.objects.create(
        manga=manga,
        source_id="222",
        suwayomi_manga_id="777",
        source_name="Mangakawaii",
        extension_pkg="pkg.mangakawaii",
        lang="fr",
        matched_title="One Piece",
        is_active=True,
    )

    assert svc._resolve_suwayomi_manga_id("suwayomi:111:42", manga) == "777"


@pytest.mark.django_db
def test_sans_liaison_l_identifiant_sert_de_repli(service):
    """Ce repli garde en marche TOUTES les oeuvres deja importees, sans
    migration de donnees ni retro-remplissage."""
    svc, _ = service
    manga = MediaItem.objects.create(
        external_id="suwayomi:111:42", media_type="Manga", title="One Piece"
    )

    assert svc._resolve_suwayomi_manga_id("suwayomi:111:42", manga) == "42"


@pytest.mark.django_db
def test_une_liaison_INACTIVE_ne_sert_pas(service):
    svc, _ = service
    manga = MediaItem.objects.create(
        external_id="suwayomi:111:42", media_type="Manga", title="One Piece"
    )
    MangaSourceBinding.objects.create(
        manga=manga,
        source_id="222",
        suwayomi_manga_id="777",
        source_name="Mangakawaii",
        extension_pkg="pkg.mangakawaii",
        lang="fr",
        matched_title="One Piece",
        is_active=False,
    )

    assert svc._resolve_suwayomi_manga_id("suwayomi:111:42", manga) == "42"


@pytest.mark.django_db
def test_une_fiche_anilist_sans_liaison_n_a_aucune_source(service):
    svc, _ = service
    manga = MediaItem.objects.create(
        external_id="12345", media_type="Manga", title="One Piece"
    )

    assert svc._resolve_suwayomi_manga_id("12345", manga) is None


@pytest.mark.django_db
def test_une_fiche_anilist_AVEC_liaison_est_lisible(service):
    """Le cas que toute la fonctionnalite existe pour servir."""
    svc, _ = service
    manga = MediaItem.objects.create(
        external_id="12345", media_type="Manga", title="One Piece"
    )
    MangaSourceBinding.objects.create(
        manga=manga,
        source_id="222",
        suwayomi_manga_id="777",
        source_name="Mangakawaii",
        extension_pkg="pkg.mangakawaii",
        lang="fr",
        matched_title="One Piece",
        is_active=True,
    )

    assert svc._resolve_suwayomi_manga_id("12345", manga) == "777"
```

- [ ] **Step 2: Lancer les tests pour vérifier qu'ils échouent**

Run: `.venv/Scripts/python -m pytest tests/api/test_manga_source_resolution.py -q`
Expected: FAIL — `AttributeError: 'MangaService' object has no attribute '_resolve_suwayomi_manga_id'`

- [ ] **Step 3: Écrire la résolution**

Dans `backend/core/domain/services/manga_service.py`, ajouter la méthode juste
avant `_sync_chapters_from_external` :

```python
    def _resolve_suwayomi_manga_id(self, manga_id: str, manga: Any) -> Optional[str]:
        """Quelle œuvre Suwayomi alimente cette fiche.

        L'ordre est le contrat :

        1. Une liaison ACTIVE prime. C'est le chemin normal, et c'est ce qui
           permet de rebasculer une œuvre importée sur une autre source sans que
           son identifiant historique la ramène en arrière.
        2. Sinon l'identifiant `suwayomi:<source>:<id>`, comme avant. Ce repli
           garde en marche toutes les œuvres déjà importées, sans migration de
           données ni rétro-remplissage.
        3. Sinon rien : la ChapterList reste vide et la fiche invite à lancer la
           découverte.
        """
        from animetix.models import MangaSourceBinding

        binding = MangaSourceBinding.objects.filter(manga=manga, is_active=True).first()
        if binding is not None:
            return binding.suwayomi_manga_id

        if manga_id.startswith("suwayomi:"):
            parts = manga_id.split(":")
            if len(parts) >= 3:
                return parts[2]
        return None
```

Ajouter `Any` et `Optional` aux imports `typing` du fichier s'ils manquent.

- [ ] **Step 4: Brancher la résolution dans la synchronisation**

Dans le même fichier, remplacer le bloc de `_sync_chapters_from_external` qui
commence par `if manga_id.startswith("suwayomi:") and self.suwayomi_adapter:`
par :

```python
        suwayomi_manga_id = self._resolve_suwayomi_manga_id(manga_id, manga)
        if suwayomi_manga_id and self.suwayomi_adapter:
            logger.info(f"Syncing chapters from Suwayomi for manga {suwayomi_manga_id}")
            chapters_data = self.suwayomi_adapter.get_chapters(suwayomi_manga_id)
            new_chapters = []
            for ch in chapters_data:
                _chapter, created = self.repo.upsert_chapter(
                    manga,
                    float(ch.get("chapterNumber", 0.0) or 0.0),
                    ch.get("name", f"Chapitre {ch.get('chapterNumber')}"),
                    external_id=str(ch.get("id")),
                )
                if created:
                    new_chapters.append(_chapter)
            logger.info(
                f"✅ Synced {len(new_chapters)} chapters from Suwayomi for {manga.title}"
            )
            return
```

- [ ] **Step 5: Lancer les tests pour vérifier qu'ils passent**

Run: `.venv/Scripts/python -m pytest tests/api/test_manga_source_resolution.py -q`
Expected: PASS (5 tests)

- [ ] **Step 6: Vérifier l'absence de régression**

Run: `.venv/Scripts/python -m pytest tests/api tests/adapters -q -k "manga or chapter or suwayomi"`
Expected: PASS

- [ ] **Step 7: Commit**

```bash
.venv-tools/Scripts/black backend/core/domain/services/manga_service.py tests/api/test_manga_source_resolution.py
git add backend/core/domain/services/manga_service.py tests/api/test_manga_source_resolution.py
git -c core.autocrlf=false commit -m "feat(manga): une fiche AniList sans identifiant suwayomi peut enfin designer sa source"
```

---

### Task 6: Service de bascule

**Files:**
- Create: `backend/core/domain/services/source_activation_service.py`
- Modify: `backend/api/animetix/containers/core_services.py`
- Test: `tests/api/test_source_activation.py`

**Interfaces:**
- Consumes: `MangaSourceBinding` (Task 1), `upsert_chapter` corrigé (Task 4)
- Produces:
  - `SourceActivationService(suwayomi_adapter, manga_repository)`
  - `.activate(binding_id: int) -> dict` rendant
    `{"binding_id": int, "synced": int, "unavailable": int}`

- [ ] **Step 1: Écrire les tests qui échouent**

Créer `tests/api/test_source_activation.py` :

```python
"""Bascule d'une fiche vers une autre source.

Le principe verrouille ici : on GARDE ce qui reste vrai d'une source a l'autre,
on JETTE ce qui devient un mensonge.
"""

from unittest.mock import MagicMock

import pytest
from animetix.models import (
    MangaChapter,
    MangaPage,
    MangaReadingProgress,
    MangaSourceBinding,
    MediaItem,
)
from core.domain.services.source_activation_service import SourceActivationService
from django.contrib.auth import get_user_model


@pytest.fixture
def manga(db):
    return MediaItem.objects.create(
        external_id="one-piece", media_type="Manga", title="One Piece"
    )


@pytest.fixture
def bindings(manga):
    ancienne = MangaSourceBinding.objects.create(
        manga=manga, source_id="111", suwayomi_manga_id="42",
        source_name="Scan VF", extension_pkg="pkg.scanvf", lang="fr",
        matched_title="One Piece", is_active=True,
    )
    nouvelle = MangaSourceBinding.objects.create(
        manga=manga, source_id="222", suwayomi_manga_id="777",
        source_name="Mangakawaii", extension_pkg="pkg.mangakawaii", lang="fr",
        matched_title="One Piece", is_active=False,
    )
    return ancienne, nouvelle


def _service(chapters):
    from adapters.persistence.django_manga_repository_adapter import (
        DjangoMangaRepositoryAdapter,
    )

    adapter = MagicMock()
    adapter.get_chapters.return_value = chapters
    return SourceActivationService(
        suwayomi_adapter=adapter, manga_repository=DjangoMangaRepositoryAdapter()
    )


@pytest.mark.django_db
def test_activer_desactive_la_precedente(manga, bindings):
    ancienne, nouvelle = bindings
    _service([{"id": "n1", "chapterNumber": 1.0, "name": "Ch.1"}]).activate(nouvelle.id)

    ancienne.refresh_from_db()
    nouvelle.refresh_from_db()
    assert ancienne.is_active is False
    assert nouvelle.is_active is True


@pytest.mark.django_db
def test_les_chapitres_pointent_vers_la_nouvelle_source(manga, bindings):
    _, nouvelle = bindings
    MangaChapter.objects.create(manga=manga, number=1.0, title="Ch.1", external_id="v1")

    _service([{"id": "n1", "chapterNumber": 1.0, "name": "Chapitre 1"}]).activate(nouvelle.id)

    chapitre = MangaChapter.objects.get(manga=manga, number=1.0)
    assert chapitre.external_id == "n1"


@pytest.mark.django_db
def test_is_read_et_les_signets_SURVIVENT(manga, bindings):
    """« J'en suis au chapitre 500 » reste vrai quelle que soit la source."""
    _, nouvelle = bindings
    user = get_user_model().objects.create_user(username="lecteur", password="x")
    chapitre = MangaChapter.objects.create(manga=manga, number=1.0, external_id="v1")
    MangaReadingProgress.objects.create(
        user=user, chapter=chapitre, is_read=True, is_bookmarked=True, last_page_read=14
    )

    _service([{"id": "n1", "chapterNumber": 1.0, "name": "Ch.1"}]).activate(nouvelle.id)

    progression = MangaReadingProgress.objects.get(user=user, chapter=chapitre)
    assert progression.is_read is True
    assert progression.is_bookmarked is True


@pytest.mark.django_db
def test_last_page_read_est_REMIS_A_ZERO(manga, bindings):
    """La page 14 d'une source n'est pas la page 14 d'une autre : la conserver
    rouvrirait le chapitre au mauvais endroit EN PRETENDANT que c'est le bon."""
    _, nouvelle = bindings
    user = get_user_model().objects.create_user(username="lecteur", password="x")
    chapitre = MangaChapter.objects.create(manga=manga, number=1.0, external_id="v1")
    MangaReadingProgress.objects.create(
        user=user, chapter=chapitre, is_read=True, last_page_read=14
    )

    _service([{"id": "n1", "chapterNumber": 1.0, "name": "Ch.1"}]).activate(nouvelle.id)

    assert MangaReadingProgress.objects.get(user=user, chapter=chapitre).last_page_read == 0


@pytest.mark.django_db
def test_un_chapitre_absent_devient_indisponible_sans_perdre_sa_progression(manga, bindings):
    """Le supprimer emporterait la progression par CASCADE. On le marque."""
    _, nouvelle = bindings
    user = get_user_model().objects.create_user(username="lecteur", password="x")
    orphelin = MangaChapter.objects.create(manga=manga, number=99.0, external_id="v99")
    MangaReadingProgress.objects.create(user=user, chapter=orphelin, is_read=True)

    _service([{"id": "n1", "chapterNumber": 1.0, "name": "Ch.1"}]).activate(nouvelle.id)

    orphelin.refresh_from_db()
    assert orphelin.is_available is False
    assert MangaReadingProgress.objects.get(user=user, chapter=orphelin).is_read is True


@pytest.mark.django_db
def test_un_chapitre_revu_redevient_disponible(manga, bindings):
    _, nouvelle = bindings
    chapitre = MangaChapter.objects.create(
        manga=manga, number=1.0, external_id="v1", is_available=False
    )

    _service([{"id": "n1", "chapterNumber": 1.0, "name": "Ch.1"}]).activate(nouvelle.id)

    chapitre.refresh_from_db()
    assert chapitre.is_available is True


@pytest.mark.django_db
def test_les_pages_de_l_ancienne_source_sont_purgees(manga, bindings):
    """Elles appartiennent a l'ancienne source, et rien n'a de progression
    accrochee a elles."""
    _, nouvelle = bindings
    chapitre = MangaChapter.objects.create(manga=manga, number=1.0, external_id="v1")
    MangaPage.objects.create(chapter=chapitre, number=0, image_url="http://vieux/0.jpg")

    _service([{"id": "n1", "chapterNumber": 1.0, "name": "Ch.1"}]).activate(nouvelle.id)

    assert MangaPage.objects.filter(chapter=chapitre).count() == 0


@pytest.mark.django_db
def test_les_pages_d_un_chapitre_INCHANGE_sont_conservees(manga, bindings):
    """Reactiver la meme source ne doit pas jeter le cache : seuls les chapitres
    dont l'external_id CHANGE sont purges."""
    _, nouvelle = bindings
    chapitre = MangaChapter.objects.create(manga=manga, number=1.0, external_id="n1")
    MangaPage.objects.create(chapter=chapitre, number=0, image_url="http://ok/0.jpg")

    _service([{"id": "n1", "chapterNumber": 1.0, "name": "Ch.1"}]).activate(nouvelle.id)

    assert MangaPage.objects.filter(chapter=chapitre).count() == 1
```

- [ ] **Step 2: Lancer les tests pour vérifier qu'ils échouent**

Run: `.venv/Scripts/python -m pytest tests/api/test_source_activation.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'core.domain.services.source_activation_service'`

- [ ] **Step 3: Écrire le service**

Créer `backend/core/domain/services/source_activation_service.py` :

```python
"""Bascule une fiche manga d'une source Suwayomi à une autre.

Principe : on garde ce qui reste vrai d'une source à l'autre, on jette ce qui
devient un mensonge.
"""

import logging
from typing import Any, Dict, List

from django.db import transaction
from django.utils import timezone

logger = logging.getLogger("animetix.manga.activation")


class SourceActivationService:
    def __init__(self, suwayomi_adapter: Any, manga_repository: Any) -> None:
        self.suwayomi_adapter = suwayomi_adapter
        self.manga_repository = manga_repository

    @transaction.atomic
    def activate(self, binding_id: int) -> Dict[str, int]:
        from animetix.models import MangaPage, MangaReadingProgress, MangaSourceBinding

        binding = MangaSourceBinding.objects.select_related("manga").get(pk=binding_id)
        manga = binding.manga

        # Désactiver AVANT d'activer : la contrainte partielle
        # `one_active_binding_per_manga` refuserait deux actives simultanées.
        MangaSourceBinding.objects.filter(manga=manga, is_active=True).exclude(
            pk=binding.pk
        ).update(is_active=False)
        binding.is_active = True
        binding.last_synced_at = timezone.now()
        binding.save(update_fields=["is_active", "last_synced_at"])

        chapters: List[Dict[str, Any]] = (
            self.suwayomi_adapter.get_chapters(binding.suwayomi_manga_id) or []
        )

        seen_numbers = []
        changed_chapter_ids = []
        for raw in chapters:
            number = float(raw.get("chapterNumber", 0.0) or 0.0)
            external_id = str(raw.get("id"))
            previous = self._existing_external_id(manga, number)
            chapter, _created = self.manga_repository.upsert_chapter(
                manga,
                number,
                raw.get("name", f"Chapitre {number}"),
                external_id=external_id,
            )
            seen_numbers.append(number)
            if not chapter.is_available:
                chapter.is_available = True
                chapter.save(update_fields=["is_available"])
            if previous is not None and previous != external_id:
                changed_chapter_ids.append(chapter.id)

        # Les chapitres dont la source a changé : leurs pages en cache
        # appartiennent à l'ancienne source, et `last_page_read` n'y a plus de
        # sens — la page 14 d'une source n'est pas la page 14 d'une autre.
        # `is_read` et `is_bookmarked` restent vrais et ne sont pas touchés.
        if changed_chapter_ids:
            MangaPage.objects.filter(chapter_id__in=changed_chapter_ids).delete()
            MangaReadingProgress.objects.filter(
                chapter_id__in=changed_chapter_ids
            ).update(last_page_read=0)

        # Absents de la nouvelle source : marqués, JAMAIS supprimés — la
        # progression est en CASCADE sur le chapitre.
        unavailable = self._mark_unavailable(manga, seen_numbers)

        logger.info(
            "bascule de %s vers %s: %d chapitres, %d indisponibles",
            manga.title,
            binding.source_name,
            len(seen_numbers),
            unavailable,
        )
        return {
            "binding_id": binding.id,
            "synced": len(seen_numbers),
            "unavailable": unavailable,
        }

    @staticmethod
    def _existing_external_id(manga: Any, number: float):
        from animetix.models import MangaChapter

        return (
            MangaChapter.objects.filter(manga=manga, number=number)
            .values_list("external_id", flat=True)
            .first()
        )

    @staticmethod
    def _mark_unavailable(manga: Any, seen_numbers: List[float]) -> int:
        from animetix.models import MangaChapter

        return (
            MangaChapter.objects.filter(manga=manga)
            .exclude(number__in=seen_numbers)
            .update(is_available=False)
        )
```

- [ ] **Step 4: Câbler le service**

Dans `backend/api/animetix/containers/core_services.py`, après
`source_discovery_service` :

```python
    source_activation_service = providers.Singleton(
        LazyClass(
            "core.domain.services.source_activation_service",
            "SourceActivationService",
        ),
        suwayomi_adapter=persistence.suwayomi_adapter,
        manga_repository=persistence.manga_repository_adapter,
    )
```

- [ ] **Step 5: Lancer les tests pour vérifier qu'ils passent**

Run: `.venv/Scripts/python -m pytest tests/api/test_source_activation.py -q`
Expected: PASS (8 tests)

- [ ] **Step 6: Commit**

```bash
.venv-tools/Scripts/black backend/core/domain/services/source_activation_service.py backend/api/animetix/containers/core_services.py tests/api/test_source_activation.py
git add backend/core/ backend/api/animetix/containers/ tests/api/test_source_activation.py
git -c core.autocrlf=false commit -m "feat(manga): basculer de source garde is_read et jette last_page_read, qui devient faux"
```

---

### Task 7: Les trois vues et le sérialiseur

**Files:**
- Create: `backend/api/animetix/api/core/manga/source_bindings.py`
- Create: `backend/api/animetix/serializers/source_binding.py`
- Modify: `backend/api/animetix/serializers/__init__.py`
- Modify: `backend/api/animetix/api/core/__init__.py`
- Modify: `backend/api/animetix/urls/domains/manga_urls.py`
- Modify: `schema.yaml`, `frontend/src/types/api.d.ts`
- Test: `tests/api/test_source_bindings_views.py`

**Interfaces:**
- Consumes: `SourceDiscoveryService` (Task 3), `SourceActivationService` (Task 6)
- Produces: routes `api_manga_source_bindings`,
  `api_manga_source_bindings_discover`, `api_manga_source_binding_activate`

- [ ] **Step 1: Écrire les tests qui échouent**

Créer `tests/api/test_source_bindings_views.py` :

```python
"""Routes des liaisons de sources.

La regle de permission n'est pas cosmetique : la DECOUVERTE reveille la VM
Suwayomi et lance des recherches, la LECTURE des liaisons ne touche a rien.
"""

from unittest.mock import MagicMock

import pytest
from animetix.containers import Container
from animetix.models import MangaSourceBinding, MediaItem
from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APIClient


@pytest.fixture
def manga(db):
    return MediaItem.objects.create(
        external_id="one-piece", media_type="Manga", title="One Piece"
    )


@pytest.fixture
def binding(manga):
    return MangaSourceBinding.objects.create(
        manga=manga, source_id="111", suwayomi_manga_id="42",
        source_name="Scan VF", extension_pkg="pkg.scanvf", lang="fr",
        matched_title="One Piece", chapter_count=1196,
    )


@pytest.fixture
def auth_client(db):
    user = get_user_model().objects.create_user(username="lecteur", password="x")
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def discovery():
    fake = MagicMock()
    fake.discover.return_value = {"bindings": [], "suggestions": [], "unreachable": []}
    Container.core.source_discovery_service.override(fake)
    yield fake
    Container.core.source_discovery_service.reset_last_overriding()
    Container.core.source_discovery_service.reset()


@pytest.mark.django_db
def test_lire_les_liaisons_est_public_et_ne_touche_PAS_suwayomi(manga, binding):
    """Le dividende des colonnes denormalisees : un visiteur anonyme, machine
    eteinte, voit ou l'oeuvre existe."""
    fake_adapter = MagicMock()
    Container.persistence.suwayomi_adapter.override(fake_adapter)
    try:
        res = APIClient().get(
            reverse("api_manga_source_bindings", args=["one-piece"])
        )
    finally:
        Container.persistence.suwayomi_adapter.reset_last_overriding()
        Container.persistence.suwayomi_adapter.reset()

    assert res.status_code == 200
    body = res.json()
    assert body[0]["source_name"] == "Scan VF"
    assert body[0]["lang"] == "fr"
    assert body[0]["chapter_count"] == 1196
    fake_adapter.assert_not_called()
    assert not fake_adapter.method_calls


@pytest.mark.django_db
def test_la_decouverte_est_refusee_a_un_anonyme(manga, discovery):
    res = APIClient().post(
        reverse("api_manga_source_bindings_discover", args=["one-piece"]),
        {"sources": [{"id": "111", "name": "Scan VF", "lang": "fr", "pkg": "p"}]},
        format="json",
    )

    assert res.status_code in (401, 403)
    discovery.discover.assert_not_called()


@pytest.mark.django_db
def test_la_decouverte_transmet_les_sources_du_client(manga, discovery, auth_client):
    sources = [{"id": "111", "name": "Scan VF", "lang": "fr", "pkg": "p"}]

    res = auth_client.post(
        reverse("api_manga_source_bindings_discover", args=["one-piece"]),
        {"sources": sources},
        format="json",
    )

    assert res.status_code == 200
    discovery.discover.assert_called_once_with("one-piece", sources)


@pytest.mark.django_db
def test_au_dela_du_plafond_la_reponse_est_un_400_explicite(manga, auth_client):
    """400 et non une troncature silencieuse : tronquer ferait croire a une
    decouverte complete."""
    from core.domain.services.source_discovery_service import TooManySourcesError

    fake = MagicMock()
    fake.discover.side_effect = TooManySourcesError("41 > 40")
    Container.core.source_discovery_service.override(fake)
    try:
        res = auth_client.post(
            reverse("api_manga_source_bindings_discover", args=["one-piece"]),
            {"sources": [{"id": str(i)} for i in range(41)]},
            format="json",
        )
    finally:
        Container.core.source_discovery_service.reset_last_overriding()
        Container.core.source_discovery_service.reset()

    assert res.status_code == 400
    assert res.json()["error"] == "too_many_sources"


@pytest.mark.django_db
def test_activer_est_refuse_a_un_anonyme(binding):
    res = APIClient().post(
        reverse("api_manga_source_binding_activate", args=[binding.id])
    )
    assert res.status_code in (401, 403)


@pytest.mark.django_db
def test_activer_appelle_le_service(binding, auth_client):
    fake = MagicMock()
    fake.activate.return_value = {"binding_id": binding.id, "synced": 3, "unavailable": 0}
    Container.core.source_activation_service.override(fake)
    try:
        res = auth_client.post(
            reverse("api_manga_source_binding_activate", args=[binding.id])
        )
    finally:
        Container.core.source_activation_service.reset_last_overriding()
        Container.core.source_activation_service.reset()

    assert res.status_code == 200
    assert res.json()["synced"] == 3
    fake.activate.assert_called_once_with(binding.id)
```

- [ ] **Step 2: Lancer les tests pour vérifier qu'ils échouent**

Run: `.venv/Scripts/python -m pytest tests/api/test_source_bindings_views.py -q`
Expected: FAIL — `NoReverseMatch: Reverse for 'api_manga_source_bindings' not found`

- [ ] **Step 3: Écrire le sérialiseur**

Créer `backend/api/animetix/serializers/source_binding.py` :

```python
from rest_framework import serializers

from ..models import MangaSourceBinding


class MangaSourceBindingSerializer(serializers.ModelSerializer):
    """Tout ce que la fiche affiche vient d'ici — et de nulle part ailleurs.

    Aucun champ n'exige d'appeler Suwayomi : c'est ce qui permet à la fiche de
    s'afficher machine éteinte.
    """

    class Meta:
        model = MangaSourceBinding
        fields = [
            "id",
            "source_id",
            "suwayomi_manga_id",
            "source_name",
            "extension_pkg",
            "lang",
            "matched_title",
            "chapter_count",
            "is_active",
            "last_synced_at",
        ]
```

Dans `backend/api/animetix/serializers/__init__.py`, ajouter :

```python
from .source_binding import MangaSourceBindingSerializer  # noqa: F401
```

- [ ] **Step 4: Écrire les vues**

Créer `backend/api/animetix/api/core/manga/source_bindings.py` :

```python
"""Les sources Suwayomi d'une fiche manga : lister, découvrir, activer.

La règle de permission suit le coût. Lister ne touche à rien et reste public.
Découvrir réveille la VM et lance des recherches : compte requis. Activer
resynchronise les chapitres : compte requis.
"""

from core.domain.services.source_discovery_service import TooManySourcesError
from dependency_injector.wiring import Provide, inject
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from .....containers import Container
from .....models import MangaSourceBinding
from .....serializers import MangaSourceBindingSerializer


class MangaSourceBindingListView(APIView):
    """Public, et sans un seul appel à Suwayomi."""

    permission_classes = [permissions.AllowAny]

    def get(self, request, media_id):
        bindings = MangaSourceBinding.objects.filter(
            manga__external_id=media_id, manga__media_type="Manga"
        ).order_by("extension_pkg", "lang")
        return Response(MangaSourceBindingSerializer(bindings, many=True).data)


class MangaSourceBindingDiscoverView(APIView):
    """La découverte réveille la machine : elle exige un compte."""

    permission_classes = [permissions.IsAuthenticated]

    @inject
    def __init__(
        self, discovery=Provide[Container.core.source_discovery_service], **kwargs
    ):
        super().__init__(**kwargs)
        self.discovery = discovery

    def post(self, request, media_id):
        sources = request.data.get("sources") or []
        if not isinstance(sources, list):
            return Response(
                {"error": "invalid_sources", "message": "`sources` doit être une liste."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            result = self.discovery.discover(media_id, sources)
        except TooManySourcesError as exc:
            # 400 explicite et non une troncature : tronquer ferait croire à une
            # découverte complète alors qu'elle serait partielle.
            return Response(
                {"error": "too_many_sources", "message": str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response(result)


class MangaSourceBindingActivateView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    @inject
    def __init__(
        self, activation=Provide[Container.core.source_activation_service], **kwargs
    ):
        super().__init__(**kwargs)
        self.activation = activation

    def post(self, request, binding_id):
        try:
            result = self.activation.activate(int(binding_id))
        except MangaSourceBinding.DoesNotExist:
            return Response(
                {"error": "binding_not_found"}, status=status.HTTP_404_NOT_FOUND
            )
        return Response(result)
```

Dans `backend/api/animetix/api/core/__init__.py`, ajouter à côté des autres
imports manga :

```python
from .manga.source_bindings import (  # noqa: F401
    MangaSourceBindingActivateView,
    MangaSourceBindingDiscoverView,
    MangaSourceBindingListView,
)
```

- [ ] **Step 5: Déclarer les routes**

Dans `backend/api/animetix/urls/domains/manga_urls.py`, juste avant la route
`media/Manga/<str:media_id>/chapters/` :

```python
    path(
        "media/Manga/<str:media_id>/source-bindings/",
        api_views.MangaSourceBindingListView.as_view(),
        name="api_manga_source_bindings",
    ),
    path(
        "media/Manga/<str:media_id>/source-bindings/discover/",
        api_views.MangaSourceBindingDiscoverView.as_view(),
        name="api_manga_source_bindings_discover",
    ),
    path(
        "manga/source-bindings/<int:binding_id>/activate/",
        api_views.MangaSourceBindingActivateView.as_view(),
        name="api_manga_source_binding_activate",
    ),
```

- [ ] **Step 6: Lancer les tests pour vérifier qu'ils passent**

Run: `.venv/Scripts/python -m pytest tests/api/test_source_bindings_views.py -q`
Expected: PASS (6 tests)

- [ ] **Step 7: Régénérer le schéma**

```bash
.venv/Scripts/python scripts/sync_api.py
git diff --stat schema.yaml frontend/src/types/api.d.ts
```

Ne jamais régénérer autrement : `sync_api.py` force SQLite, et un schéma produit
sur Postgres porte des bornes int32 au lieu des int64 attendus par la CI.

- [ ] **Step 8: Commit**

```bash
.venv-tools/Scripts/black backend/api/animetix/ tests/api/test_source_bindings_views.py
python -m scripts.vault.generate_map
git add backend/api/animetix/ tests/api/test_source_bindings_views.py schema.yaml frontend/src/types/api.d.ts vault/carte/
git -c core.autocrlf=false commit -m "feat(manga): lister les sources d une fiche sans jamais reveiller la machine"
```

---

### Task 8: Front — service et groupement

**Files:**
- Create: `frontend/src/features/media/sources/sourceBindingsService.ts`
- Create: `frontend/src/features/media/sources/groupBindings.ts`
- Test: `frontend/src/features/media/sources/__tests__/groupBindings.test.ts`

**Interfaces:**
- Consumes: les trois routes (Task 7)
- Produces:
  - type `SourceBinding` (`id`, `source_id`, `suwayomi_manga_id`,
    `source_name`, `extension_pkg`, `lang`, `matched_title`, `chapter_count`,
    `is_active`)
  - `groupBindingsByExtension(bindings: SourceBinding[]): ExtensionGroup[]` où
    `ExtensionGroup = { pkg: string; name: string; bindings: SourceBinding[] }`
  - `sourceBindingsService.list/discover/activate`

- [ ] **Step 1: Écrire les tests qui échouent**

Créer `frontend/src/features/media/sources/__tests__/groupBindings.test.ts` :

```typescript
import { describe, it, expect } from 'vitest';
import { groupBindingsByExtension } from '../groupBindings';
import type { SourceBinding } from '../sourceBindingsService';

const binding = (over: Partial<SourceBinding>): SourceBinding => ({
  id: 1,
  source_id: '111',
  suwayomi_manga_id: '42',
  source_name: 'MangaDex',
  extension_pkg: 'pkg.mangadex',
  lang: 'en',
  matched_title: 'One Piece',
  chapter_count: 100,
  is_active: false,
  ...over,
});

describe('groupBindingsByExtension', () => {
  it('regroupe les langues sous leur extension', () => {
    const groups = groupBindingsByExtension([
      binding({ id: 1, lang: 'en' }),
      binding({ id: 2, lang: 'fr' }),
      binding({ id: 3, extension_pkg: 'pkg.scanvf', source_name: 'Scan VF', lang: 'fr' }),
    ]);

    expect(groups).toHaveLength(2);
    expect(groups[0].pkg).toBe('pkg.mangadex');
    expect(groups[0].bindings.map((b) => b.lang)).toEqual(['en', 'fr']);
    expect(groups[1].pkg).toBe('pkg.scanvf');
  });

  it('remonte en tête l extension qui porte la source active', () => {
    // La source active décide de ce que la ChapterList affiche : l'enterrer
    // sous dix extensions obligerait à la chercher.
    const groups = groupBindingsByExtension([
      binding({ id: 1, extension_pkg: 'pkg.aaa', source_name: 'AAA' }),
      binding({ id: 2, extension_pkg: 'pkg.zzz', source_name: 'ZZZ', is_active: true }),
    ]);

    expect(groups[0].pkg).toBe('pkg.zzz');
  });

  it('trie les langues par ordre alphabétique dans une extension', () => {
    const groups = groupBindingsByExtension([
      binding({ id: 1, lang: 'fr' }),
      binding({ id: 2, lang: 'de' }),
      binding({ id: 3, lang: 'en' }),
    ]);

    expect(groups[0].bindings.map((b) => b.lang)).toEqual(['de', 'en', 'fr']);
  });

  it('rend un tableau vide sans liaison', () => {
    expect(groupBindingsByExtension([])).toEqual([]);
  });

  it('une liaison sans extension est sa PROPRE extension', () => {
    // Sinon toutes les liaisons sans `extension_pkg` fusionneraient en une
    // seule et l'utilisateur en perdrait — même piège que dans
    // `groupSourcesByExtension`.
    const groups = groupBindingsByExtension([
      binding({ id: 1, extension_pkg: '', source_id: 'a' }),
      binding({ id: 2, extension_pkg: '', source_id: 'b' }),
    ]);

    expect(groups).toHaveLength(2);
  });
});
```

- [ ] **Step 2: Lancer les tests pour vérifier qu'ils échouent**

Run: `cd frontend && npx vitest run src/features/media/sources`
Expected: FAIL — `Failed to resolve import "../groupBindings"`

- [ ] **Step 3: Écrire le service**

Créer `frontend/src/features/media/sources/sourceBindingsService.ts` :

```typescript
import { apiClient } from '../../../utils/apiClient';

export interface SourceBinding {
  id: number;
  source_id: string;
  suwayomi_manga_id: string;
  source_name: string;
  extension_pkg: string;
  lang: string;
  matched_title: string;
  chapter_count: number | null;
  is_active: boolean;
}

export interface DiscoverResult {
  bindings: SourceBinding[];
  suggestions: SourceBinding[];
  unreachable: { source_id: string; name: string }[];
}

/** Une source telle que l'explorateur la connaît, réduite à ce que la
 *  découverte a besoin de recevoir. */
export interface ProbeSource {
  id: string;
  name: string;
  lang: string;
  pkg?: string;
}

export const sourceBindingsService = {
  /** Public, et sans réveil de machine : tout vient de la base. */
  list: async (mediaId: string): Promise<SourceBinding[]> =>
    apiClient(`/api/v1/media/Manga/${encodeURIComponent(mediaId)}/source-bindings/`, {
      skipToast: true,
    }),

  discover: async (mediaId: string, sources: ProbeSource[]): Promise<DiscoverResult> =>
    apiClient(
      `/api/v1/media/Manga/${encodeURIComponent(mediaId)}/source-bindings/discover/`,
      { method: 'POST', body: JSON.stringify({ sources }), skipToast: true },
    ),

  activate: async (bindingId: number): Promise<{ synced: number; unavailable: number }> =>
    apiClient(`/api/v1/manga/source-bindings/${bindingId}/activate/`, {
      method: 'POST',
      skipToast: true,
    }),
};
```

- [ ] **Step 4: Écrire le groupement**

Créer `frontend/src/features/media/sources/groupBindings.ts` :

```typescript
import type { SourceBinding } from './sourceBindingsService';

export interface ExtensionGroup {
  pkg: string;
  name: string;
  bindings: SourceBinding[];
}

/**
 * Range les liaisons par extension, puis par langue.
 *
 * L'extension qui porte la source ACTIVE remonte en tête : c'est elle qui
 * décide de ce que la liste de chapitres affiche, et l'enterrer sous dix autres
 * obligerait à la chercher.
 */
export function groupBindingsByExtension(bindings: SourceBinding[]): ExtensionGroup[] {
  const byExtension = new Map<string, SourceBinding[]>();
  for (const binding of bindings) {
    // Une liaison sans extension est sa PROPRE extension, clé sur sa source :
    // sans ça, toutes fusionneraient en une seule et l'utilisateur en perdrait.
    const key = binding.extension_pkg || `source:${binding.source_id}`;
    const bucket = byExtension.get(key);
    if (bucket) bucket.push(binding);
    else byExtension.set(key, [binding]);
  }

  const groups: ExtensionGroup[] = [...byExtension.entries()].map(([pkg, items]) => ({
    pkg,
    name: items[0].source_name,
    bindings: [...items].sort((a, b) => a.lang.localeCompare(b.lang)),
  }));

  return groups.sort((a, b) => {
    const aActive = a.bindings.some((x) => x.is_active) ? 0 : 1;
    const bActive = b.bindings.some((x) => x.is_active) ? 0 : 1;
    return aActive - bActive;
  });
}
```

- [ ] **Step 5: Lancer les tests pour vérifier qu'ils passent**

Run: `cd frontend && npx vitest run src/features/media/sources`
Expected: PASS (5 tests)

- [ ] **Step 6: Commit**

```bash
cd frontend && npm run check-types && cd ..
git add frontend/src/features/media/sources/
git -c core.autocrlf=false commit -m "feat(front): ranger les sources d une fiche par extension puis par langue"
```

---

### Task 9: Front — la section dans la fiche

**Files:**
- Create: `frontend/src/features/media/sources/SourceBindingsSection.tsx`
- Create: `frontend/src/features/media/sources/useSourceBindings.ts`
- Create: `frontend/src/features/media/sources/__tests__/SourceBindingsSection.test.tsx`
- Modify: `frontend/src/pages/media/MediaDetailPage.tsx:281-286`

**Interfaces:**
- Consumes: `sourceBindingsService`, `groupBindingsByExtension` (Task 8)
- Produces: `<SourceBindingsSection mediaId={string} />`

- [ ] **Step 1: Écrire les tests qui échouent**

Créer `frontend/src/features/media/sources/__tests__/SourceBindingsSection.test.tsx` :

```tsx
import React from 'react';
import { render, screen, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { SourceBindingsSection } from '../SourceBindingsSection';
import { sourceBindingsService } from '../sourceBindingsService';
import { useAuthStore } from '../../../../store/authStore';

vi.mock('../sourceBindingsService', () => ({
  sourceBindingsService: { list: vi.fn(), discover: vi.fn(), activate: vi.fn() },
}));

const binding = (over: Record<string, unknown> = {}) => ({
  id: 1,
  source_id: '111',
  suwayomi_manga_id: '42',
  source_name: 'Mangakawaii',
  extension_pkg: 'pkg.mangakawaii',
  lang: 'fr',
  matched_title: 'One Piece',
  chapter_count: 308,
  is_active: true,
  ...over,
});

beforeEach(() => {
  vi.clearAllMocks();
  useAuthStore.setState({ isAuthenticated: false, user: null });
});

describe('SourceBindingsSection', () => {
  it('affiche extension, langue et nombre de chapitres', async () => {
    vi.mocked(sourceBindingsService.list).mockResolvedValue([binding()] as never);

    render(<SourceBindingsSection mediaId="one-piece" />);

    expect(await screen.findByText(/Mangakawaii/)).toBeInTheDocument();
    expect(screen.getByText(/fr/)).toBeInTheDocument();
    expect(screen.getByText(/308/)).toBeInTheDocument();
  });

  it('n appelle JAMAIS la découverte au montage', async () => {
    // Le cœur du modèle de coût : ouvrir une fiche ne doit pas réveiller la VM.
    vi.mocked(sourceBindingsService.list).mockResolvedValue([binding()] as never);

    render(<SourceBindingsSection mediaId="one-piece" />);
    await screen.findByText(/Mangakawaii/);

    expect(sourceBindingsService.discover).not.toHaveBeenCalled();
  });

  it('signale un titre qui diffère de celui de la fiche', async () => {
    vi.mocked(sourceBindingsService.list).mockResolvedValue([
      binding({ matched_title: 'One Piece Digital Colored Comics' }),
    ] as never);

    render(<SourceBindingsSection mediaId="one-piece" mangaTitle="One Piece" />);

    expect(
      await screen.findByText(/One Piece Digital Colored Comics/),
    ).toBeInTheDocument();
  });

  it('cache le bouton de découverte à un visiteur anonyme', async () => {
    vi.mocked(sourceBindingsService.list).mockResolvedValue([] as never);

    render(<SourceBindingsSection mediaId="one-piece" />);

    await waitFor(() => expect(sourceBindingsService.list).toHaveBeenCalled());
    expect(screen.queryByRole('button', { name: /chercher où lire/i })).toBeNull();
  });

  it('montre le bouton à un compte connecté', async () => {
    useAuthStore.setState({ isAuthenticated: true, user: { is_staff: false } as never });
    vi.mocked(sourceBindingsService.list).mockResolvedValue([] as never);

    render(<SourceBindingsSection mediaId="one-piece" />);

    expect(
      await screen.findByRole('button', { name: /chercher où lire/i }),
    ).toBeInTheDocument();
  });

  it('distingue « jamais cherché » de « cherché, rien trouvé »', async () => {
    vi.mocked(sourceBindingsService.list).mockResolvedValue([] as never);

    render(<SourceBindingsSection mediaId="one-piece" />);

    // Sans découverte lancée, le message doit inviter à chercher — pas
    // annoncer une absence qu'on n'a jamais vérifiée.
    expect(await screen.findByText(/pas encore cherché/i)).toBeInTheDocument();
  });
});
```

- [ ] **Step 2: Lancer les tests pour vérifier qu'ils échouent**

Run: `cd frontend && npx vitest run src/features/media/sources`
Expected: FAIL — `Failed to resolve import "../SourceBindingsSection"`

- [ ] **Step 3: Écrire le hook**

Créer `frontend/src/features/media/sources/useSourceBindings.ts` :

```typescript
import { useCallback, useEffect, useState } from 'react';
import { exploreService } from '../../explore/services/exploreService';
import { groupSourcesByExtension } from '../../../pages/explore/tachidesk/globalSearch/sourceGrouping';
import { sourceBindingsService, type SourceBinding } from './sourceBindingsService';
import type { Source } from '../../../pages/explore/tachidesk/types';

export interface SourceBindingsState {
  bindings: SourceBinding[];
  loading: boolean;
  discovering: boolean;
  searched: boolean;
  error: string | null;
}

/**
 * Les liaisons d'une fiche, et les deux gestes qui les changent.
 *
 * `list` est appelée au montage : elle ne touche pas Suwayomi, donc elle
 * n'éveille rien. `discover` ne part QUE sur un clic — c'est là que la VM se
 * réveille et que la recherche coûte.
 */
export function useSourceBindings(mediaId: string, appLang: string) {
  const [state, setState] = useState<SourceBindingsState>({
    bindings: [],
    loading: true,
    discovering: false,
    searched: false,
    error: null,
  });

  const reload = useCallback(async () => {
    try {
      const bindings = await sourceBindingsService.list(mediaId);
      setState((s) => ({ ...s, bindings, loading: false, error: null }));
    } catch {
      setState((s) => ({ ...s, loading: false, error: 'Liaisons illisibles' }));
    }
  }, [mediaId]);

  useEffect(() => {
    void reload();
  }, [reload]);

  const discover = useCallback(async () => {
    setState((s) => ({ ...s, discovering: true, error: null }));
    try {
      // Les représentants sont calculés ICI, avec la règle du dépôt, et envoyés
      // au serveur : la réimplémenter en Python créerait deux vérités pour une
      // règle qui dépend de la langue de l'utilisateur.
      const sources = (await exploreService.getSuwayomiSources()) as unknown as Source[];
      const representatives = groupSourcesByExtension(sources, appLang).slice(0, 40);
      await sourceBindingsService.discover(
        mediaId,
        representatives.map((s) => ({ id: s.id, name: s.name, lang: s.lang, pkg: s.pkg })),
      );
      await reload();
      setState((s) => ({ ...s, discovering: false, searched: true }));
    } catch {
      setState((s) => ({
        ...s,
        discovering: false,
        searched: true,
        error: 'La recherche de sources a échoué',
      }));
    }
  }, [mediaId, appLang, reload]);

  const activate = useCallback(
    async (bindingId: number) => {
      await sourceBindingsService.activate(bindingId);
      await reload();
    },
    [reload],
  );

  return { ...state, discover, activate };
}
```

- [ ] **Step 4: Écrire le composant**

Créer `frontend/src/features/media/sources/SourceBindingsSection.tsx` :

```tsx
import { useTranslation } from 'react-i18next';
import { useAuthStore } from '../../../store/authStore';
import { groupBindingsByExtension } from './groupBindings';
import { useSourceBindings } from './useSourceBindings';

interface Props {
  mediaId: string;
  mangaTitle?: string;
}

const SHELL = 'rounded-lg border border-surface-text/20 bg-surface-card px-4 py-3 text-sm';

/**
 * Où lire ce manga : les sources connues, rangées par extension puis par langue.
 *
 * Tout ce qui s'affiche vient de la base. La VM Suwayomi n'est réveillée que par
 * le bouton de découverte ou par la lecture — jamais par l'ouverture d'une fiche.
 */
export function SourceBindingsSection({ mediaId, mangaTitle }: Props) {
  const { t, i18n } = useTranslation();
  const isAuthenticated = useAuthStore((s) => s.isAuthenticated);
  const appLang = (i18n.language || 'fr').toLowerCase();
  const { bindings, loading, discovering, searched, error, discover, activate } =
    useSourceBindings(mediaId, appLang);

  if (loading) return null;

  const groups = groupBindingsByExtension(bindings);

  return (
    <section className="space-y-3">
      <h2 className="font-manga text-2xl font-black uppercase italic text-accent-ink">
        {t('manga.sources.title', 'Où lire')}
      </h2>

      {groups.length === 0 && (
        <div role="status" className={SHELL}>
          {searched
            ? t('manga.sources.none_found', 'Cherché sur les sources : aucune ne propose ce titre.')
            : t('manga.sources.never_searched', "Sources pas encore cherchées pour ce manga.")}
        </div>
      )}

      {groups.map((group) => (
        <div key={group.pkg} className={SHELL}>
          <div className="font-bold text-surface-text">{group.name}</div>
          <ul className="mt-2 space-y-1">
            {group.bindings.map((binding) => (
              <li key={binding.id} className="flex items-center gap-3">
                <span className="text-surface-muted">{binding.lang}</span>
                <span className="text-surface-text">
                  {binding.chapter_count ?? '—'} ch
                </span>
                {/* Un titre qui diffère de la fiche doit se voir AVANT le clic :
                    « One Piece Digital Colored Comics » n'est pas « One Piece ». */}
                {mangaTitle && binding.matched_title !== mangaTitle && (
                  <span className="text-warning-ink">{binding.matched_title}</span>
                )}
                {binding.is_active ? (
                  <span className="text-accent-ink">
                    {t('manga.sources.active', '● active')}
                  </span>
                ) : (
                  isAuthenticated && (
                    <button
                      type="button"
                      onClick={() => void activate(binding.id)}
                      className="underline"
                    >
                      {t('manga.sources.use', 'Utiliser')}
                    </button>
                  )
                )}
              </li>
            ))}
          </ul>
        </div>
      ))}

      {isAuthenticated && (
        <button
          type="button"
          onClick={() => void discover()}
          disabled={discovering}
          className="rounded-lg border border-surface-text/20 px-3 py-1.5 text-sm disabled:opacity-40"
        >
          {discovering
            ? t('manga.sources.searching', 'Recherche en cours…')
            : t('manga.sources.search', 'Chercher où lire ce manga')}
        </button>
      )}

      {error && (
        <div role="alert" className={SHELL}>
          {error}
        </div>
      )}
    </section>
  );
}
```

- [ ] **Step 5: Brancher dans la fiche**

Dans `frontend/src/pages/media/MediaDetailPage.tsx`, ajouter l'import à côté de
celui de `ChapterList` :

```tsx
import { SourceBindingsSection } from '../../features/media/sources/SourceBindingsSection';
```

Puis remplacer le bloc des lignes 281-286 :

```tsx
          {mediaType?.toLowerCase() === 'manga' && itemId && (
            <>
              {/* AVANT la liste de chapitres : c'est la source active qui
                  décide de ce que cette liste affiche. */}
              <SourceBindingsSection mediaId={itemId} mangaTitle={item.title} />
              <ChapterList mediaId={itemId} mediaTitle={item.title} />
              <TrackerLinkCard mediaId={itemId} />
            </>
          )}
```

- [ ] **Step 6: Lancer les tests pour vérifier qu'ils passent**

Run: `cd frontend && npx vitest run src/features/media/sources`
Expected: PASS (11 tests)

- [ ] **Step 7: Vérifier par mutation que le test du coût mesure vraiment**

Remplacer temporairement, dans `useSourceBindings.ts`, le corps de `useEffect`
par `void discover();` et relancer.
Expected: FAIL sur `n appelle JAMAIS la découverte au montage`.

**Rétablir `void reload();`** et relancer pour confirmer le retour au vert. Si le
test passe avec la découverte au montage, il ne mesure rien.

- [ ] **Step 8: Vérification complète**

```bash
cd frontend && npm run check-types && npx vitest run --project=unit && cd ..
.venv/Scripts/python -m pytest -q
```
Expected: PASS des deux côtés

- [ ] **Step 9: Commit**

```bash
git add frontend/src/
git -c core.autocrlf=false commit -m "feat(front): la fiche dit ou lire le manga, sans reveiller la machine pour l afficher"
```

---

---

### Task 10: Les autres langues d'une extension

Sans cette tâche, la découverte ne sonde qu'un **représentant par extension** et
ne rend donc qu'**une langue par extension** : le rangement par langue serait
vide de sens. C'est elle qui rend « par extension ET par langue » vrai.

**Files:**
- Modify: `backend/core/domain/services/source_discovery_service.py`
- Modify: `backend/api/animetix/api/core/manga/source_bindings.py`
- Modify: `frontend/src/features/media/sources/sourceBindingsService.ts`
- Modify: `frontend/src/features/media/sources/useSourceBindings.ts`
- Modify: `frontend/src/features/media/sources/SourceBindingsSection.tsx`
- Test: `tests/api/test_source_discovery_languages.py`
- Test: `frontend/src/features/media/sources/__tests__/SourceBindingsSection.test.tsx`

**Interfaces:**
- Consumes: `SourceDiscoveryService.discover` (Task 3), le composant (Task 9)
- Produces:
  - `discover(manga_id, sources, max_sources=40, extension_pkg=None)`
  - la vue lit `?extension=<pkg>`
  - `sourceBindingsService.discover(mediaId, sources, extensionPkg?)`
  - `useSourceBindings` expose `expand(pkg: string): Promise<void>`

- [ ] **Step 1: Écrire le test backend qui échoue**

Créer `tests/api/test_source_discovery_languages.py` :

```python
"""Deplier une extension ne sonde QUE ses declinaisons de langue.

C'est ce qui evite les 61 recherches MangaDex a la decouverte initiale : on ne
paie les langues que des extensions reellement ouvertes.
"""

from unittest.mock import MagicMock

import pytest
from animetix.models import MangaSourceBinding, MediaItem
from core.domain.services.source_discovery_service import SourceDiscoveryService

MANGADEX = "eu.kanade.tachiyomi.extension.all.mangadex"
LANGUES = [
    {"id": "md-en", "name": "MangaDex", "lang": "en", "pkg": MANGADEX},
    {"id": "md-fr", "name": "MangaDex", "lang": "fr", "pkg": MANGADEX},
    {"id": "sv-fr", "name": "Scan VF", "lang": "fr", "pkg": "pkg.scanvf"},
]


@pytest.fixture
def manga(db):
    return MediaItem.objects.create(
        external_id="one-piece", media_type="Manga", title="One Piece"
    )


def _service(manga):
    adapter = MagicMock()
    adapter.search_manga.side_effect = lambda source_id, **kw: {
        "mangas": [{"id": f"m-{source_id}", "title": "One Piece"}]
    }
    repository = MagicMock()
    repository.get_manga.return_value = manga
    service = SourceDiscoveryService(
        suwayomi_adapter=adapter, manga_repository=repository
    )
    return service, adapter


@pytest.mark.django_db
def test_deplier_ne_sonde_QUE_l_extension_demandee(manga):
    service, adapter = _service(manga)

    service.discover("one-piece", LANGUES, extension_pkg=MANGADEX)

    sondees = {c.kwargs["source_id"] for c in adapter.search_manga.call_args_list}
    assert sondees == {"md-en", "md-fr"}


@pytest.mark.django_db
def test_deplier_cree_une_liaison_PAR_LANGUE(manga):
    """Deux langues de MangaDex sont deux sources distinctes, avec des
    identifiants et des chapitres differents : il faut une liaison par langue."""
    service, _ = _service(manga)

    service.discover("one-piece", LANGUES, extension_pkg=MANGADEX)

    langues = set(
        MangaSourceBinding.objects.filter(
            manga=manga, extension_pkg=MANGADEX
        ).values_list("lang", flat=True)
    )
    assert langues == {"en", "fr"}


@pytest.mark.django_db
def test_sans_extension_le_comportement_est_inchange(manga):
    service, adapter = _service(manga)

    service.discover("one-piece", LANGUES)

    sondees = {c.kwargs["source_id"] for c in adapter.search_manga.call_args_list}
    assert sondees == {"md-en", "md-fr", "sv-fr"}
```

- [ ] **Step 2: Lancer le test pour vérifier qu'il échoue**

Run: `.venv/Scripts/python -m pytest tests/api/test_source_discovery_languages.py -q`
Expected: FAIL — `TypeError: discover() got an unexpected keyword argument 'extension_pkg'`

- [ ] **Step 3: Filtrer par extension dans le service**

Dans `backend/core/domain/services/source_discovery_service.py`, changer la
signature de `discover` et ajouter le filtre en tête du corps :

```python
    def discover(
        self,
        manga_id: str,
        sources: List[Dict[str, Any]],
        max_sources: int = 40,
        extension_pkg: Optional[str] = None,
    ) -> Dict[str, List[Dict[str, Any]]]:
        # Déplier une extension ne sonde QUE ses déclinaisons de langue. C'est
        # ce qui évite les 61 recherches MangaDex à la découverte initiale : on
        # ne paie les langues que des extensions réellement ouvertes.
        if extension_pkg:
            sources = [s for s in sources if s.get("pkg") == extension_pkg]

        if len(sources) > max_sources:
            raise TooManySourcesError(
                f"{len(sources)} sources demandées, plafond {max_sources}"
            )
```

Le reste du corps est inchangé.

- [ ] **Step 4: Accepter le paramètre dans la vue**

Dans `backend/api/animetix/api/core/manga/source_bindings.py`, méthode
`MangaSourceBindingDiscoverView.post`, remplacer l'appel au service :

```python
        try:
            result = self.discovery.discover(
                media_id,
                sources,
                extension_pkg=request.query_params.get("extension"),
            )
```

- [ ] **Step 5: Lancer les tests backend**

Run: `.venv/Scripts/python -m pytest tests/api/test_source_discovery_languages.py tests/api/test_source_discovery.py -q`
Expected: PASS (10 tests)

- [ ] **Step 6: Écrire le test front qui échoue**

Ajouter dans `frontend/src/features/media/sources/__tests__/SourceBindingsSection.test.tsx`,
à l'intérieur du `describe` existant :

```tsx
  it('déplie une extension et ne sonde que ses langues', async () => {
    useAuthStore.setState({ isAuthenticated: true, user: { is_staff: false } as never });
    vi.mocked(sourceBindingsService.list).mockResolvedValue([
      binding({ id: 1, source_name: 'MangaDex', extension_pkg: 'pkg.md', lang: 'en' }),
    ] as never);
    vi.mocked(sourceBindingsService.discover).mockResolvedValue({
      bindings: [],
      suggestions: [],
      unreachable: [],
    } as never);

    render(<SourceBindingsSection mediaId="one-piece" />);
    const bouton = await screen.findByRole('button', { name: /autres langues/i });
    bouton.click();

    await waitFor(() =>
      expect(sourceBindingsService.discover).toHaveBeenCalledWith(
        'one-piece',
        expect.anything(),
        'pkg.md',
      ),
    );
  });
```

- [ ] **Step 7: Ajouter le troisième paramètre au service front**

Dans `frontend/src/features/media/sources/sourceBindingsService.ts`, remplacer
`discover` :

```typescript
  discover: async (
    mediaId: string,
    sources: ProbeSource[],
    extensionPkg?: string,
  ): Promise<DiscoverResult> =>
    apiClient(
      `/api/v1/media/Manga/${encodeURIComponent(mediaId)}/source-bindings/discover/` +
        (extensionPkg ? `?extension=${encodeURIComponent(extensionPkg)}` : ''),
      { method: 'POST', body: JSON.stringify({ sources }), skipToast: true },
    ),
```

- [ ] **Step 8: Ajouter `expand` au hook**

Dans `frontend/src/features/media/sources/useSourceBindings.ts`, après
`discover` :

```typescript
  /** Ne sonde que les déclinaisons de langue d'UNE extension.
   *
   *  La découverte initiale n'en rend qu'une par extension, faute de quoi elle
   *  coûterait 106 recherches dont 61 pour MangaDex seul. C'est donc ce geste
   *  qui rend le rangement par langue non vide. */
  const expand = useCallback(
    async (pkg: string) => {
      setState((s) => ({ ...s, discovering: true }));
      try {
        const sources = (await exploreService.getSuwayomiSources()) as unknown as Source[];
        const ofExtension = sources
          .filter((s) => s.pkg === pkg)
          .slice(0, 40)
          .map((s) => ({ id: s.id, name: s.name, lang: s.lang, pkg: s.pkg }));
        await sourceBindingsService.discover(mediaId, ofExtension, pkg);
        await reload();
      } finally {
        setState((s) => ({ ...s, discovering: false }));
      }
    },
    [mediaId, reload],
  );
```

et l'ajouter à l'objet retourné : `return { ...state, discover, expand, activate };`

- [ ] **Step 9: Ajouter le bouton de dépliage**

Dans `frontend/src/features/media/sources/SourceBindingsSection.tsx`, récupérer
`expand` du hook, puis remplacer la ligne du nom de groupe :

```tsx
          <div className="flex items-center justify-between">
            <span className="font-bold text-surface-text">{group.name}</span>
            {isAuthenticated && (
              <button
                type="button"
                onClick={() => void expand(group.pkg)}
                disabled={discovering}
                className="text-xs underline disabled:opacity-40"
              >
                {t('manga.sources.expand', 'Autres langues')}
              </button>
            )}
          </div>
```

- [ ] **Step 10: Lancer les tests front**

Run: `cd frontend && npm run check-types && npx vitest run src/features/media/sources`
Expected: PASS (12 tests)

- [ ] **Step 11: Vérification complète et commit**

```bash
.venv/Scripts/python scripts/sync_api.py
.venv/Scripts/python -m pytest -q
cd frontend && npx vitest run --project=unit && cd ..
.venv-tools/Scripts/black backend/core/ backend/api/animetix/ tests/api/
git add backend/ frontend/ tests/ schema.yaml frontend/src/types/api.d.ts
git -c core.autocrlf=false commit -m "feat(manga): deplier une extension sonde ses langues, sans payer les 61 de MangaDex"
```

## Couverture de la spec

| Section de la spec | Tâche |
| --- | --- |
| §4 modèle de liaison, dénormalisation, contraintes | Task 1 |
| §5 correspondance de titres | Task 2 |
| §5 éventail, plafond, pannes partielles, suggestions | Task 3 |
| §6.1 `upsert_chapter` | Task 4 |
| §6bis résolution de source, repli, pas de rétro-remplissage | Task 5 |
| §6.2 `is_available` | Tasks 1 et 6 |
| §6.3 progression et pages | Task 6 |
| §7 affichage, `GET` public sans appel Suwayomi | Tasks 7 et 9 |
| §7 bouton réservé aux comptes connectés | Task 9 |
| §8 erreurs (plafond, jamais cherché vs rien trouvé) | Tasks 7 et 9 |
| §10 tests, régénération de `schema.yaml` | toutes ; Task 7 step 7 |

| §5 second temps : les langues d'une extension | Task 10 |

**La tâche 10 n'est pas optionnelle.** Sans elle, la découverte ne rend qu'une
langue par extension et le rangement « par langue » serait vide de sens —
c'est-à-dire la moitié de la demande.
