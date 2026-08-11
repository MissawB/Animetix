# Vault Obsidian — plan d'implémentation

> **Pour les agents :** SOUS-SKILL REQUISE — utiliser `superpowers:subagent-driven-development`
> (recommandé) ou `superpowers:executing-plans` pour exécuter ce plan tâche par tâche. Les étapes
> utilisent des cases à cocher (`- [ ]`).

**Spec :** [2026-08-11-obsidian-knowledge-vault-design.md](../specs/2026-08-11-obsidian-knowledge-vault-design.md)

**Goal :** rendre la connaissance du projet navigable dans Obsidian — une carte du code générée,
17 notes de domaine et 5 parcours narratifs, reliés aux 109 specs existantes et gardés honnêtes par
un vérificateur de liens automatisé.

**Architecture :** le dépôt lui-même est le vault (`.obsidian/` à la racine). Trois couches :
`vault/carte/` est réécrit par un script Python qui lit l'AST du backend, les imports du frontend et
le câblage `dependency_injector` ; `vault/domaines/` et `vault/parcours/` sont écrits à la main ;
`vault/ops/` est gitignoré. Un test pytest échoue si un lien du vault ne résout pas.

**Tech Stack :** Python 3.12 (stdlib seule : `ast`, `pathlib`, `re`, `argparse`, `dataclasses`),
pytest, Obsidian (aucun plugin requis).

## Global Constraints

- **Aucune dépendance nouvelle.** Le générateur n'utilise que la bibliothèque standard.
- **Aucune modification du code applicatif.** Le vault s'ajoute ; `backend/`, `frontend/`, `docs/`,
  `README.md` et `TODO.md` ne sont pas touchés. Seule exception autorisée : `.gitignore`.
- **Prose en français, termes techniques en anglais** — noms de modules, services, variables
  d'environnement et classes restent intacts.
- **Écriture de fichiers** : toujours `encoding="utf-8"` et `newline="\n"` explicites.
- **Sortie générée déterministe** : tri stable partout, aucune date ni chemin absolu dans le corps
  des fichiers générés. Deux exécutions successives doivent produire des octets identiques.
- **Tests** : `.venv/Scripts/python.exe -m pytest` depuis la racine du dépôt.
- **Format/lint** : `.venv-tools/Scripts/black.exe` et `.venv-tools/Scripts/ruff.exe` — jamais
  depuis `.venv`, qui épingle un `pathspec` incompatible.
- **Commits** : `git -c core.autocrlf=false commit` (le hook `lint-staged` boucle sinon sur les
  fins de ligne).
- **Ne jamais lire ni écrire un fichier non-ASCII via `Get-Content -Raw` en PowerShell** — utiliser
  les outils d'édition, sous peine de mojibake.
- **`vault/ops/` n'est jamais ajouté à git.** Le dépôt `MissawB/Animetix` est public.
- Les modules sous `scripts/vault/` s'importent en paquet (`python -m scripts.vault.generate_map`),
  jamais par chemin direct — les imports relatifs casseraient.

---

## Structure des fichiers

| Fichier | Responsabilité |
|---|---|
| `scripts/vault/model.py` | Les dataclasses partagées. Aucune logique. |
| `scripts/vault/render.py` | `PackageInfo`/`WiringReport` → Markdown. Point unique de tri. |
| `scripts/vault/scan_backend.py` | AST de `backend/**/*.py` → paquets et arêtes d'import. |
| `scripts/vault/scan_frontend.py` | Imports relatifs de `frontend/src` → paquets et arêtes. |
| `scripts/vault/scan_wiring.py` | Providers DI déclarés et sites d'injection `Provide[...]`. |
| `scripts/vault/generate_map.py` | CLI : assemble, réécrit `vault/carte/`. |
| `scripts/vault/check_links.py` | Vérifie que tout lien du vault résout. |
| `tests/scripts/test_vault_*.py` | Un fichier de test par module ci-dessus. |
| `.obsidian/app.json` | Exclusions d'indexation, format des liens. |
| `vault/00-commence-ici.md` | Porte d'entrée unique. |
| `vault/domaines/*.md` | 17 notes de référence + `_modele.md`. |
| `vault/parcours/*.md` | 5 notes narratives. |
| `vault/carte/*.md` | Généré. Jetable. |

---

### Task 1 : Modèle et rendu Markdown

**Files:**
- Create: `scripts/vault/model.py`
- Create: `scripts/vault/render.py`
- Test: `tests/scripts/test_vault_render.py`

**Interfaces:**
- Consumes: rien.
- Produces : `FileEntry(path: str, loc: int)` ; `PackageInfo(key: str, kind: str,
  files: list[FileEntry], imports_out: set[str], imports_in: set[str])` ;
  `Provider(chemin: str, nature: str, cible: str)` ; `Consumer(fichier: str, provider: str)` ;
  `WiringReport(providers: list[Provider], consumers: list[Consumer])` ;
  `slug(key: str) -> str` ; `render_package(pkg: PackageInfo) -> str` ;
  `render_wiring(rapport: WiringReport) -> str` ;
  `render_index(paquets: list[PackageInfo]) -> str` ; `BANNIERE: str`.

- [ ] **Step 1 : Écrire le test qui échoue**

Créer `tests/scripts/test_vault_render.py` :

```python
from scripts.vault.model import Consumer, FileEntry, PackageInfo, Provider, WiringReport
from scripts.vault.render import BANNIERE, render_index, render_package, render_wiring, slug


def _paquet():
    return PackageInfo(
        key="backend/adapters/inference",
        kind="backend",
        files=[
            FileEntry(path="backend/adapters/inference/z.py", loc=10),
            FileEntry(path="backend/adapters/inference/a.py", loc=5),
        ],
        imports_out={"backend/core/ports", "backend/core/domain"},
        imports_in={"backend/api/animetix"},
    )


def test_slug_remplace_les_separateurs():
    assert slug("backend/adapters/inference") == "backend-adapters-inference"


def test_la_banniere_ouvre_chaque_note_generee():
    assert render_package(_paquet()).startswith(BANNIERE)


def test_les_fichiers_sont_tries_par_chemin():
    rendu = render_package(_paquet())
    assert rendu.index("a.py") < rendu.index("z.py")


def test_les_dependances_sont_triees_et_en_wikiliens():
    rendu = render_package(_paquet())
    assert "[[backend-core-domain]]" in rendu
    assert rendu.index("backend-core-domain") < rendu.index("backend-core-ports")


def test_une_section_vide_dit_rien():
    vide = PackageInfo(key="backend/core/utils", kind="backend")
    assert "- (rien)" in render_package(vide)


def test_le_total_de_lignes_est_affiche():
    assert "15 lignes" in render_package(_paquet())


def test_le_rendu_est_stable():
    assert render_package(_paquet()) == render_package(_paquet())


def test_le_cablage_liste_providers_et_consommateurs():
    rapport = WiringReport(
        providers=[Provider(chemin="core.game_service", nature="Singleton", cible="GameService")],
        consumers=[Consumer(fichier="backend/api/animetix/api/explore.py", provider="core.feed_composer")],
    )
    rendu = render_wiring(rapport)
    assert "core.game_service" in rendu
    assert "GameService" in rendu
    assert "core.feed_composer" in rendu
    assert rendu.startswith(BANNIERE)


def test_l_index_liste_les_paquets_tries_par_couche():
    rendu = render_index([
        PackageInfo(key="frontend/src/features/manga-reader", kind="frontend"),
        PackageInfo(key="backend/core/domain", kind="backend"),
    ])
    assert rendu.index("backend-core-domain") < rendu.index("frontend-src-features-manga-reader")
```

- [ ] **Step 2 : Lancer le test pour vérifier qu'il échoue**

Run : `.venv/Scripts/python.exe -m pytest tests/scripts/test_vault_render.py -v`
Expected : FAIL avec `ModuleNotFoundError: No module named 'scripts.vault'`

- [ ] **Step 3 : Écrire `scripts/vault/model.py`**

```python
"""Structures partagees par les scanners et le rendu de la carte du vault."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class FileEntry:
    """Un fichier source, chemin relatif a la racine du depot, en slashs avant."""

    path: str
    loc: int


@dataclass
class PackageInfo:
    """Un repertoire de code, unite de la carte generee."""

    key: str
    kind: str
    files: list[FileEntry] = field(default_factory=list)
    imports_out: set[str] = field(default_factory=set)
    imports_in: set[str] = field(default_factory=set)


@dataclass(frozen=True)
class Provider:
    """Un service declare dans le container dependency_injector.

    `nature` porte le type de provider (Singleton, Factory...). Le champ ne
    s'appelle pas `type` pour ne pas masquer le builtin.
    """

    chemin: str
    nature: str
    cible: str


@dataclass(frozen=True)
class Consumer:
    """Un site d'injection Provide[Container.<sous-container>.<service>]."""

    fichier: str
    provider: str


@dataclass
class WiringReport:
    providers: list[Provider] = field(default_factory=list)
    consumers: list[Consumer] = field(default_factory=list)
```

- [ ] **Step 4 : Écrire `scripts/vault/render.py`**

```python
"""Rendu Markdown des notes generees. Seul endroit ou l'ordre est fixe."""

from __future__ import annotations

from .model import PackageInfo, WiringReport

BANNIERE = (
    "<!-- GENERE par scripts/vault/generate_map.py - ne pas editer a la main. "
    "Toute modification sera ecrasee a la prochaine generation. -->"
)


def slug(key: str) -> str:
    """Transforme une cle de paquet en nom de note Obsidian."""
    return key.replace("/", "-")


def _section(titre: str, elements: list[str]) -> list[str]:
    return ["", f"## {titre}", "", *(elements or ["- (rien)"])]


def render_package(pkg: PackageInfo) -> str:
    total = sum(fichier.loc for fichier in pkg.files)
    lignes = [
        BANNIERE,
        "",
        f"# {pkg.key}",
        "",
        f"Couche **{pkg.kind}** - {len(pkg.files)} fichiers, {total} lignes.",
    ]
    lignes += _section(
        "Fichiers",
        [f"- `{f.path}` ({f.loc} l.)" for f in sorted(pkg.files, key=lambda f: f.path)],
    )
    lignes += _section("Depend de", [f"- [[{slug(k)}]]" for k in sorted(pkg.imports_out)])
    lignes += _section("Utilise par", [f"- [[{slug(k)}]]" for k in sorted(pkg.imports_in)])
    return "\n".join(lignes) + "\n"


def render_wiring(rapport: WiringReport) -> str:
    lignes = [
        BANNIERE,
        "",
        "# Cablage dependency_injector",
        "",
        "## Services declares",
        "",
        "| Chemin | Type | Cible |",
        "| --- | --- | --- |",
    ]
    for fournisseur in sorted(rapport.providers, key=lambda p: p.chemin):
        lignes.append(f"| `{fournisseur.chemin}` | {fournisseur.nature} | `{fournisseur.cible}` |")
    lignes += [
        "",
        "## Sites d'injection",
        "",
        "| Fichier | Service injecte |",
        "| --- | --- |",
    ]
    for consommateur in sorted(rapport.consumers, key=lambda c: (c.fichier, c.provider)):
        lignes.append(f"| `{consommateur.fichier}` | `{consommateur.provider}` |")
    return "\n".join(lignes) + "\n"


def render_index(paquets: list[PackageInfo]) -> str:
    lignes = [BANNIERE, "", "# Carte du code", "", "Notes generees, une par repertoire.", ""]
    for couche in ("backend", "frontend"):
        lignes += [f"## {couche}", ""]
        # PackageInfo n'est pas ordonnable : le tri passe forcement par une cle.
        concernes = sorted((p for p in paquets if p.kind == couche), key=lambda p: p.key)
        for pkg in concernes:
            lignes.append(f"- [[{slug(pkg.key)}]]")
        lignes.append("")
    lignes.append("Voir aussi [[cablage-di]].")
    return "\n".join(lignes) + "\n"
```

- [ ] **Step 5 : Lancer les tests**

Run : `.venv/Scripts/python.exe -m pytest tests/scripts/test_vault_render.py -v`
Expected : 8 PASS

- [ ] **Step 6 : Formater et committer**

```bash
.venv-tools/Scripts/black.exe scripts/vault tests/scripts/test_vault_render.py
.venv-tools/Scripts/ruff.exe check scripts/vault tests/scripts/test_vault_render.py
git add scripts/vault/model.py scripts/vault/render.py tests/scripts/test_vault_render.py
git -c core.autocrlf=false commit -m "feat(vault): modele et rendu Markdown de la carte generee"
```

---

### Task 2 : Scanner backend (AST)

**Files:**
- Create: `scripts/vault/scan_backend.py`
- Test: `tests/scripts/test_vault_scan_backend.py`

**Interfaces:**
- Consumes: `FileEntry`, `PackageInfo` de `scripts.vault.model`.
- Produces : `scanner_backend(racine: Path) -> dict[str, PackageInfo]` — clés = chemins de
  répertoire relatifs à la racine, en slashs avant (`"backend/adapters/inference"`).

**Contexte indispensable.** Le backend ne s'importe **pas** par `backend.xxx`. `pytest.ini` place
`.`, `backend` et `backend/api` sur le `pythonpath`, donc les imports réels ressemblent à
`from core.utils.gemini_models import GEMINI_FLASH`, `from adapters.inference import ...`,
`from animetix.models import MediaItem`. Un fichier sous `backend/api/` est donc importable sous
**deux** noms (`animetix.models` et `api.animetix.models`) : les deux doivent être indexés.
`backend/api` doit être essayé **avant** `backend` lors de la résolution du paquet courant, sinon
les imports relatifs profonds (`from ..containers import Container`) se résolvent de travers.

- [ ] **Step 1 : Écrire le test qui échoue**

Créer `tests/scripts/test_vault_scan_backend.py` :

```python
from pathlib import Path

from scripts.vault.scan_backend import scanner_backend


def _depot(tmp_path: Path) -> Path:
    fichiers = {
        "backend/core/domain/game.py": "from adapters.inference import moteur\n",
        "backend/core/ports/__init__.py": "",
        "backend/adapters/inference/moteur.py": "import os\nfrom core.ports import Port\n",
        "backend/adapters/inference/__pycache__/moteur.cpython-312.pyc": "binaire",
        "backend/api/animetix/api/explore.py": "from ..containers import Container\n",
        "backend/api/animetix/containers/__init__.py": "",
        "backend/api/animetix/migrations/0001_initial.py": "import django\n",
        "backend/core/casse.py": "def (\n",
        # core/domain/jeux ne contient aucun .py directement : "core.domain.jeux"
        # est un prefixe de paquet indexable mais sans note associee.
        "backend/core/domain/jeux/classique.py": "from core.domain import regles\n",
    }
    for chemin, contenu in fichiers.items():
        cible = tmp_path / chemin
        cible.parent.mkdir(parents=True, exist_ok=True)
        cible.write_text(contenu, encoding="utf-8", newline="\n")
    return tmp_path


def test_un_paquet_par_repertoire(tmp_path):
    paquets = scanner_backend(_depot(tmp_path))
    assert "backend/core/domain" in paquets
    assert "backend/adapters/inference" in paquets


def test_pycache_et_migrations_sont_ignores(tmp_path):
    paquets = scanner_backend(_depot(tmp_path))
    assert "backend/adapters/inference/__pycache__" not in paquets
    assert "backend/api/animetix/migrations" not in paquets


def test_import_absolu_sans_prefixe_backend(tmp_path):
    paquets = scanner_backend(_depot(tmp_path))
    assert "backend/adapters/inference" in paquets["backend/core/domain"].imports_out


def test_les_aretes_inverses_sont_calculees(tmp_path):
    paquets = scanner_backend(_depot(tmp_path))
    assert "backend/core/domain" in paquets["backend/adapters/inference"].imports_in


def test_import_relatif_remontant(tmp_path):
    paquets = scanner_backend(_depot(tmp_path))
    assert "backend/api/animetix/containers" in paquets["backend/api/animetix/api"].imports_out


def test_import_externe_ignore(tmp_path):
    paquets = scanner_backend(_depot(tmp_path))
    assert not any(a.startswith("os") for a in paquets["backend/adapters/inference"].imports_out)


def test_un_fichier_illisible_ne_fait_pas_planter(tmp_path):
    paquets = scanner_backend(_depot(tmp_path))
    assert "backend/core" in paquets


def test_les_lignes_sont_comptees(tmp_path):
    paquets = scanner_backend(_depot(tmp_path))
    fichier = paquets["backend/core/domain"].files[0]
    assert fichier.path == "backend/core/domain/game.py"
    assert fichier.loc == 1


def test_pas_d_arete_vers_soi_meme(tmp_path):
    paquets = scanner_backend(_depot(tmp_path))
    for cle, paquet in paquets.items():
        assert cle not in paquet.imports_out


def test_aucune_arete_ne_pointe_vers_un_paquet_sans_note(tmp_path):
    """Garde-fou : chaque cle sortante doit avoir sa propre note generee."""
    paquets = scanner_backend(_depot(tmp_path))
    for paquet in paquets.values():
        assert paquet.imports_out <= paquets.keys()
```

- [ ] **Step 2 : Lancer le test pour vérifier qu'il échoue**

Run : `.venv/Scripts/python.exe -m pytest tests/scripts/test_vault_scan_backend.py -v`
Expected : FAIL avec `ModuleNotFoundError: No module named 'scripts.vault.scan_backend'`

- [ ] **Step 3 : Écrire `scripts/vault/scan_backend.py`**

```python
"""Scan AST du backend : un PackageInfo par repertoire Python."""

from __future__ import annotations

import ast
from pathlib import Path

from .model import FileEntry, PackageInfo

# Ordre significatif : backend/api doit gagner pour les fichiers qui en dependent,
# sinon les imports relatifs remontants se resolvent sur le mauvais paquet.
RACINES_PYTHONPATH = ("backend/api", "backend")
REPERTOIRES_EXCLUS = {"__pycache__", "migrations", "node_modules", ".venv"}


def _fichiers_python(racine: Path) -> list[Path]:
    dossier = racine / "backend"
    if not dossier.is_dir():
        return []
    return sorted(
        chemin
        for chemin in dossier.rglob("*.py")
        if not REPERTOIRES_EXCLUS.intersection(chemin.parts)
    )


def _cle(racine: Path, fichier: Path) -> str:
    return fichier.parent.relative_to(racine).as_posix()


def _index_modules(racine: Path, fichiers: list[Path]) -> dict[str, str]:
    """Nom de module pointe -> cle du paquet qui le contient."""
    index: dict[str, str] = {}
    for fichier in fichiers:
        relatif = fichier.relative_to(racine).as_posix()
        for prefixe in RACINES_PYTHONPATH:
            if not relatif.startswith(prefixe + "/"):
                continue
            interne = relatif[len(prefixe) + 1 : -len(".py")]
            segments = interne.split("/")
            index[".".join(segments)] = _cle(racine, fichier)
            for taille in range(1, len(segments)):
                dossier = racine.joinpath(prefixe, *segments[:taille])
                index.setdefault(
                    ".".join(segments[:taille]), dossier.relative_to(racine).as_posix()
                )
    return index


def _paquet_dotte(racine: Path, fichier: Path) -> str:
    relatif = fichier.relative_to(racine).as_posix()
    for prefixe in RACINES_PYTHONPATH:
        if relatif.startswith(prefixe + "/"):
            interne = relatif[len(prefixe) + 1 : -len(".py")]
            return ".".join(interne.split("/")[:-1])
    return ""


def _cibles(arbre: ast.AST, paquet_courant: str) -> set[str]:
    cibles: set[str] = set()
    for noeud in ast.walk(arbre):
        if isinstance(noeud, ast.Import):
            for alias in noeud.names:
                cibles.add(alias.name)
        elif isinstance(noeud, ast.ImportFrom):
            if not noeud.level:
                if noeud.module:
                    cibles.add(noeud.module)
                continue
            base = paquet_courant.split(".") if paquet_courant else []
            garde = len(base) - (noeud.level - 1)
            if garde < 0:
                continue
            morceaux = base[:garde] + ([noeud.module] if noeud.module else [])
            if morceaux:
                cibles.add(".".join(morceaux))
    return cibles


def _resoudre(cible: str, index: dict[str, str]) -> str | None:
    segments = cible.split(".")
    for taille in range(len(segments), 0, -1):
        candidat = ".".join(segments[:taille])
        if candidat in index:
            return index[candidat]
    return None


def scanner_backend(racine: Path) -> dict[str, PackageInfo]:
    racine = racine.resolve()
    fichiers = _fichiers_python(racine)
    index = _index_modules(racine, fichiers)
    paquets: dict[str, PackageInfo] = {}

    for fichier in fichiers:
        cle = _cle(racine, fichier)
        paquet = paquets.setdefault(cle, PackageInfo(key=cle, kind="backend"))
        texte = fichier.read_text(encoding="utf-8", errors="replace")
        paquet.files.append(
            FileEntry(path=fichier.relative_to(racine).as_posix(), loc=texte.count("\n") or 1)
        )
        try:
            arbre = ast.parse(texte)
        except SyntaxError:
            continue
        for cible in _cibles(arbre, _paquet_dotte(racine, fichier)):
            destination = _resoudre(cible, index)
            if destination and destination != cle:
                paquet.imports_out.add(destination)

    # L'index enregistre aussi les prefixes de paquet, y compris des repertoires
    # qui ne contiennent aucun .py directement (uniquement des sous-paquets).
    # Ces cles n'ont pas de note : sans cet elagage, la carte generee contient
    # des wikiliens morts et le verificateur de liens echoue.
    for paquet in paquets.values():
        paquet.imports_out &= paquets.keys()

    for paquet in paquets.values():
        for destination in paquet.imports_out:
            paquets[destination].imports_in.add(paquet.key)
    return paquets
```

- [ ] **Step 4 : Lancer les tests**

Run : `.venv/Scripts/python.exe -m pytest tests/scripts/test_vault_scan_backend.py -v`
Expected : 10 PASS

- [ ] **Step 5 : Vérifier sur le dépôt réel**

Run :
```bash
.venv/Scripts/python.exe -c "from pathlib import Path; from scripts.vault.scan_backend import scanner_backend; p = scanner_backend(Path('.')); print(len(p), 'paquets'); print(sorted(p['backend/adapters/inference'].imports_out)[:5])"
```
Expected : un nombre de paquets supérieur à 50, et des dépendances plausibles de
`backend/adapters/inference` (au moins un `backend/core/...`). Si `imports_out` est vide, la
résolution est cassée — ne pas continuer.

- [ ] **Step 6 : Formater et committer**

```bash
.venv-tools/Scripts/black.exe scripts/vault tests/scripts/test_vault_scan_backend.py
.venv-tools/Scripts/ruff.exe check scripts/vault tests/scripts/test_vault_scan_backend.py
git add scripts/vault/scan_backend.py tests/scripts/test_vault_scan_backend.py
git -c core.autocrlf=false commit -m "feat(vault): scanner AST du backend pour la carte generee"
```

---

### Task 3 : Scanner frontend

**Files:**
- Create: `scripts/vault/scan_frontend.py`
- Test: `tests/scripts/test_vault_scan_frontend.py`

**Interfaces:**
- Consumes: `FileEntry`, `PackageInfo` de `scripts.vault.model`.
- Produces : `scanner_frontend(racine: Path) -> dict[str, PackageInfo]`, `kind="frontend"`.

**Contexte indispensable.** Le frontend n'a **aucun alias de chemin** : ni `paths` dans
`frontend/tsconfig.json`, ni `resolve.alias` dans `frontend/vite.config.ts`. Tous les imports
internes sont relatifs (`./components/MangaReader`, `../../hooks/useX`). Il suffit donc de
résoudre les chaînes commençant par `.`.

- [ ] **Step 1 : Écrire le test qui échoue**

Créer `tests/scripts/test_vault_scan_frontend.py` :

```python
from pathlib import Path

from scripts.vault.scan_frontend import scanner_frontend


def _depot(tmp_path: Path) -> Path:
    fichiers = {
        "frontend/src/features/manga-reader/index.ts": (
            "export { MangaReader } from './components/MangaReader';\n"
            "import { useBx } from '../../hooks/useBx';\n"
            "import axios from 'axios';\n"
            "import './styles/lecteur.css';\n"
        ),
        "frontend/src/features/manga-reader/components/MangaReader.tsx": "export const MangaReader = () => null;\n",
        "frontend/src/hooks/useBx.ts": "export const useBx = () => 0;\n",
        "frontend/src/features/manga-reader/index.test.ts": "import './index';\n",
        "frontend/src/features/manga-reader/__tests__/a.tsx": "import '../index';\n",
        "frontend/node_modules/paquet/index.ts": "export {};\n",
        # Un asset relatif reel : ne doit creer ni paquet ni arete.
        "frontend/src/features/manga-reader/styles/lecteur.css": ".a{}\n",
    }
    for chemin, contenu in fichiers.items():
        cible = tmp_path / chemin
        cible.parent.mkdir(parents=True, exist_ok=True)
        cible.write_text(contenu, encoding="utf-8", newline="\n")
    return tmp_path


def test_un_paquet_par_repertoire(tmp_path):
    paquets = scanner_frontend(_depot(tmp_path))
    assert "frontend/src/features/manga-reader" in paquets
    assert "frontend/src/hooks" in paquets


def test_import_relatif_vers_un_sous_dossier(tmp_path):
    paquets = scanner_frontend(_depot(tmp_path))
    sortantes = paquets["frontend/src/features/manga-reader"].imports_out
    assert "frontend/src/features/manga-reader/components" in sortantes


def test_import_relatif_remontant(tmp_path):
    paquets = scanner_frontend(_depot(tmp_path))
    assert "frontend/src/hooks" in paquets["frontend/src/features/manga-reader"].imports_out


def test_dependance_npm_ignoree(tmp_path):
    paquets = scanner_frontend(_depot(tmp_path))
    assert not any("axios" in a for a in paquets["frontend/src/features/manga-reader"].imports_out)


def test_node_modules_et_tests_exclus(tmp_path):
    paquets = scanner_frontend(_depot(tmp_path))
    assert "frontend/node_modules/paquet" not in paquets
    assert "frontend/src/features/manga-reader/__tests__" not in paquets
    chemins = [f.path for f in paquets["frontend/src/features/manga-reader"].files]
    assert "frontend/src/features/manga-reader/index.test.ts" not in chemins


def test_les_aretes_inverses_sont_calculees(tmp_path):
    paquets = scanner_frontend(_depot(tmp_path))
    assert "frontend/src/features/manga-reader" in paquets["frontend/src/hooks"].imports_in


def test_la_couche_est_frontend(tmp_path):
    paquets = scanner_frontend(_depot(tmp_path))
    assert paquets["frontend/src/hooks"].kind == "frontend"


def test_un_asset_non_typescript_ne_cree_pas_de_paquet(tmp_path):
    paquets = scanner_frontend(_depot(tmp_path))
    assert "frontend/src/features/manga-reader/styles" not in paquets


def test_aucune_arete_ne_pointe_vers_un_paquet_sans_note(tmp_path):
    """Garde-fou : chaque cle sortante doit avoir sa propre note generee."""
    paquets = scanner_frontend(_depot(tmp_path))
    for paquet in paquets.values():
        assert paquet.imports_out <= paquets.keys()
```

- [ ] **Step 2 : Lancer le test pour vérifier qu'il échoue**

Run : `.venv/Scripts/python.exe -m pytest tests/scripts/test_vault_scan_frontend.py -v`
Expected : FAIL avec `ModuleNotFoundError: No module named 'scripts.vault.scan_frontend'`

- [ ] **Step 3 : Écrire `scripts/vault/scan_frontend.py`**

```python
"""Scan des imports relatifs du frontend : un PackageInfo par repertoire."""

from __future__ import annotations

import re
from pathlib import Path

from .model import FileEntry, PackageInfo

EXTENSIONS = (".ts", ".tsx")
REPERTOIRES_EXCLUS = {"node_modules", "__tests__", "dist", "coverage"}
SUFFIXES_EXCLUS = (".test.ts", ".test.tsx", ".stories.ts", ".stories.tsx", ".d.ts")
IMPORT_RELATIF = re.compile(r"""["'](\.\.?/[^"']+)["']""")


def _fichiers(racine: Path) -> list[Path]:
    base = racine / "frontend" / "src"
    if not base.is_dir():
        return []
    return sorted(
        chemin
        for chemin in base.rglob("*")
        if chemin.suffix in EXTENSIONS
        and chemin.is_file()
        and not REPERTOIRES_EXCLUS.intersection(chemin.parts)
        and not chemin.name.endswith(SUFFIXES_EXCLUS)
    )


def _resoudre(source: Path, cible: str) -> Path | None:
    brut = (source.parent / cible).resolve()
    # Le motif attrape toute chaine relative entre quotes, y compris './x.css'
    # ou './data.json'. N'accepter le chemin brut que s'il porte une extension
    # que l'on cartographie, sinon on cree des paquets sans note.
    candidats = [brut] if brut.suffix in EXTENSIONS and brut.is_file() else []
    candidats += [Path(str(brut) + extension) for extension in EXTENSIONS]
    candidats += [brut / f"index{extension}" for extension in EXTENSIONS]
    for candidat in candidats:
        if candidat.is_file():
            return candidat
    return None


def scanner_frontend(racine: Path) -> dict[str, PackageInfo]:
    racine = racine.resolve()
    paquets: dict[str, PackageInfo] = {}

    for fichier in _fichiers(racine):
        cle = fichier.parent.relative_to(racine).as_posix()
        paquet = paquets.setdefault(cle, PackageInfo(key=cle, kind="frontend"))
        texte = fichier.read_text(encoding="utf-8", errors="replace")
        paquet.files.append(
            FileEntry(path=fichier.relative_to(racine).as_posix(), loc=texte.count("\n") or 1)
        )
        for cible in IMPORT_RELATIF.findall(texte):
            resolu = _resoudre(fichier, cible)
            if resolu is None:
                continue
            destination = resolu.parent.relative_to(racine).as_posix()
            if destination != cle:
                paquet.imports_out.add(destination)

    # Meme garde que cote backend : une arete vers un repertoire sans note
    # produirait un wikilien mort dans la carte generee.
    for paquet in paquets.values():
        paquet.imports_out &= paquets.keys()

    for paquet in paquets.values():
        for destination in paquet.imports_out:
            paquets[destination].imports_in.add(paquet.key)
    return paquets
```

- [ ] **Step 4 : Lancer les tests**

Run : `.venv/Scripts/python.exe -m pytest tests/scripts/test_vault_scan_frontend.py -v`
Expected : 9 PASS

- [ ] **Step 5 : Vérifier sur le dépôt réel**

Run :
```bash
.venv/Scripts/python.exe -c "from pathlib import Path; from scripts.vault.scan_frontend import scanner_frontend; p = scanner_frontend(Path('.')); print(len(p), 'paquets'); print(sorted(p)[:5])"
```
Expected : plus de 50 paquets, tous préfixés `frontend/src/`.

- [ ] **Step 6 : Formater et committer**

```bash
.venv-tools/Scripts/black.exe scripts/vault tests/scripts/test_vault_scan_frontend.py
.venv-tools/Scripts/ruff.exe check scripts/vault tests/scripts/test_vault_scan_frontend.py
git add scripts/vault/scan_frontend.py tests/scripts/test_vault_scan_frontend.py
git -c core.autocrlf=false commit -m "feat(vault): scanner des imports frontend pour la carte generee"
```

---

### Task 4 : Scanner du câblage DI

**Files:**
- Create: `scripts/vault/scan_wiring.py`
- Test: `tests/scripts/test_vault_scan_wiring.py`

**Interfaces:**
- Consumes: `Consumer`, `Provider`, `WiringReport` de `scripts.vault.model`.
- Produces : `scanner_cablage(racine: Path) -> WiringReport`.

**Contexte indispensable.** Le container vit dans `backend/api/animetix/containers/` (un **paquet**,
pas le fichier `containers.py` voisin, qui est vide et mort — un paquet l'emporte sur un module de
même nom). `containers/__init__.py` déclare les sous-containers ainsi :

```python
inference = providers.Container(InferenceContainer, infrastructure=infrastructure)
core = providers.Container(CoreServicesContainer, ...)
```

Les services sont déclarés dans `containers/{agentic,core_services,inference,infrastructure,persistence}.py`,
en attributs de classe du type `providers.Singleton(...)` / `providers.Factory(...)`. Les
consommateurs s'injectent par annotation `Provide[Container.core.feed_composer]` (57 sites uniques
au moment de l'écriture). Ne pas importer ces modules — Django n'est pas configuré ; tout passe par
l'AST et une expression régulière.

- [ ] **Step 1 : Écrire le test qui échoue**

Créer `tests/scripts/test_vault_scan_wiring.py` :

```python
from pathlib import Path

from scripts.vault.model import Consumer
from scripts.vault.scan_wiring import scanner_cablage

INIT = """\
from dependency_injector import containers, providers

from .core_services import CoreServicesContainer
from .inference import InferenceContainer


class Container(containers.DeclarativeContainer):
    inference = providers.Container(InferenceContainer)
    core = providers.Container(CoreServicesContainer, inference=inference)
"""

CORE = """\
from dependency_injector import containers, providers


class CoreServicesContainer(containers.DeclarativeContainer):
    inference = providers.DependenciesContainer()
    game_service = providers.Singleton(GameService, moteur=inference.moteur)
    feed_composer = providers.Factory(FeedComposer)
"""

INFERENCE = """\
from dependency_injector import containers, providers

from .lazy import LazyClass


class InferenceContainer(containers.DeclarativeContainer):
    moteur = providers.Singleton(LazyClass("adapters.inference.unified", "UnifiedAdapter"))
"""

VUE = """\
from dependency_injector.wiring import Provide, inject

from ..containers import Container


class MediaExploreView(views.APIView):
    @inject
    def get(self, request, feed_composer=Provide[Container.core.feed_composer]):
        return feed_composer.compose()
"""


def _depot(tmp_path: Path) -> Path:
    fichiers = {
        "backend/api/animetix/containers/__init__.py": INIT,
        "backend/api/animetix/containers/core_services.py": CORE,
        "backend/api/animetix/containers/inference.py": INFERENCE,
        "backend/api/animetix/api/explore.py": VUE,
    }
    for chemin, contenu in fichiers.items():
        cible = tmp_path / chemin
        cible.parent.mkdir(parents=True, exist_ok=True)
        cible.write_text(contenu, encoding="utf-8", newline="\n")
    return tmp_path


def test_les_services_sont_prefixes_par_leur_sous_container(tmp_path):
    rapport = scanner_cablage(_depot(tmp_path))
    chemins = {fournisseur.chemin for fournisseur in rapport.providers}
    assert "core.game_service" in chemins
    assert "inference.moteur" in chemins


def test_le_type_de_provider_est_conserve(tmp_path):
    rapport = scanner_cablage(_depot(tmp_path))
    natures = {fournisseur.chemin: fournisseur.nature for fournisseur in rapport.providers}
    assert natures["core.game_service"] == "Singleton"
    assert natures["core.feed_composer"] == "Factory"


def test_la_cible_est_rendue_lisible(tmp_path):
    rapport = scanner_cablage(_depot(tmp_path))
    cibles = {fournisseur.chemin: fournisseur.cible for fournisseur in rapport.providers}
    assert cibles["core.game_service"] == "GameService"
    assert "UnifiedAdapter" in cibles["inference.moteur"]


def test_les_declarations_de_dependance_ne_sont_pas_des_services(tmp_path):
    rapport = scanner_cablage(_depot(tmp_path))
    chemins = {fournisseur.chemin for fournisseur in rapport.providers}
    assert "core.inference" not in chemins


def test_les_sites_d_injection_sont_releves(tmp_path):
    rapport = scanner_cablage(_depot(tmp_path))
    assert rapport.consumers == [
        Consumer(fichier="backend/api/animetix/api/explore.py", provider="core.feed_composer")
    ]


def test_un_depot_sans_container_ne_plante_pas(tmp_path):
    rapport = scanner_cablage(tmp_path)
    assert rapport.providers == []
    assert rapport.consumers == []
```

- [ ] **Step 2 : Lancer le test pour vérifier qu'il échoue**

Run : `.venv/Scripts/python.exe -m pytest tests/scripts/test_vault_scan_wiring.py -v`
Expected : FAIL avec `ModuleNotFoundError: No module named 'scripts.vault.scan_wiring'`

- [ ] **Step 3 : Écrire `scripts/vault/scan_wiring.py`**

```python
"""Releve du cablage dependency_injector : services declares et sites d'injection."""

from __future__ import annotations

import ast
import re
from pathlib import Path

from .model import Consumer, Provider, WiringReport

CONTAINERS = "backend/api/animetix/containers"
SITES = "backend/api"
INJECTION = re.compile(r"Provide\[Container\.([a-z_][a-z_0-9]*)\.([a-z_][a-z_0-9]*)\]")
# providers.Container declare un sous-container, les trois autres sont des points
# d'extension : aucun n'est un service consommable.
NON_SERVICES = {"Container", "Dependency", "DependenciesContainer", "Configuration"}


def _nom_appel(appel: ast.Call) -> str:
    morceaux: list[str] = []
    noeud: ast.expr = appel.func
    while isinstance(noeud, ast.Attribute):
        morceaux.append(noeud.attr)
        noeud = noeud.value
    if isinstance(noeud, ast.Name):
        morceaux.append(noeud.id)
    return ".".join(reversed(morceaux))


def _affectations(corps: list[ast.stmt]):
    for noeud in corps:
        if (
            isinstance(noeud, ast.Assign)
            and len(noeud.targets) == 1
            and isinstance(noeud.targets[0], ast.Name)
            and isinstance(noeud.value, ast.Call)
        ):
            yield noeud.targets[0].id, noeud.value


def _sous_containers(chemin: Path) -> dict[str, str]:
    """Nom de classe du sous-container -> nom d'attribut dans Container."""
    arbre = ast.parse(chemin.read_text(encoding="utf-8", errors="replace"))
    resultat: dict[str, str] = {}
    for noeud in ast.walk(arbre):
        if not isinstance(noeud, ast.ClassDef):
            continue
        for attribut, appel in _affectations(noeud.body):
            if _nom_appel(appel) != "providers.Container":
                continue
            if appel.args and isinstance(appel.args[0], ast.Name):
                resultat[appel.args[0].id] = attribut
    return resultat


def _cible(appel: ast.Call) -> str:
    if not appel.args:
        return ""
    rendu = ast.unparse(appel.args[0])
    return rendu if len(rendu) <= 80 else rendu[:77] + "..."


def _providers(dossier: Path, sous_containers: dict[str, str]) -> list[Provider]:
    trouves: list[Provider] = []
    for chemin in sorted(dossier.glob("*.py")):
        arbre = ast.parse(chemin.read_text(encoding="utf-8", errors="replace"))
        for noeud in arbre.body:
            if not isinstance(noeud, ast.ClassDef):
                continue
            prefixe = sous_containers.get(noeud.name)
            if prefixe is None:
                continue
            for attribut, appel in _affectations(noeud.body):
                nom = _nom_appel(appel)
                if not nom.startswith("providers."):
                    continue
                type_provider = nom.split(".", 1)[1]
                if type_provider in NON_SERVICES:
                    continue
                trouves.append(
                    Provider(
                        chemin=f"{prefixe}.{attribut}",
                        nature=type_provider,
                        cible=_cible(appel),
                    )
                )
    return trouves


def _consumers(racine: Path) -> list[Consumer]:
    base = racine / SITES
    if not base.is_dir():
        return []
    trouves: set[Consumer] = set()
    for chemin in base.rglob("*.py"):
        if "__pycache__" in chemin.parts:
            continue
        texte = chemin.read_text(encoding="utf-8", errors="replace")
        for sous_container, service in INJECTION.findall(texte):
            trouves.add(
                Consumer(
                    fichier=chemin.relative_to(racine).as_posix(),
                    provider=f"{sous_container}.{service}",
                )
            )
    return sorted(trouves, key=lambda c: (c.fichier, c.provider))


def scanner_cablage(racine: Path) -> WiringReport:
    racine = racine.resolve()
    dossier = racine / CONTAINERS
    init = dossier / "__init__.py"
    if not init.is_file():
        return WiringReport(providers=[], consumers=_consumers(racine))
    sous_containers = _sous_containers(init)
    return WiringReport(
        providers=sorted(_providers(dossier, sous_containers), key=lambda p: p.chemin),
        consumers=_consumers(racine),
    )
```

- [ ] **Step 4 : Lancer les tests**

Run : `.venv/Scripts/python.exe -m pytest tests/scripts/test_vault_scan_wiring.py -v`
Expected : 6 PASS

- [ ] **Step 5 : Vérifier sur le dépôt réel**

Run :
```bash
.venv/Scripts/python.exe -c "from pathlib import Path; from scripts.vault.scan_wiring import scanner_cablage; r = scanner_cablage(Path('.')); print(len(r.providers), 'services,', len(r.consumers), 'sites'); print([p.chemin for p in r.providers[:5]])"
```
Expected : au moins 20 services et environ 57 sites d'injection. Les chemins doivent commencer par
`agentic.`, `core.`, `inference.`, `infrastructure.` ou `persistence.`. Si `providers` est vide, la
détection des sous-containers est cassée.

- [ ] **Step 6 : Formater et committer**

```bash
.venv-tools/Scripts/black.exe scripts/vault tests/scripts/test_vault_scan_wiring.py
.venv-tools/Scripts/ruff.exe check scripts/vault tests/scripts/test_vault_scan_wiring.py
git add scripts/vault/scan_wiring.py tests/scripts/test_vault_scan_wiring.py
git -c core.autocrlf=false commit -m "feat(vault): releve du cablage dependency_injector"
```

---

### Task 5 : CLI de génération et première carte

**Files:**
- Create: `scripts/vault/generate_map.py`
- Test: `tests/scripts/test_vault_generate_map.py`
- Create (généré) : `vault/carte/*.md`

**Interfaces:**
- Consumes: `scanner_backend`, `scanner_frontend`, `scanner_cablage`, `render_package`,
  `render_wiring`, `render_index`, `slug`.
- Produces : `generer(racine: Path, sortie: Path) -> int` (nombre de fichiers écrits) et
  `main(argv: list[str] | None = None) -> int`.

- [ ] **Step 1 : Écrire le test qui échoue**

Créer `tests/scripts/test_vault_generate_map.py` :

```python
from pathlib import Path

from scripts.vault.generate_map import generer


def _depot(tmp_path: Path) -> Path:
    fichiers = {
        "backend/core/domain/game.py": "import os\n",
        "frontend/src/hooks/useBx.ts": "export const useBx = () => 0;\n",
        "backend/api/animetix/containers/__init__.py": "",
    }
    for chemin, contenu in fichiers.items():
        cible = tmp_path / chemin
        cible.parent.mkdir(parents=True, exist_ok=True)
        cible.write_text(contenu, encoding="utf-8", newline="\n")
    return tmp_path


def test_une_note_par_paquet_plus_index_et_cablage(tmp_path):
    racine = _depot(tmp_path)
    sortie = racine / "vault" / "carte"
    generer(racine, sortie)
    noms = {chemin.name for chemin in sortie.glob("*.md")}
    assert "backend-core-domain.md" in noms
    assert "frontend-src-hooks.md" in noms
    assert "index.md" in noms
    assert "cablage-di.md" in noms


def test_la_generation_est_deterministe(tmp_path):
    racine = _depot(tmp_path)
    sortie = racine / "vault" / "carte"
    generer(racine, sortie)
    premier = {c.name: c.read_bytes() for c in sorted(sortie.glob("*.md"))}
    generer(racine, sortie)
    second = {c.name: c.read_bytes() for c in sorted(sortie.glob("*.md"))}
    assert premier == second


def test_une_note_orpheline_est_supprimee(tmp_path):
    racine = _depot(tmp_path)
    sortie = racine / "vault" / "carte"
    generer(racine, sortie)
    orpheline = sortie / "backend-paquet-disparu.md"
    orpheline.write_text("reste d'une generation precedente\n", encoding="utf-8", newline="\n")
    generer(racine, sortie)
    assert not orpheline.exists()


def test_les_fins_de_ligne_sont_en_lf(tmp_path):
    racine = _depot(tmp_path)
    sortie = racine / "vault" / "carte"
    generer(racine, sortie)
    assert b"\r\n" not in (sortie / "index.md").read_bytes()
```

- [ ] **Step 2 : Lancer le test pour vérifier qu'il échoue**

Run : `.venv/Scripts/python.exe -m pytest tests/scripts/test_vault_generate_map.py -v`
Expected : FAIL avec `ModuleNotFoundError: No module named 'scripts.vault.generate_map'`

- [ ] **Step 3 : Écrire `scripts/vault/generate_map.py`**

```python
"""Regenere vault/carte/ : une note par repertoire de code, plus l'index et le cablage.

Usage : python -m scripts.vault.generate_map [--racine .] [--sortie vault/carte]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .render import render_index, render_package, render_wiring, slug
from .scan_backend import scanner_backend
from .scan_frontend import scanner_frontend
from .scan_wiring import scanner_cablage


def _ecrire(chemin: Path, contenu: str) -> None:
    chemin.write_text(contenu, encoding="utf-8", newline="\n")


def generer(racine: Path, sortie: Path) -> int:
    racine = racine.resolve()
    paquets = {**scanner_backend(racine), **scanner_frontend(racine)}
    cablage = scanner_cablage(racine)

    sortie.mkdir(parents=True, exist_ok=True)
    for ancienne in sortie.glob("*.md"):
        ancienne.unlink()

    for paquet in paquets.values():
        _ecrire(sortie / f"{slug(paquet.key)}.md", render_package(paquet))
    _ecrire(sortie / "cablage-di.md", render_wiring(cablage))
    _ecrire(sortie / "index.md", render_index(list(paquets.values())))
    return len(paquets) + 2


def main(argv: list[str] | None = None) -> int:
    analyseur = argparse.ArgumentParser(description="Regenere la carte du code du vault Obsidian.")
    analyseur.add_argument("--racine", default=".", help="racine du depot")
    analyseur.add_argument("--sortie", default="vault/carte", help="dossier de sortie, relatif a la racine")
    arguments = analyseur.parse_args(argv)
    racine = Path(arguments.racine).resolve()
    ecrits = generer(racine, racine / arguments.sortie)
    print(f"{ecrits} notes ecrites dans {arguments.sortie}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 4 : Lancer les tests**

Run : `.venv/Scripts/python.exe -m pytest tests/scripts/test_vault_generate_map.py -v`
Expected : 4 PASS

- [ ] **Step 5 : Générer la carte réelle**

Run : `.venv/Scripts/python.exe -m scripts.vault.generate_map`
Expected : un message du type « N notes ecrites dans vault/carte ».

Vérifier ensuite que la génération est stable sur le vrai dépôt :
```bash
.venv/Scripts/python.exe -m scripts.vault.generate_map
git status --porcelain vault/carte | head
```
Expected après un premier `git add` : la seconde exécution ne produit **aucune** modification.

- [ ] **Step 6 : Committer**

```bash
.venv-tools/Scripts/black.exe scripts/vault tests/scripts/test_vault_generate_map.py
.venv-tools/Scripts/ruff.exe check scripts/vault tests/scripts/test_vault_generate_map.py
git add scripts/vault/generate_map.py tests/scripts/test_vault_generate_map.py vault/carte
git -c core.autocrlf=false commit -m "feat(vault): CLI de generation et premiere carte du code"
```

---

### Task 6 : Vérificateur de liens

**Files:**
- Create: `scripts/vault/check_links.py`
- Test: `tests/scripts/test_vault_links.py`

**Interfaces:**
- Consumes: rien.
- Produces : `verifier(racine: Path) -> list[str]` — liste de descriptions de liens cassés, vide si
  tout résout. `noms_de_notes(racine: Path) -> set[str]`.

**Pourquoi cette tâche vient avant les notes rédigées.** Les notes de domaine sont de la prose : sans
garde, elles pourrissent silencieusement dès qu'un paquet est renommé. Ce vérificateur est le seul
test que la couche écrite à la main peut avoir. Il tourne dans la suite pytest normale, donc la CI
casse quand un lien meurt.

Les liens vers `ops/...` sont tolérés : `vault/ops/` est gitignoré, donc absent de tout clone.

- [ ] **Step 1 : Écrire le test qui échoue**

Créer `tests/scripts/test_vault_links.py` :

```python
from pathlib import Path

from scripts.vault.check_links import verifier

RACINE_DEPOT = Path(__file__).resolve().parents[2]


def _vault(tmp_path: Path, contenu_note: str) -> Path:
    (tmp_path / "vault" / "domaines").mkdir(parents=True)
    (tmp_path / "vault" / "carte").mkdir(parents=True)
    (tmp_path / "docs").mkdir(parents=True)
    (tmp_path / "vault" / "carte" / "backend-core-domain.md").write_text(
        "# carte\n", encoding="utf-8", newline="\n"
    )
    (tmp_path / "docs" / "ARCHITECTURE.md").write_text("# archi\n", encoding="utf-8", newline="\n")
    (tmp_path / "vault" / "domaines" / "inference.md").write_text(
        contenu_note, encoding="utf-8", newline="\n"
    )
    return tmp_path


def test_un_vault_sain_ne_remonte_rien(tmp_path):
    racine = _vault(
        tmp_path,
        "Voir [[backend-core-domain]] et [ARCHITECTURE](../../docs/ARCHITECTURE.md).\n",
    )
    assert verifier(racine) == []


def test_un_wikilien_mort_est_signale(tmp_path):
    racine = _vault(tmp_path, "Voir [[backend-paquet-inexistant]].\n")
    casses = verifier(racine)
    assert len(casses) == 1
    assert "backend-paquet-inexistant" in casses[0]


def test_un_lien_relatif_mort_est_signale(tmp_path):
    racine = _vault(tmp_path, "Voir [spec](../../docs/PAS_LA.md).\n")
    casses = verifier(racine)
    assert len(casses) == 1
    assert "PAS_LA.md" in casses[0]


def test_un_lien_vers_ops_est_tolere(tmp_path):
    racine = _vault(tmp_path, "Voir [[ops/incidents-facturation]].\n")
    assert verifier(racine) == []


def test_une_ancre_ne_casse_pas_la_resolution(tmp_path):
    racine = _vault(
        tmp_path,
        "Voir [[backend-core-domain#Fichiers]] et [archi](../../docs/ARCHITECTURE.md#couches).\n",
    )
    assert verifier(racine) == []


def test_un_alias_de_wikilien_est_ignore(tmp_path):
    racine = _vault(tmp_path, "Voir [[backend-core-domain|le domaine]].\n")
    assert verifier(racine) == []


def test_une_url_externe_est_ignoree(tmp_path):
    racine = _vault(tmp_path, "Voir [prod](https://animetix.xyz).\n")
    assert verifier(racine) == []


def test_le_vault_reel_na_aucun_lien_casse():
    assert verifier(RACINE_DEPOT) == []
```

- [ ] **Step 2 : Lancer le test pour vérifier qu'il échoue**

Run : `.venv/Scripts/python.exe -m pytest tests/scripts/test_vault_links.py -v`
Expected : FAIL avec `ModuleNotFoundError: No module named 'scripts.vault.check_links'`

- [ ] **Step 3 : Écrire `scripts/vault/check_links.py`**

```python
"""Verifie que tout lien ecrit dans vault/ resout vers une note ou un fichier reel."""

from __future__ import annotations

import os
import re
from pathlib import Path

WIKILIEN = re.compile(r"\[\[([^\]\[]+)\]\]")
LIEN_MD = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")
REPERTOIRES_EXCLUS = {
    ".git",
    ".venv",
    ".venv-tools",
    ".claude",
    "node_modules",
    "wandb",
    "checkpoints",
    "dist",
    "__pycache__",
}
# vault/ops/ est gitignore : ses notes existent en local, jamais dans un clone.
PREFIXES_TOLERES = ("ops/",)


def noms_de_notes(racine: Path) -> set[str]:
    """Tous les noms de notes du depot.

    Parcours par os.walk et non rglob : il faut elaguer frontend/node_modules,
    sinon le test met des dizaines de secondes a descendre dedans pour rien.
    """
    noms: set[str] = set()
    for dossier, sous_dossiers, fichiers in os.walk(racine):
        sous_dossiers[:] = [d for d in sous_dossiers if d not in REPERTOIRES_EXCLUS]
        for fichier in fichiers:
            if fichier.endswith(".md"):
                noms.add(fichier[: -len(".md")])
    return noms


def _cible_wikilien(brut: str) -> str:
    return brut.split("|", 1)[0].split("#", 1)[0].strip()


def verifier(racine: Path) -> list[str]:
    racine = racine.resolve()
    vault = racine / "vault"
    if not vault.is_dir():
        return []
    notes = noms_de_notes(racine)
    casses: list[str] = []

    for chemin in sorted(vault.rglob("*.md")):
        if "ops" in chemin.relative_to(vault).parts:
            continue
        origine = chemin.relative_to(racine).as_posix()
        texte = chemin.read_text(encoding="utf-8", errors="replace")

        for brut in WIKILIEN.findall(texte):
            cible = _cible_wikilien(brut)
            if not cible or cible.startswith(PREFIXES_TOLERES):
                continue
            if Path(cible).name not in notes:
                casses.append(f"{origine} : wikilien mort [[{cible}]]")

        for brut in LIEN_MD.findall(texte):
            if brut.startswith(("http://", "https://", "#", "mailto:")):
                continue
            relatif = brut.split("#", 1)[0]
            if not relatif:
                continue
            if not (chemin.parent / relatif).resolve().exists():
                casses.append(f"{origine} : lien relatif mort ({brut})")

    return casses
```

- [ ] **Step 4 : Lancer les tests**

Run : `.venv/Scripts/python.exe -m pytest tests/scripts/test_vault_links.py -v`
Expected : 8 PASS. Le dernier test passe parce que `vault/carte/` ne contient que des wikiliens
générés vers des notes qui existent.

- [ ] **Step 5 : Committer**

```bash
.venv-tools/Scripts/black.exe scripts/vault tests/scripts/test_vault_links.py
.venv-tools/Scripts/ruff.exe check scripts/vault tests/scripts/test_vault_links.py
git add scripts/vault/check_links.py tests/scripts/test_vault_links.py
git -c core.autocrlf=false commit -m "test(vault): un lien mort dans le vault fait echouer la suite"
```

---

### Task 7 : Configuration Obsidian et porte d'entrée

**Files:**
- Create: `.obsidian/app.json`
- Modify: `.gitignore` (ajouter la section Obsidian en fin de fichier)
- Create: `vault/00-commence-ici.md`
- Create: `vault/domaines/_modele.md`

**Interfaces:**
- Consumes: `vault/carte/index.md` produit par la Task 5.
- Produces : le vault ouvrable dans Obsidian ; le gabarit que les Tasks 8 à 11 remplissent.

- [ ] **Step 1 : Écrire la configuration Obsidian**

Créer `.obsidian/app.json` :

```json
{
  "alwaysUpdateLinks": true,
  "newLinkFormat": "shortest",
  "useMarkdownLinks": false,
  "showUnsupportedFiles": false,
  "attachmentFolderPath": "docs/images",
  "userIgnoreFilters": [
    ".claude/",
    ".git/",
    ".venv/",
    ".venv-tools/",
    "winvenv/",
    "backend/api/media/",
    "backend/api/wandb/",
    "checkpoints/",
    "data/",
    "frontend/dist/",
    "frontend/node_modules/",
    "node_modules/",
    "wandb/"
  ]
}
```

- [ ] **Step 2 : Étendre `.gitignore`**

Ajouter en fin de `.gitignore` :

```gitignore
# --- Obsidian ---
# La config du vault est versionnee ; l'etat local de l'app ne l'est pas.
.obsidian/workspace.json
.obsidian/workspace-mobile.json
.obsidian/cache
.obsidian/plugins/
# Notes operationnelles : acces, montants GCP, incidents, failles mesurees.
# Le depot est public, ce dossier ne doit jamais y entrer.
vault/ops/
```

- [ ] **Step 3 : Vérifier que l'exclusion fonctionne**

Run :
```bash
mkdir -p vault/ops && echo "test" > vault/ops/sonde.md
git status --porcelain vault/ops
```
Expected : **aucune** sortie. Si `?? vault/ops/` apparaît, la règle est mal placée.

Puis : `rm vault/ops/sonde.md`

- [ ] **Step 4 : Écrire la porte d'entrée**

Créer `vault/00-commence-ici.md` :

```markdown
# Commence ici

Ce dépôt est aussi un vault Obsidian. Ce que tu lis ici n'est pas une documentation de plus :
c'est l'index qui relie ce qui existait déjà — le [README](../README.md), les 109 specs et plans
de [docs/](../docs/), le [TODO](../TODO.md) — au code réel et à ce qui tourne vraiment.

## Les couches

| Dossier | Écrit par | À quoi ça sert |
| --- | --- | --- |
| `parcours/` | à la main | Des traversées à lire d'un bout à l'autre. Commence par là. |
| `domaines/` | à la main | Une note de référence par domaine. Se consulte, ne se lit pas. |
| `carte/` | un script | La structure du code, régénérée. Jetable. |
| `ops/` | à la main | Local, non publié. Absent de ce clone si tu n'es pas sur la machine d'origine. |

## Par où commencer

Les parcours sont les portes d'entrée. Ils n'ajoutent aucun fait : ils enchaînent les domaines
en racontant une traversée.

- Comprendre le système : [[comment-une-requete-de-jeu-traverse-le-systeme]]
- Comprendre l'IA : [[comment-une-reponse-ia-est-produite]]
- Comprendre l'écart entre la promesse et la réalité : [[ce-qui-tourne-vraiment-en-prod]]
- Comprendre la facture : [[ou-part-l-argent]]
- Reprendre le travail : [[par-quoi-reprendre]]

Pour la structure brute du code : [[index]].

## Comment lire une note de domaine

Chaque note de `domaines/` suit le même ordre. La section qui compte le plus est
**« Ce qui marche vraiment »** : c'est le seul endroit du dépôt où l'écart entre ce que le README
annonce et ce que la production sert est écrit noir sur blanc.

Le frontmatter porte un champ `statut` (`vivant`, `partiel`, `dormant`, `cassé`) et un champ `maj`
donnant la date de dernière vérification. Une note non datée est une note à ne pas croire.

## Ce que ce vault ne fait pas

Il ne remplace pas le code, et il n'a pas autorité sur lui. Quand une note et le code se
contredisent, le code a raison et la note est un bug — signale-le en corrigeant la note.

## Entretenir le vault

Régénérer la carte après un renommage ou un déplacement de module :

```
python -m scripts.vault.generate_map
```

Vérifier qu'aucun lien n'est mort (tourne aussi dans la suite pytest) :

```
python -m pytest tests/scripts/test_vault_links.py
```
```

Attention : le bloc de code imbriqué ci-dessus fait partie du contenu du fichier. L'écrire tel
quel, sans les clôtures externes.

- [ ] **Step 5 : Écrire le gabarit de note de domaine**

Créer `vault/domaines/_modele.md` :

```markdown
---
domaine: nom-court
statut: partiel
maj: AAAA-MM-JJ
---

# Titre du domaine

## En une phrase

Ce que ce domaine fait, sans jargon, en une phrase qu'on comprend sans connaître le projet.

## Pourquoi c'est comme ça

La décision structurante et sa raison. Ce qui a été essayé puis écarté, et pourquoi. Si la
décision vient d'une spec, lier la spec plutôt que la résumer.

## Où ça vit

Les points d'entrée du code, en liens cliquables. Les notes de carte concernées.

## Ce qui marche vraiment

L'écart entre ce que le README annonce et ce que la production sert. Toute affirmation ici est
adossée à une vérification : code lu, `git log`, ou sortie de commande. Ce qui n'a pas été
vérifié est écrit comme tel, jamais lissé.

## Pièges

Ce qui fait perdre une demi-journée à qui touche ce domaine sans le savoir.

## Voir aussi

Les specs, plans et entrées du TODO rattachés.
```

- [ ] **Step 6 : Vérifier que rien n'est cassé**

Run : `.venv/Scripts/python.exe -m pytest tests/scripts/test_vault_links.py -v`
Expected : **FAIL** sur `test_le_vault_reel_na_aucun_lien_casse` — `00-commence-ici.md` pointe vers
cinq parcours qui n'existent pas encore. C'est attendu.

Créer les cinq fichiers de parcours vides pour lever l'échec, chacun contenant seulement son titre
(ils seront rédigés en Task 12) :

```bash
mkdir -p vault/parcours
for nom in comment-une-requete-de-jeu-traverse-le-systeme comment-une-reponse-ia-est-produite ce-qui-tourne-vraiment-en-prod ou-part-l-argent par-quoi-reprendre; do
  printf '# %s\n\n> À rédiger (Task 12 du plan).\n' "$nom" > "vault/parcours/$nom.md"
done
```

Relancer : `.venv/Scripts/python.exe -m pytest tests/scripts/test_vault_links.py -v`
Expected : 8 PASS

- [ ] **Step 7 : Committer**

```bash
git add .obsidian .gitignore vault/00-commence-ici.md vault/domaines/_modele.md vault/parcours
git -c core.autocrlf=false commit -m "feat(vault): config Obsidian, porte d'entree et gabarit de domaine"
```

- [ ] **Step 8 : Ouvrir le vault dans Obsidian**

Ouvrir Obsidian → « Open folder as vault » → la racine du dépôt. Vérifier que le graphe n'affiche
pas des milliers de nœuds parasites et que `[[index]]` résout depuis `00-commence-ici`. Si le
graphe est illisible, une exclusion manque dans `userIgnoreFilters`.

---

### Task 8 : Deux notes de domaine — JALON DE VALIDATION

**Files:**
- Create: `vault/domaines/inference.md`
- Create: `vault/domaines/infra-gcp-deploiement.md`

**Interfaces:**
- Consumes: `vault/domaines/_modele.md`, `vault/carte/*.md`.
- Produces : le format que les Tasks 9 à 11 répliquent 15 fois.

**Pourquoi ces deux-là.** Ce sont les domaines les plus denses en pièges du dépôt, donc ceux qui
révèlent le mieux si le format tient. Un format qui n'arrive pas à porter « le tag `qwen3.5:9b`
pinné en prod n'existe pas dans l'image brain, et `/health` répond quand même `online` » est un
format inutile.

**Sources à lire avant d'écrire** — ne pas rédiger de mémoire :
- Pour `inference.md` : `backend/adapters/inference/`, en particulier `fallback_adapter.py` et
  `unified_inference_adapter.py` ; `backend/api/animetix/containers/inference.py` ;
  `backend/core/utils/{inference_config,local_models}.py` ; `docs/EXPLICATION_IA.md` ;
  `requirements-brain.txt` ; les notes de mémoire sur le brain GPU.
- Pour `infra-gcp-deploiement.md` : `cloudbuild.yaml` ; `deploy/` ; `scripts/deploy/` ;
  `.github/workflows/ci.yml` ; `docs/COST_AUDIT.md` (dont les conclusions sont contestées) ;
  `docs/DEPLOY_LFS_TO_GCS.md` ; `docs/RUNBOOK_BILLING_RESTORE.md`.

- [ ] **Step 1 : Lire les sources d'`inference.md`**

Lire les fichiers listés ci-dessus. Pour chaque affirmation destinée à « Ce qui marche vraiment »,
noter la preuve : chemin et numéro de ligne, ou commande exécutée et sa sortie.

- [ ] **Step 2 : Écrire `vault/domaines/inference.md`**

Suivre `_modele.md` à la lettre : mêmes titres de section, même ordre, frontmatter complet avec
`domaine: inference`, un `statut` choisi parmi `vivant`/`partiel`/`dormant`/`cassé`, et `maj` à la
date du jour.

Contraintes de contenu :
- « Où ça vit » contient au moins trois liens Markdown relatifs vers des fichiers réels, et au
  moins un wikilien vers une note de `carte/`.
- « Ce qui marche vraiment » distingue explicitement ce qui tourne en local (Ollama), ce qui tourne
  en production, et ce qui n'est câblé nulle part.
- Toute affirmation invérifiable est préfixée par « **Non vérifié :** ».
- « Voir aussi » lie au moins une spec de `docs/specs/` ou `docs/plans/`.

- [ ] **Step 3 : Lire les sources d'`infra-gcp-deploiement.md`**

Idem. Un point demande une attention particulière : `docs/COST_AUDIT.md` conclut que le GPU ne
coûte presque rien, alors que les sondes `/health` réveillent le service L4. La note doit trancher
et dire laquelle des deux sources est fausse, avec la preuve.

- [ ] **Step 4 : Écrire `vault/domaines/infra-gcp-deploiement.md`**

Mêmes contraintes qu'à l'étape 2. En plus : la note doit dire explicitement que le déploiement en
production n'est **jamais** déclenché par un `push`, et par quelle commande il l'est.

- [ ] **Step 5 : Vérifier les liens**

Run : `.venv/Scripts/python.exe -m pytest tests/scripts/test_vault_links.py -v`
Expected : 8 PASS. Tout lien mort doit être corrigé avant de committer.

- [ ] **Step 6 : Committer**

```bash
git add vault/domaines/inference.md vault/domaines/infra-gcp-deploiement.md
git -c core.autocrlf=false commit -m "docs(vault): notes de domaine inference et infra GCP"
```

- [ ] **Step 7 : ARRÊT — faire valider le format**

Ne pas enchaîner sur la Task 9. Présenter les deux notes et demander explicitement :
le niveau de détail est-il le bon ? la section « Ce qui marche vraiment » tient-elle ses
promesses ? faut-il ajouter ou retirer une section du gabarit ?

Si le gabarit change, mettre à jour `_modele.md` **et** les deux notes avant de continuer.

---

### Task 9 : Domaines — cœur applicatif

**Files:**
- Create: `vault/domaines/architecture-hexagonale-di.md`
- Create: `vault/domaines/jeux.md`
- Create: `vault/domaines/recherche-rag.md`
- Create: `vault/domaines/graphe-de-connaissances.md`
- Create: `vault/domaines/economie-bx.md`

**Interfaces:**
- Consumes: le gabarit validé en Task 8.
- Produces : cinq notes suivant exactement le même format.

- [ ] **Step 1 : Lire les sources**

- Architecture & DI : `backend/core/ports/`, `backend/core/domain/`,
  `backend/api/animetix/containers/`, `tests/test_di_hygiene.py`, `tests/test_import_hygiene.py`,
  `docs/ARCHITECTURE.md`. Noter le fait que `backend/api/animetix/containers.py` est un fichier
  vide masqué par le paquet homonyme.
- Jeux : `backend/core/domain/`, `backend/api/animetix/urls/domains/games_urls.py`,
  `frontend/src/features/games/`, la table des modes du `README.md`.
- Recherche & RAG : `backend/adapters/persistence/`, `pipeline/vector_client.py`,
  `docs/analysis/2026-07-12-pgvector-empty.md`, `docs/analysis/2026-07-13-pgvector-consumers.md`.
- Graphe : `pipeline/neo4j_client.py`, `pipeline/neo4j_sync.py`, `frontend/src/features/graph/`.
- Économie Bx : `backend/api/animetix/urls/domains/billing_urls.py`,
  `frontend/src/features/billing/`, `docs/REWARDED_ADS.md`.

- [ ] **Step 2 : Écrire les cinq notes**

Une note par domaine, gabarit `_modele.md`, mêmes contraintes qu'en Task 8 : au moins trois liens
vers des fichiers réels, au moins un wikilien vers `carte/`, préfixe « **Non vérifié :** » sur tout
ce qui n'a pas été constaté, au moins une spec en « Voir aussi ».

- [ ] **Step 3 : Vérifier les liens**

Run : `.venv/Scripts/python.exe -m pytest tests/scripts/test_vault_links.py -v`
Expected : 8 PASS

- [ ] **Step 4 : Committer**

```bash
git add vault/domaines
git -c core.autocrlf=false commit -m "docs(vault): domaines architecture, jeux, RAG, graphe, Bx"
```

---

### Task 10 : Domaines — surfaces utilisateur

**Files:**
- Create: `vault/domaines/manga-suwayomi.md`
- Create: `vault/domaines/explore-recommandations.md`
- Create: `vault/domaines/companion.md`
- Create: `vault/domaines/ghost-labs.md`
- Create: `vault/domaines/social-temps-reel.md`

- [ ] **Step 1 : Lire les sources**

- Manga : `frontend/src/features/manga-reader/`,
  `backend/api/animetix/urls/domains/manga_urls.py`, les specs `docs/superpowers/specs/2026-08-*`
  sur la file de téléchargement et les catégories, `docs/specs/2026-08-06-manga-library-backup-format.md`.
  Vérifier la valeur réelle de `SUWAYOMI_URL` dans les déploiements avant d'affirmer quoi que ce
  soit sur la production.
- Explore : `backend/api/animetix/api/explore.py`, `frontend/src/features/explore/`.
- Companion : `frontend/src/features/companion/`, `backend/api/animetix/api/companion.py`,
  `docs/specs/2026-06-23-companion-longterm-memory-design.md`.
- Ghost Labs : `frontend/src/features/labs/`, `backend/api/animetix/api/cognition.py`, et les
  commits récents corrigeant des services labs branchés sur un moteur sans les méthodes voulues.
- Social & temps réel : `backend/api/animetix/consumers/`, `backend/api/animetix/routing.py`,
  `frontend/src/features/social/`. Le piège de la barre oblique finale sur les routes WebSocket
  doit y figurer.

- [ ] **Step 2 : Écrire les cinq notes**

Mêmes contraintes.

- [ ] **Step 3 : Vérifier les liens**

Run : `.venv/Scripts/python.exe -m pytest tests/scripts/test_vault_links.py -v`
Expected : 8 PASS

- [ ] **Step 4 : Committer**

```bash
git add vault/domaines
git -c core.autocrlf=false commit -m "docs(vault): domaines manga, explore, companion, labs, temps reel"
```

---

### Task 11 : Domaines — plateforme

**Files:**
- Create: `vault/domaines/garde-fous-moderation.md`
- Create: `vault/domaines/frontend-design-system.md`
- Create: `vault/domaines/pipeline-de-donnees.md`
- Create: `vault/domaines/tests-qualite.md`
- Create: `vault/domaines/securite-conformite.md`

- [ ] **Step 1 : Lire les sources**

- Garde-fous : `docs/analysis/2026-08-07-prompt-guard-bench.md`,
  `docs/plans/2026-08-07-guardchain-cpu-prefilter-*.md`,
  `docs/specs/2026-08-01-slm-moderation-tier-design.md`, et le code du guardrail. La note doit
  dire que l'étage SLM est inerte tant que l'image brain n'est pas reconstruite, et que le filtre
  par expression régulière ne protège pas.
- Frontend : `frontend/src/index.css`, `frontend/tailwind.config.js`,
  `docs/plans/2026-08-08-hex-hors-tailwind-*.md`, `docs/plans/2026-08-09-surfaces-sombres-design.md`.
- Pipeline : `pipeline/`, `pipeline/dagster.yaml`, `pipeline/dbt_project/`, `scripts/data/`.
- Tests : `pytest.ini`, `tests/README.md`, `tests/conftest.py`, `tests/test_di_hygiene.py`,
  `frontend/vitest.config.ts` s'il existe. Les pièges connus (mocks de provider DI entiers, purge
  du conftest cassant les imports ML, `waitFor` vacuous) y ont leur place.
- Sécurité & conformité : `docs/SECURITY_AUDIT_NOTES.md`, `docs/LICENSE_REVIEW_NOTES.md`,
  `docs/REWARDED_ADS.md`, `NOTICE`, `LICENSE`.

- [ ] **Step 2 : Écrire les cinq notes**

Mêmes contraintes. Attention : les faiblesses de sécurité **mesurées** vont dans `vault/ops/`
(Task 13), pas ici. Dans ces notes publiques, écrire qu'un contrôle existe et où il vit, sans
publier le détail de son taux d'échec.

- [ ] **Step 3 : Vérifier les liens**

Run : `.venv/Scripts/python.exe -m pytest tests/scripts/test_vault_links.py -v`
Expected : 8 PASS

- [ ] **Step 4 : Committer**

```bash
git add vault/domaines
git -c core.autocrlf=false commit -m "docs(vault): domaines garde-fous, frontend, pipeline, tests, securite"
```

---

### Task 12 : Les cinq parcours

**Files:**
- Modify: `vault/parcours/comment-une-requete-de-jeu-traverse-le-systeme.md`
- Modify: `vault/parcours/comment-une-reponse-ia-est-produite.md`
- Modify: `vault/parcours/ce-qui-tourne-vraiment-en-prod.md`
- Modify: `vault/parcours/ou-part-l-argent.md`
- Modify: `vault/parcours/par-quoi-reprendre.md`

**Interfaces:**
- Consumes: les 17 notes de domaine.
- Produces : les portes d'entrée référencées par `00-commence-ici.md`.

**Règle qui définit un parcours.** Un parcours **n'introduit aucun fait qui ne soit pas déjà dans
une note de domaine**. Il enchaîne des liens en racontant une traversée. Si en le rédigeant un fait
nouveau apparaît, il va d'abord dans la note de domaine concernée, puis le parcours y renvoie.
Cette règle est ce qui empêche le vault d'avoir deux versions divergentes de la même vérité.

- [ ] **Step 1 : Rédiger la traversée d'une requête de jeu**

Du clic dans `frontend/src/features/games/` jusqu'au service de domaine, en passant par l'URLconf,
la vue DRF, l'injection `Provide[Container.core...]` et la persistance. Chaque étape lie la note de
domaine correspondante.

- [ ] **Step 2 : Rédiger la traversée d'une réponse IA**

De l'entrée utilisateur au garde-fou, puis au routage d'inférence, au fallback, et au retour. La
note doit dire clairement dans quels cas **aucune** réponse n'est produite et pourquoi.

- [ ] **Step 3 : Rédiger l'état réel de la production**

Une liste par domaine avec le `statut` repris du frontmatter de chaque note. Aucune information
nouvelle : uniquement une synthèse navigable des sections « Ce qui marche vraiment ».

- [ ] **Step 4 : Rédiger où part l'argent**

Coûts fixes contre coûts variables, et ce qui déclenche les seconds. Lier
`[[infra-gcp-deploiement]]` et `[[ops/couts-gcp]]` pour les montants, qui restent hors dépôt.

- [ ] **Step 5 : Rédiger par quoi reprendre**

Un chemin de reprise ordonné, chaque étape liant l'entrée du [TODO](../../TODO.md) et le domaine
concerné. Ordonné par « ce qui débloque le plus le reste », pas par priorité déclarée.

- [ ] **Step 6 : Vérifier les liens**

Run : `.venv/Scripts/python.exe -m pytest tests/scripts/test_vault_links.py -v`
Expected : 8 PASS

- [ ] **Step 7 : Committer**

```bash
git add vault/parcours
git -c core.autocrlf=false commit -m "docs(vault): les cinq parcours d'entree"
```

---

### Task 13 : Notes opérationnelles (local, non versionné)

**Files:**
- Create (non versionné) : `vault/ops/*.md`

**Interfaces:**
- Consumes: les ~60 notes de mémoire du répertoire
  `C:\Users\bahma\.claude\projects\c--Users-bahma-PycharmProjects-Projet-solo-Double-scenario-Project\memory\`.
- Produces : les cibles des wikiliens `[[ops/...]]` posés dans les Tasks 8 à 12.

**Avertissement.** Vérifier avant chaque écriture que `git status --porcelain vault/ops` ne renvoie
rien. Ce dossier contient des accès et des faiblesses de sécurité mesurées ; le dépôt est public.

- [ ] **Step 1 : Inventorier les notes de mémoire**

Lire `MEMORY.md` du répertoire de mémoire et classer chaque entrée : publiable (elle rejoint une
note de domaine, si ce n'est déjà fait) ou non publiable (elle rejoint `vault/ops/`).

- [ ] **Step 2 : Écrire les notes ops**

Regrouper par sujet plutôt que de recopier une note par mémoire. Sujets attendus :
`acces-et-comptes.md`, `couts-gcp.md`, `incidents.md`, `failles-connues.md`,
`pieges-environnement-local.md`. Chaque note date ses faits.

- [ ] **Step 3 : Vérifier l'exclusion git**

Run : `git status --porcelain vault/ops`
Expected : aucune sortie.

- [ ] **Step 4 : Vérifier que les liens ops se résolvent dans Obsidian**

Ouvrir `vault/parcours/ou-part-l-argent.md` dans Obsidian et cliquer `[[ops/couts-gcp]]`.
Expected : la note s'ouvre. Elle restera un lien non résolu pour quiconque clone le dépôt, ce qui
est le comportement voulu.

- [ ] **Step 5 : Vérification finale de bout en bout**

Run : `.venv/Scripts/python.exe -m pytest tests/scripts/ -v`
Expected : tous les tests du vault passent.

Puis le critère de réussite de la spec : partir de `vault/00-commence-ici.md`, choisir trois
features au hasard dans la table des modes de jeu du README, et vérifier qu'en trois clics au
maximum on atteint pour chacune le code qui l'implémente, la spec qui l'a créée, et son état réel.
Si une feature échoue au test, la note de domaine correspondante a un trou : le combler.

- [ ] **Step 6 : Committer ce qui doit l'être**

```bash
git status --porcelain
```
Expected : seuls des fichiers du vault publiables, jamais `vault/ops/`.

---

## Notes de vérification (déjà établies, ne pas re-chercher)

Ces faits ont été vérifiés dans le dépôt au moment de l'écriture du plan :

- `pytest.ini` : `pythonpath = ["." , "backend", "backend/api"]`, `testpaths = tests`.
- Les tests de scripts vivent dans `tests/scripts/` et importent par `from scripts.x.y import z`
  sans qu'aucun `scripts/__init__.py` existe (paquets-espaces de noms PEP 420).
- Le container DI est le **paquet** `backend/api/animetix/containers/`, avec les sous-containers
  `infrastructure`, `persistence`, `inference`, `agentic`, `core`. Le fichier voisin
  `backend/api/animetix/containers.py` est vide et mort.
- 57 sites `Provide[Container.<sous>.<service>]` uniques sous `backend/api/`.
- Le frontend n'a **aucun** alias de chemin : ni `paths` dans `tsconfig.json`, ni `resolve.alias`
  dans `vite.config.ts`. Tous les imports internes sont relatifs.
- L'URLconf est déjà découpé par domaine sous `backend/api/animetix/urls/domains/` :
  `ai_ml_urls.py`, `billing_urls.py`, `games_urls.py`, `manga_urls.py`, `social_urls.py`.
- Les vues sont des `APIView` de Django REST Framework, pas des routeurs django-ninja.
- `docs/superpowers/` est gitignoré (`.gitignore:114`) : specs et plans versionnés vivent dans
  `docs/specs/` et `docs/plans/`.
- `.venv/Scripts/python.exe` et `.venv-tools/Scripts/black.exe` existent tous les deux ; Python
  local en 3.12.10.
