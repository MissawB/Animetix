# Suwayomi en ligne — plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** rendre toutes les fonctionnalités Suwayomi disponibles en production
via une VM GCE réveillée à la demande, sans exposer le serveur à Internet ni
laisser la facture ouverte.

**Architecture:** une VM GCE à IP interne héberge Suwayomi derrière Caddy.
Django la réveille via l'API Compute quand un appel authentifié échoue, et
répond `503 {state}` + `Retry-After` au lieu d'attendre. La VM décide seule de
s'éteindre, à partir de l'âge de la dernière requête relayée par Caddy et de
l'état de la file de téléchargement.

**Tech Stack:** Django/DRF, `dependency_injector`, `google-api-python-client`
(déjà présent — **aucune dépendance nouvelle**), React/TypeScript + Vitest,
Debian 12 + Docker Compose + systemd, `gcloud` piloté par script Python.

**Spec:** [docs/specs/2026-08-25-suwayomi-online-design.md](../specs/2026-08-25-suwayomi-online-design.md)

## Global Constraints

- **Zéro appel réseau réel ajouté aux tests.** Tout client Compute et tout
  client Suwayomi est injecté et remplacé par un double dans les tests.
- **Aucune dépendance nouvelle.** `google-api-python-client==2.197.0` et
  `google-auth==2.55.0` sont déjà dans `requirements-web.txt` (vérifié). Ne pas
  ajouter `google-cloud-compute` : toucher aux verrous de dépendances rouvre le
  problème des roues CUDA réintroduites par Dependabot.
- **Défaut local inchangé.** `SUWAYOMI_LIFECYCLE=null` est le défaut ; sans
  configuration, le comportement est exactement celui d'aujourd'hui.
- **Surcharge DI fine.** Jamais `provider.override(MagicMock())` sur un
  conteneur entier — uniquement le fournisseur visé, avec `.reset()` du
  Singleton après le test.
- **`schema.yaml` se régénère par `python scripts/sync_api.py`**, qui force
  SQLite. Le régénérer autrement produit des bornes int32 et fait échouer le
  garde de fraîcheur en boucle.
- **Commits :** `git -c core.autocrlf=false commit` (le hook `lint-staged`
  boucle sinon sur « files were modified by this hook »).
- **Outils de lint :** `black` et `mypy` depuis `.venv-tools/`, jamais `.venv`.
- **Le déploiement de la VM est manuel.** Ne jamais l'ajouter à
  `deploy-to-prod`.
- Backend : `pytest` à la racine. Frontend : `npm run test` dans `frontend/`.
- Plafond ESLint de 500 lignes par fichier dans `frontend/` : les nouveaux
  modules front restent petits et séparés.

---

## Structure des fichiers

**Créés — backend**

| Fichier | Responsabilité |
| --- | --- |
| `backend/core/ports/compute_lifecycle_port.py` | `WakeState` + contrat `peek`/`ensure_awake` |
| `backend/adapters/infrastructure/null_lifecycle_adapter.py` | défaut : aucune machine à piloter |
| `backend/adapters/infrastructure/gce_lifecycle_adapter.py` | implémentation Compute |
| `backend/api/animetix/api/core/suwayomi_status.py` | vue `/status/` |
| `tests/adapters/test_compute_lifecycle.py` | table statut → état, fenêtre de démarrage |
| `tests/api/test_suwayomi_wake.py` | 503 enrichi, anonyme vs authentifié |
| `tests/api/test_suwayomi_permissions.py` | les trois routes resserrées |

**Créés — VM**

| Fichier | Responsabilité |
| --- | --- |
| `deploy/suwayomi/docker-compose.yml` | Suwayomi + Caddy |
| `deploy/suwayomi/Caddyfile` | reverse-proxy, contrôle du jeton, journal d'accès |
| `deploy/suwayomi/idle_shutdown.py` | décision d'extinction (fonction pure + exécutable) |
| `deploy/suwayomi/provision_extensions.py` | dépôt Keiyoushi + extensions déclarées |
| `deploy/suwayomi/extensions.json` | liste déclarée des extensions |
| `deploy/suwayomi/startup-script.sh` | synchronise depuis GCS puis démarre |
| `deploy/suwayomi/systemd/suwayomi-idle.service` / `.timer` | déclencheur toutes les 2 min |
| `tests/deploy/test_idle_shutdown.py` | table de décision |

**Créés — scripts**

| Fichier | Responsabilité |
| --- | --- |
| `scripts/deploy/gcp/deploy_suwayomi.py` | infrastructure idempotente (`--check`/`--dry-run`/`--apply`) |
| `scripts/verify/verify_suwayomi.py` | vérification fonctionnelle réelle en production |

**Créés — frontend**

| Fichier | Responsabilité |
| --- | --- |
| `frontend/src/pages/explore/tachidesk/hooks/suwayomiWake.ts` | extraction de `state`/`retryAfter` |
| `frontend/src/pages/explore/tachidesk/hooks/useSuwayomiWakeRetry.ts` | reprise plafonnée |
| `frontend/src/pages/explore/tachidesk/components/SuwayomiWakeNotice.tsx` | avis à trois textes |
| `frontend/src/pages/explore/tachidesk/hooks/__tests__/suwayomiWake.test.ts` | parsing |
| `frontend/src/pages/explore/tachidesk/hooks/__tests__/useSuwayomiWakeRetry.test.ts` | reprise |

**Modifiés**

| Fichier | Nature |
| --- | --- |
| `backend/core/config.py:23-25` | 6 clés ajoutées sous la section Tachidesk/Suwayomi |
| `.env.example:86-88` | mêmes clés, documentées |
| `backend/api/animetix/containers/persistence.py:55-57` | fournisseur `suwayomi_lifecycle` |
| `backend/api/animetix/api/core/suwayomi.py:30-36` | `suwayomi_unreachable_response(request)` |
| `backend/api/animetix/api/core/suwayomi.py:41-91` | `Cache-Control` sur le proxy |
| `backend/api/animetix/api/core/suwayomi.py:463` | `extensions/action` → `IsAdminUser` |
| `backend/api/animetix/api/core/suwayomi_downloads.py:74,173` | `downloads` POST + `stop` → staff |
| `backend/api/animetix/api/core/manga/chapters.py` | passage de `request` (appels existants) |
| `backend/api/animetix/urls/domains/manga_urls.py` | route `/status/` |
| `frontend/src/utils/apiClient.ts:76-78` | `state` et `retryAfter` sur l'erreur |
| `frontend/src/pages/explore/tachidesk/hooks/useSourceExtensions.ts` | masquage staff |
| `schema.yaml` | régénéré |
| `docs/COMMANDS.md` | déploiement et vérification Suwayomi |

---

### Task 1: Phase 0 — sonde de faisabilité (jetable, point d'arrêt)

Aucun code n'est conservé. La sortie est une réponse écrite. **Si trop peu de
sources répondent, on s'arrête et on rouvre la discussion** — les tâches
suivantes ne sont pas exécutées.

**Files:**
- Create: `docs/plans/2026-08-25-suwayomi-phase0-findings.md`

**Interfaces:**
- Consumes: rien
- Produces: la décision go/no-go pour les tâches 2 à 12, et la liste des
  paquets d'extensions à écrire dans `extensions.json` (Task 10)

- [ ] **Step 0: Poser le pare-feu AVANT la machine**

`default-allow-ssh` couvre `0.0.0.0/0` **sans tag cible** : elle s'applique donc
à toute instance du projet. Créer la sonde avant le refus large exposerait son
port 22 à Internet pendant toute la mesure. Ces trois règles sont de toute façon
celles de la tâche 11, et leur création est idempotente.

```bash
gcloud compute firewall-rules create suwayomi-deny-all --direction=INGRESS   --priority=1000 --action=DENY --rules=all --source-ranges=0.0.0.0/0   --target-tags=suwayomi --network=default --project=animetix
gcloud compute firewall-rules create suwayomi-allow-vpc --direction=INGRESS   --priority=900 --action=ALLOW --rules=tcp:4567 --source-ranges=10.200.0.0/20   --target-tags=suwayomi --network=default --project=animetix
gcloud compute firewall-rules create suwayomi-allow-iap --direction=INGRESS   --priority=900 --action=ALLOW --rules=tcp:22 --source-ranges=35.235.240.0/20   --target-tags=suwayomi --network=default --project=animetix
# Temporaire : le tunnel IAP a besoin d'une autorisation sur le port qu'il
# traverse. Supprimée à l'étape 6.
gcloud compute firewall-rules create suwayomi-probe-iap --direction=INGRESS   --priority=900 --action=ALLOW --rules=tcp:4567 --source-ranges=35.235.240.0/20   --target-tags=suwayomi-probe --network=default --project=animetix
```


- [ ] **Step 1: Créer une VM jetable**

`europe-west9-a` n'avait plus de capacité `e2-small` le 2026-08-25 : la création
échoue sur `resource_availability`, pas sur un quota. Le sous-réseau étant
régional, changer de zone ne modifie ni l'adressage ni le pare-feu.


```bash
gcloud compute instances create suwayomi-probe \
  --project=animetix --zone=europe-west9-b \
  --machine-type=e2-small \
  --image-family=debian-12 --image-project=debian-cloud \
  --boot-disk-size=20GB \
  --tags=suwayomi,suwayomi-probe \
  --metadata=startup-script='#!/bin/bash
set -e
apt-get update && apt-get install -y docker.io
docker run -d --name suwayomi -p 4567:4567 ghcr.io/suwayomi/tachidesk:stable
'
```

- [ ] **Step 2: Ouvrir un tunnel IAP vers l'instance**

```bash
gcloud compute start-iap-tunnel suwayomi-probe 4567 \
  --local-host-port=localhost:4599 --zone=europe-west9-b --project=animetix
```

Laisser tourner dans un terminal. Suwayomi répond alors sur
`http://localhost:4599` **depuis l'IP GCP**, ce qui est le point de la sonde.

- [ ] **Step 3: Installer le dépôt Keiyoushi et les sources à tester**

Dans un second terminal :

```bash
curl -s -X POST http://localhost:4599/api/graphql \
  -H 'Content-Type: application/json' \
  -d '{"query":"mutation($u:String!){createExtensionRepo(input:{repo:{url:$u}}){repo{id}}}","variables":{"u":"https://raw.githubusercontent.com/keiyoushi/extensions/repo/index.min.json"}}'

curl -s -X POST http://localhost:4599/api/graphql \
  -H 'Content-Type: application/json' \
  -d '{"query":"mutation{fetchExtensions(input:{}){extensions{pkgName name lang}}}"}' > /tmp/exts.json
```

Puis installer les extensions réellement utilisées en local (au minimum
MangaDex et AnimeSama) via `updateExtension(input:{id:"<pkgName>", patch:{install:true}})`.

- [ ] **Step 4: Mesurer ce qui répond réellement**

Pour **chaque** source installée, exécuter les quatre appels et noter le
résultat : liste des sources, recherche, fiche, pages.

```bash
# 1. sources visibles
curl -s -X POST http://localhost:4599/api/graphql -H 'Content-Type: application/json' \
  -d '{"query":"{sources{nodes{id name lang}}}"}'

# 2. recherche / populaires sur une source (remplacer <SOURCE_ID>)
curl -s -X POST http://localhost:4599/api/graphql -H 'Content-Type: application/json' \
  -d '{"query":"mutation($s:LongString!){fetchSourceManga(input:{source:$s,type:POPULAR,page:1}){hasNextPage mangas{id title}}}","variables":{"s":"<SOURCE_ID>"}}'

# 3. fiche d'une œuvre (remplacer <MANGA_ID>)
curl -s -X POST http://localhost:4599/api/graphql -H 'Content-Type: application/json' \
  -d '{"query":"mutation($i:Int!){fetchManga(input:{id:$i}){manga{title description genre}}}","variables":{"i":<MANGA_ID>}}'

# 4. pages d'un chapitre (remplacer <CHAPTER_ID>)
curl -s -X POST http://localhost:4599/api/graphql -H 'Content-Type: application/json' \
  -d '{"query":"mutation($i:Int!){fetchChapterPages(input:{chapterId:$i}){pages}}","variables":{"i":<CHAPTER_ID>}}'
```

Un blocage Cloudflare se manifeste par une erreur GraphQL mentionnant un code
403, un défi Cloudflare, ou par un tableau vide là où le local renvoie des
résultats.

- [ ] **Step 5: Consigner les résultats**

Écrire `docs/plans/2026-08-25-suwayomi-phase0-findings.md` avec un tableau :

```markdown
| Source | pkgName | Sources | Recherche | Fiche | Pages | Verdict |
| --- | --- | --- | --- | --- | --- | --- |
| MangaDex | eu.kanade.tachiyomi.extension.all.mangadex | ✅ | ✅ | ✅ | ✅ | utilisable |
| AnimeSama | … | ✅ | ❌ 403 | — | — | bloqué |
```

Conclure explicitement par `GO` ou `NO-GO`, et lister les `pkgName` retenus.

- [ ] **Step 6: Détruire la VM de sonde**

```bash
gcloud compute instances delete suwayomi-probe --zone=europe-west9-b --project=animetix --quiet
gcloud compute firewall-rules delete suwayomi-probe-iap --project=animetix --quiet
```

- [ ] **Step 7: Commit**

```bash
git add docs/plans/2026-08-25-suwayomi-phase0-findings.md
git -c core.autocrlf=false commit -m "docs(suwayomi): ce que GCP atteint reellement, mesure avant de construire"
```

**Point d'arrêt : si le verdict est NO-GO, ne pas exécuter les tâches
suivantes. Remonter le résultat et attendre une décision.**

---

### Task 2: Port et adaptateurs de cycle de vie

**Files:**
- Create: `backend/core/ports/compute_lifecycle_port.py`
- Create: `backend/adapters/infrastructure/null_lifecycle_adapter.py`
- Create: `backend/adapters/infrastructure/gce_lifecycle_adapter.py`
- Modify: `backend/core/config.py:23-25`
- Modify: `.env.example:86-88`
- Test: `tests/adapters/test_compute_lifecycle.py`

**Interfaces:**
- Consumes: rien
- Produces:
  - `WakeState` (`str`, `Enum`) : `RUNNING="running"`, `STARTING="starting"`,
    `ASLEEP="asleep"`, `UNREACHABLE="unreachable"`
  - `ComputeLifecyclePort.peek() -> WakeState`
  - `ComputeLifecyclePort.ensure_awake() -> WakeState`
  - `machine_state(status: str) -> WakeState` (fonction pure du module port)
  - `NullLifecycleAdapter()` — sans argument
  - `GceLifecycleAdapter(client=None, now=None)`

- [ ] **Step 1: Écrire les tests qui échouent**

Créer `tests/adapters/test_compute_lifecycle.py` :

```python
"""Cycle de vie de la VM Suwayomi : traduction du statut Compute en état affichable.

Aucun appel réseau : le client Compute est un double injecté. L'API `discovery`
rend des dictionnaires, donc le double en rend aussi — un double qui rendrait
des objets ne prouverait rien sur le vrai client.
"""

import datetime as dt

import pytest
from adapters.infrastructure.gce_lifecycle_adapter import GceLifecycleAdapter
from adapters.infrastructure.null_lifecycle_adapter import NullLifecycleAdapter
from core.ports.compute_lifecycle_port import WakeState, machine_state

NOW = dt.datetime(2026, 8, 25, 12, 0, 0, tzinfo=dt.timezone.utc)


class FakeInstances:
    """Imite `service.instances()` de google-api-python-client.

    Chaque appel rend un objet portant `.execute()`, comme le vrai client.
    `start_calls` compte les démarrages : c'est ce que les tests d'autorisation
    inspectent pour prouver qu'un anonyme ne déclenche rien.
    """

    def __init__(self, describe=None, get_error=None, start_error=None):
        self._describe = describe or {}
        self._get_error = get_error
        self._start_error = start_error
        self.start_calls = []

    def get(self, **kwargs):
        return _Call(self._describe, self._get_error)

    def start(self, **kwargs):
        self.start_calls.append(kwargs)
        return _Call({"status": "RUNNING"}, self._start_error)


class _Call:
    def __init__(self, result, error):
        self._result = result
        self._error = error

    def execute(self):
        if self._error:
            raise self._error
        return self._result


class FakeService:
    def __init__(self, instances):
        self._instances = instances

    def instances(self):
        return self._instances


def adapter(instances, now=NOW):
    return GceLifecycleAdapter(client=FakeService(instances), now=lambda: now)


@pytest.mark.parametrize(
    "status,expected",
    [
        ("RUNNING", WakeState.RUNNING),
        ("TERMINATED", WakeState.ASLEEP),
        ("PROVISIONING", WakeState.STARTING),
        ("STAGING", WakeState.STARTING),
        # STOPPING rend STARTING volontairement : la machine redescend, un
        # `start` échouerait, mais le front doit patienter et repasser — au
        # prochain sondage elle sera TERMINATED et sera relancée.
        ("STOPPING", WakeState.STARTING),
        ("SUSPENDED", WakeState.STARTING),
        ("REPAIRING", WakeState.STARTING),
        ("", WakeState.UNREACHABLE),
        ("UNE_NOUVEAUTE_GOOGLE", WakeState.UNREACHABLE),
    ],
)
def test_machine_state_traduit_chaque_statut(status, expected):
    assert machine_state(status) is expected


def test_peek_ne_demarre_jamais_rien():
    """`peek` sert l'endpoint public : un effet de bord ici offrirait à
    n'importe quel visiteur le droit d'allumer une VM."""
    instances = FakeInstances({"status": "TERMINATED"})
    assert adapter(instances).peek() is WakeState.ASLEEP
    assert instances.start_calls == []


def test_ensure_awake_demarre_une_machine_eteinte():
    instances = FakeInstances({"status": "TERMINATED"})
    assert adapter(instances).ensure_awake() is WakeState.STARTING
    assert len(instances.start_calls) == 1


def test_ensure_awake_ne_redemarre_pas_une_machine_qui_monte():
    instances = FakeInstances({"status": "STAGING"})
    assert adapter(instances).ensure_awake() is WakeState.STARTING
    assert instances.start_calls == []


def test_machine_allumee_recemment_est_en_demarrage_pas_en_panne():
    """VM RUNNING mais Suwayomi muet : c'est la JVM qui monte. Annoncer une
    panne ici ferait abandonner le front pendant le démarrage normal."""
    instances = FakeInstances(
        {
            "status": "RUNNING",
            "lastStartTimestamp": "2026-08-25T11:59:00.000+00:00",  # 60 s
        }
    )
    assert adapter(instances).ensure_awake() is WakeState.STARTING


def test_machine_allumee_depuis_longtemps_et_muette_est_une_panne():
    """Au-delà de la fenêtre de démarrage, un silence est une vraie panne :
    laisser le front tourner indéfiniment masquerait l'incident."""
    instances = FakeInstances(
        {
            "status": "RUNNING",
            "lastStartTimestamp": "2026-08-25T10:00:00.000+00:00",  # 2 h
        }
    )
    assert adapter(instances).ensure_awake() is WakeState.UNREACHABLE


def test_horodatage_absent_laisse_sa_chance_au_demarrage():
    instances = FakeInstances({"status": "RUNNING"})
    assert adapter(instances).ensure_awake() is WakeState.STARTING


def test_api_illisible_rend_unreachable_sans_lever():
    """Une panne d'API Compute ne doit pas transformer un 503 explicite en 500."""
    instances = FakeInstances(get_error=RuntimeError("permission denied"))
    assert adapter(instances).peek() is WakeState.UNREACHABLE
    assert adapter(instances).ensure_awake() is WakeState.UNREACHABLE


def test_null_adapter_ne_pretend_jamais_qu_une_machine_demarre():
    """En local il n'y a aucune machine à réveiller. Rendre STARTING ferait
    tourner la reprise du front sur un serveur que personne n'allumera."""
    null = NullLifecycleAdapter()
    assert null.peek() is WakeState.UNREACHABLE
    assert null.ensure_awake() is WakeState.UNREACHABLE
```

- [ ] **Step 2: Lancer les tests pour vérifier qu'ils échouent**

Run: `pytest tests/adapters/test_compute_lifecycle.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'core.ports.compute_lifecycle_port'`

- [ ] **Step 3: Écrire le port**

Créer `backend/core/ports/compute_lifecycle_port.py` :

```python
"""Cycle de vie de la machine qui héberge Suwayomi.

Ce port ignore tout de Suwayomi, et l'adaptateur Suwayomi ignore tout de GCE :
c'est la couche vue qui les rapproche. Les garder séparés permet de tester la
traduction des statuts sans rien savoir du manga, et inversement.
"""

from abc import ABC, abstractmethod
from enum import Enum


class WakeState(str, Enum):
    """État tel que le front doit l'afficher.

    Hérite de `str` pour être sérialisable tel quel par DRF.
    """

    RUNNING = "running"
    STARTING = "starting"
    ASLEEP = "asleep"
    UNREACHABLE = "unreachable"


# `STOPPING` est rangé ici à dessein : la machine redescend et un `start`
# échouerait, mais l'attitude correcte du client est d'attendre et de repasser.
# Au sondage suivant elle sera `TERMINATED`, donc réveillable.
_STARTING_STATUSES = frozenset(
    {"PROVISIONING", "STAGING", "STOPPING", "SUSPENDING", "SUSPENDED", "REPAIRING"}
)


def machine_state(status: str) -> WakeState:
    """Statut Compute → état exposé. Fonction pure : la table de test EST la spec.

    Tout statut inconnu (Google en ajoute) rend `UNREACHABLE` plutôt que de
    lever : un statut nouveau ne doit pas transformer un 503 en 500.
    """
    if status == "RUNNING":
        return WakeState.RUNNING
    if status == "TERMINATED":
        return WakeState.ASLEEP
    if status in _STARTING_STATUSES:
        return WakeState.STARTING
    return WakeState.UNREACHABLE


class ComputeLifecyclePort(ABC):
    @abstractmethod
    def peek(self) -> WakeState:
        """État courant, SANS effet de bord. Ne démarre jamais rien."""

    @abstractmethod
    def ensure_awake(self) -> WakeState:
        """Démarre la machine si elle est éteinte.

        Appelée uniquement quand Suwayomi n'a PAS répondu. Ne bloque jamais sur
        l'opération de démarrage : elle dure une minute, la requête HTTP non.
        """
```

- [ ] **Step 4: Écrire l'adaptateur nul**

Créer `backend/adapters/infrastructure/null_lifecycle_adapter.py` :

```python
"""Défaut : il n'y a aucune machine à piloter (développement local, CI).

Rend `UNREACHABLE` dans les deux cas, jamais `ASLEEP` ni `STARTING`. En local,
un Suwayomi muet est un Suwayomi qu'il faut lancer à la main : annoncer une
machine « en veille » ou « en démarrage » ferait tourner la reprise du front
sur un serveur que personne ne va allumer.
"""

from core.ports.compute_lifecycle_port import ComputeLifecyclePort, WakeState


class NullLifecycleAdapter(ComputeLifecyclePort):
    def peek(self) -> WakeState:
        return WakeState.UNREACHABLE

    def ensure_awake(self) -> WakeState:
        return WakeState.UNREACHABLE
```

- [ ] **Step 5: Écrire l'adaptateur GCE**

Créer `backend/adapters/infrastructure/gce_lifecycle_adapter.py` :

```python
"""Pilotage de la VM Suwayomi via l'API Compute.

Utilise `google-api-python-client`, déjà présent dans `requirements-web.txt` :
aucune dépendance n'est ajoutée. L'API `discovery` rend des dictionnaires
bruts, ce qui rend le doublage trivial dans les tests.
"""

import datetime as dt
import logging
from typing import Any, Callable, Dict, Optional

from core.config import settings
from core.ports.compute_lifecycle_port import (
    ComputeLifecyclePort,
    WakeState,
    machine_state,
)

logger = logging.getLogger("animetix.suwayomi.lifecycle")


class GceLifecycleAdapter(ComputeLifecyclePort):
    def __init__(
        self,
        client: Any = None,
        now: Optional[Callable[[], dt.datetime]] = None,
    ) -> None:
        self._client = client
        self._now = now or (lambda: dt.datetime.now(dt.timezone.utc))

    def _service(self) -> Any:
        if self._client is None:
            from googleapiclient import discovery

            # `cache_discovery=False` : le cache sur disque de la découverte
            # écrit dans un répertoire qui n'existe pas sur Cloud Run et
            # produit un avertissement à chaque appel.
            self._client = discovery.build("compute", "v1", cache_discovery=False)
        return self._client

    def _target(self) -> Dict[str, str]:
        return {
            "project": settings.SUWAYOMI_GCE_PROJECT or "",
            "zone": settings.SUWAYOMI_GCE_ZONE or "",
            "instance": settings.SUWAYOMI_GCE_INSTANCE or "",
        }

    def _describe(self) -> Optional[Dict[str, Any]]:
        try:
            return self._service().instances().get(**self._target()).execute()
        except Exception as exc:
            # Droits manquants, instance supprimée, API en panne : aucun de ces
            # cas ne doit transformer un 503 explicite en 500.
            logger.warning("statut GCE illisible: %s", exc, exc_info=True)
            return None

    def peek(self) -> WakeState:
        instance = self._describe()
        if instance is None:
            return WakeState.UNREACHABLE
        return machine_state(instance.get("status") or "")

    def ensure_awake(self) -> WakeState:
        instance = self._describe()
        if instance is None:
            return WakeState.UNREACHABLE

        state = machine_state(instance.get("status") or "")
        if state is WakeState.ASLEEP:
            return WakeState.STARTING if self._start() else WakeState.UNREACHABLE
        if state is WakeState.STARTING:
            return WakeState.STARTING
        if state is WakeState.RUNNING:
            # La machine est debout mais Suwayomi ne répond pas : la JVM monte
            # encore, ou c'est une panne. La fenêtre de démarrage tranche.
            return (
                WakeState.STARTING
                if self._within_boot_grace(instance)
                else WakeState.UNREACHABLE
            )
        return WakeState.UNREACHABLE

    def _start(self) -> bool:
        try:
            self._service().instances().start(**self._target()).execute()
            return True
        except Exception as exc:
            # Course entre instances Cloud Run : un `start` concurrent échoue.
            # On répond quand même STARTING — si c'était en réalité un refus de
            # droits, le sondage suivant reverra TERMINATED, et le plafond de
            # reprises du front finira par afficher l'échec. Pas de verrou : un
            # verrou périmé bloquerait tous les réveils suivants.
            logger.warning("start GCE refusé: %s", exc, exc_info=True)
            return True

    def _within_boot_grace(self, instance: Dict[str, Any]) -> bool:
        raw = instance.get("lastStartTimestamp")
        if not raw:
            # Horodatage absent : on laisse sa chance au démarrage plutôt que
            # d'annoncer une panne sur une machine qui vient de se lever.
            return True
        try:
            started = dt.datetime.fromisoformat(raw)
        except ValueError:
            logger.warning("lastStartTimestamp illisible: %r", raw)
            return True
        age = (self._now() - started).total_seconds()
        return age < settings.SUWAYOMI_BOOT_GRACE_SECONDS
```

- [ ] **Step 6: Ajouter les clés de configuration**

Dans `backend/core/config.py`, remplacer les lignes 23-25 par :

```python
    # Tachidesk/Suwayomi
    SUWAYOMI_URL: str = "http://127.0.0.1:4567"
    SUWAYOMI_PASSWORD: Optional[str] = None
    # `null` : aucune machine à piloter (défaut local et CI). `gce` : la VM est
    # réveillée à la demande via l'API Compute.
    SUWAYOMI_LIFECYCLE: str = "null"
    SUWAYOMI_GCE_PROJECT: Optional[str] = None
    SUWAYOMI_GCE_ZONE: Optional[str] = None
    SUWAYOMI_GCE_INSTANCE: Optional[str] = None
    # Fenêtre pendant laquelle une machine RUNNING mais muette est considérée
    # comme en train de démarrer plutôt qu'en panne.
    SUWAYOMI_BOOT_GRACE_SECONDS: int = 180
    SUWAYOMI_RETRY_AFTER_SECONDS: int = 15
    SUWAYOMI_IMAGE_CACHE_SECONDS: int = 604800
```

Dans `.env.example`, remplacer les lignes 86-88 par :

```bash
# --- Tachidesk/Suwayomi ---
SUWAYOMI_URL=http://127.0.0.1:4567
SUWAYOMI_PASSWORD=
# Laisser `null` en local : il n'y a aucune VM à réveiller.
# En production : gce
SUWAYOMI_LIFECYCLE=null
SUWAYOMI_GCE_PROJECT=
SUWAYOMI_GCE_ZONE=
SUWAYOMI_GCE_INSTANCE=
SUWAYOMI_BOOT_GRACE_SECONDS=180
SUWAYOMI_RETRY_AFTER_SECONDS=15
SUWAYOMI_IMAGE_CACHE_SECONDS=604800
```

- [ ] **Step 7: Lancer les tests pour vérifier qu'ils passent**

Run: `pytest tests/adapters/test_compute_lifecycle.py -v`
Expected: PASS (12 tests)

- [ ] **Step 8: Formater et vérifier les types**

```bash
.venv-tools/Scripts/black backend/core/ports/compute_lifecycle_port.py backend/adapters/infrastructure/null_lifecycle_adapter.py backend/adapters/infrastructure/gce_lifecycle_adapter.py backend/core/config.py tests/adapters/test_compute_lifecycle.py
.venv-tools/Scripts/mypy backend/adapters/infrastructure/gce_lifecycle_adapter.py
```

- [ ] **Step 9: Commit**

```bash
git add backend/core/ports/compute_lifecycle_port.py backend/adapters/infrastructure/null_lifecycle_adapter.py backend/adapters/infrastructure/gce_lifecycle_adapter.py backend/core/config.py .env.example tests/adapters/test_compute_lifecycle.py
git -c core.autocrlf=false commit -m "feat(suwayomi): traduire le statut d une VM en etat affichable, sans dependance nouvelle"
```

---

### Task 3: Câblage DI et réponse 503 enrichie

**Files:**
- Modify: `backend/api/animetix/containers/persistence.py:55-57`
- Modify: `backend/api/animetix/api/core/suwayomi.py:24-36`
- Modify: `backend/api/animetix/api/core/suwayomi.py` (17 sites d'appel)
- Modify: `backend/api/animetix/api/core/suwayomi_downloads.py` (sites d'appel)
- Modify: `backend/api/animetix/api/core/manga/chapters.py` (sites d'appel)
- Test: `tests/api/test_suwayomi_wake.py`

**Interfaces:**
- Consumes: `WakeState`, `ComputeLifecyclePort`, `NullLifecycleAdapter`,
  `GceLifecycleAdapter` (Task 2)
- Produces:
  - `Container.persistence.suwayomi_lifecycle` — fournisseur Singleton
  - `suwayomi_unreachable_response(request=None) -> Response`
  - `resolve_wake_state(request) -> WakeState` (importée par Task 4)

- [ ] **Step 1: Écrire les tests qui échouent**

Créer `tests/api/test_suwayomi_wake.py` :

```python
"""Réveil de la VM Suwayomi depuis les vues.

Ces tests surchargent UNIQUEMENT le fournisseur `suwayomi_lifecycle`, jamais le
conteneur entier : un `MagicMock()` posé sur un conteneur répond à n'importe
quel nom de méthode et laisserait passer une erreur de câblage.
"""

import pytest
from animetix.containers import Container
from core.ports.compute_lifecycle_port import ComputeLifecyclePort, WakeState
from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APIClient

from adapters.persistence.suwayomi_adapter import SuwayomiUnavailableError


class SpyLifecycle(ComputeLifecyclePort):
    """Compte les réveils. `ensure_awake_calls` est ce qui prouve qu'un visiteur
    anonyme ne déclenche AUCUN démarrage — l'assertion centrale de ce fichier."""

    def __init__(self, state=WakeState.ASLEEP):
        self.state = state
        self.peek_calls = 0
        self.ensure_awake_calls = 0

    def peek(self):
        self.peek_calls += 1
        return self.state

    def ensure_awake(self):
        self.ensure_awake_calls += 1
        return WakeState.STARTING


@pytest.fixture
def lifecycle():
    spy = SpyLifecycle()
    Container.persistence.suwayomi_lifecycle.override(spy)
    yield spy
    Container.persistence.suwayomi_lifecycle.reset_override()
    Container.persistence.suwayomi_lifecycle.reset()


@pytest.fixture
def dead_adapter(monkeypatch):
    """Suwayomi injoignable : c'est la condition qui déclenche tout le chemin."""
    from unittest.mock import MagicMock

    fake = MagicMock()
    fake.get_sources.side_effect = SuwayomiUnavailableError("connection refused")
    Container.persistence.suwayomi_adapter.override(fake)
    yield fake
    Container.persistence.suwayomi_adapter.reset_override()
    Container.persistence.suwayomi_adapter.reset()


@pytest.fixture
def staff_client(db):
    user = get_user_model().objects.create_user(
        username="proprio", password="x", is_staff=True
    )
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.mark.django_db
def test_un_anonyme_ne_reveille_jamais_la_machine(lifecycle, dead_adapter):
    """Un visiteur anonyme qui peut allumer une VM, c'est un levier de coût
    offert à n'importe qui. Ce test rougit si quelqu'un « simplifie » en
    appelant ensure_awake sans regarder l'utilisateur."""
    res = APIClient().get(reverse("api_suwayomi_sources"))

    assert res.status_code == 503
    assert lifecycle.ensure_awake_calls == 0
    assert res.json()["state"] == "asleep"


@pytest.mark.django_db
def test_un_compte_connecte_reveille_la_machine(lifecycle, dead_adapter, staff_client):
    res = staff_client.get(reverse("api_suwayomi_sources"))

    assert res.status_code == 503
    assert lifecycle.ensure_awake_calls == 1
    assert res.json()["state"] == "starting"


@pytest.mark.django_db
def test_l_etat_starting_porte_un_retry_after(lifecycle, dead_adapter, staff_client):
    """Sans cet en-tête le client ne sait pas quand repasser, et soit il
    martèle, soit il abandonne."""
    res = staff_client.get(reverse("api_suwayomi_sources"))

    assert res["Retry-After"] == "15"


@pytest.mark.django_db
def test_une_machine_debout_mais_muette_est_une_panne_pour_un_anonyme(
    lifecycle, dead_adapter
):
    """`peek` rend RUNNING : la machine tourne, donc son silence n'est pas une
    veille. Annoncer `asleep` inviterait à se connecter pour rien."""
    lifecycle.state = WakeState.RUNNING

    res = APIClient().get(reverse("api_suwayomi_sources"))

    assert res.json()["state"] == "unreachable"
    assert "Retry-After" not in res


@pytest.mark.django_db
def test_la_forme_historique_du_503_est_preservee(lifecycle, dead_adapter):
    """Les clients existants ne lisent que `error` et `message`. Casser cette
    forme casserait le front déployé avant que le nouveau ne soit livré."""
    res = APIClient().get(reverse("api_suwayomi_sources"))
    body = res.json()

    assert body["error"] == "suwayomi_unreachable"
    assert isinstance(body["message"], str) and body["message"]
```

- [ ] **Step 2: Lancer les tests pour vérifier qu'ils échouent**

Run: `pytest tests/api/test_suwayomi_wake.py -v`
Expected: FAIL — `AttributeError: 'PersistenceContainer' has no attribute 'suwayomi_lifecycle'`

- [ ] **Step 3: Déclarer le fournisseur**

Dans `backend/api/animetix/containers/persistence.py`, juste après le bloc
`suwayomi_adapter` (lignes 55-57), ajouter :

```python
    # Le choix de l'implémentation se fait ici et nulle part ailleurs : les
    # vues ne connaissent que le port. `null` est le défaut, donc un
    # environnement non configuré se comporte exactement comme avant.
    suwayomi_lifecycle = providers.Singleton(
        providers.Selector(
            lambda: getattr(settings, "SUWAYOMI_LIFECYCLE", "null"),
            null=LazyClass(
                "adapters.infrastructure.null_lifecycle_adapter",
                "NullLifecycleAdapter",
            ),
            gce=LazyClass(
                "adapters.infrastructure.gce_lifecycle_adapter",
                "GceLifecycleAdapter",
            ),
        )
    )
```

Si `django.conf.settings` n'expose pas `SUWAYOMI_LIFECYCLE`, ajouter dans
`backend/api/animetix_project/settings.py`, à côté des autres reprises de
`core.config` :

```python
SUWAYOMI_LIFECYCLE = os.getenv("SUWAYOMI_LIFECYCLE", "null")
```

- [ ] **Step 4: Enrichir la réponse 503**

Dans `backend/api/animetix/api/core/suwayomi.py`, remplacer le bloc des lignes
24-36 par :

```python
SUWAYOMI_UNREACHABLE_MSG = (
    "Serveur Suwayomi injoignable. Démarre Suwayomi-Server sur "
    "http://127.0.0.1:4567 (valeur de SUWAYOMI_URL), puis réessaie."
)

# Trois états, trois messages. Le message de développement cite `127.0.0.1` :
# le servir en production dirait au visiteur d'aller démarrer un serveur sur
# SA machine, ce qui n'a aucun sens et divulgue la configuration.
_WAKE_MESSAGES = {
    WakeState.STARTING: (
        "Le serveur manga démarre, environ une minute. La page se recharge "
        "toute seule."
    ),
    WakeState.ASLEEP: (
        "Le serveur manga est en veille. Connecte-toi pour le démarrer."
    ),
}


def _unreachable_message() -> str:
    from django.conf import settings as django_settings

    if django_settings.DEBUG:
        return SUWAYOMI_UNREACHABLE_MSG
    return "Le serveur manga est indisponible. Réessaie dans quelques minutes."


def _lifecycle():
    return Container.persistence.suwayomi_lifecycle()


def resolve_wake_state(request) -> WakeState:
    """État à annoncer, et éventuel réveil.

    Le réveil à froid exige un compte authentifié : un anonyme capable
    d'allumer une VM offrirait à n'importe qui un levier sur la facture.
    """
    lifecycle = _lifecycle()
    user = getattr(request, "user", None)
    if user is not None and user.is_authenticated:
        return lifecycle.ensure_awake()

    state = lifecycle.peek()
    # Machine debout et pourtant muette : c'est une panne, pas une veille.
    # Répondre `asleep` inviterait le visiteur à se connecter pour rien.
    if state is WakeState.RUNNING:
        return WakeState.UNREACHABLE
    return state


def suwayomi_unreachable_response(request=None):
    """503 explicite, enrichi de l'état du service.

    La forme historique (`error`, `message`) est conservée telle quelle : le
    front déployé ne lit que ces deux clés, et il doit continuer de marcher
    pendant le déploiement.
    """
    state = resolve_wake_state(request) if request is not None else WakeState.UNREACHABLE
    payload = {
        "error": "suwayomi_unreachable",
        "state": state.value,
        "message": _WAKE_MESSAGES.get(state, _unreachable_message()),
    }
    response = Response(payload, status=status.HTTP_503_SERVICE_UNAVAILABLE)
    if state is WakeState.STARTING:
        response["Retry-After"] = str(settings.SUWAYOMI_RETRY_AFTER_SECONDS)
    return response
```

Ajouter en tête de fichier, à côté des imports existants :

```python
from core.config import settings
from core.ports.compute_lifecycle_port import WakeState
```

- [ ] **Step 5: Passer `request` aux 17 sites d'appel**

```bash
grep -rn "suwayomi_unreachable_response()" backend/api/animetix/api/core/
```

Remplacer chaque occurrence par `suwayomi_unreachable_response(request)` dans
les trois fichiers : `suwayomi.py`, `suwayomi_downloads.py`,
`manga/chapters.py`. Dans les vues fondées sur `APIView`, `request` est le
paramètre de la méthode ; dans les fonctions-vues, c'est le premier argument.
Vérifier qu'aucun site restant n'appelle sans argument :

```bash
grep -rn "suwayomi_unreachable_response()" backend/ && echo "SITES RESTANTS" || echo "ok"
```

- [ ] **Step 6: Lancer les tests pour vérifier qu'ils passent**

Run: `pytest tests/api/test_suwayomi_wake.py -v`
Expected: PASS (5 tests)

- [ ] **Step 7: Vérifier qu'aucune régression n'est introduite**

Run: `pytest tests/api/test_suwayomi_downloads.py tests/api/test_suwayomi_api.py tests/api/test_core_coverage.py -v`
Expected: PASS — les assertions existantes sur `error == "suwayomi_unreachable"`
tiennent toujours.

- [ ] **Step 8: Commit**

```bash
.venv-tools/Scripts/black backend/api/animetix/api/core/suwayomi.py backend/api/animetix/api/core/suwayomi_downloads.py backend/api/animetix/api/core/manga/chapters.py backend/api/animetix/containers/persistence.py tests/api/test_suwayomi_wake.py
git add backend/api/animetix/ tests/api/test_suwayomi_wake.py
git -c core.autocrlf=false commit -m "feat(suwayomi): le 503 dit maintenant si la machine dort, demarre, ou est en panne"
```

---

### Task 4: Endpoint d'état `/status/`

**Files:**
- Create: `backend/api/animetix/api/core/suwayomi_status.py`
- Modify: `backend/api/animetix/api/core/__init__.py`
- Modify: `backend/api/animetix/urls/domains/manga_urls.py`
- Modify: `schema.yaml` (régénéré)
- Test: `tests/api/test_suwayomi_status.py`

**Interfaces:**
- Consumes: `_lifecycle()` (Task 3, module `suwayomi.py`), `WakeState` (Task 2),
  `settings.SUWAYOMI_RETRY_AFTER_SECONDS` (Task 2)
- Produces: route nommée `api_suwayomi_status` à
  `/api/v1/explore/suwayomi/status/`, réponse
  `{"state": str, "retry_after": int}`

- [ ] **Step 1: Écrire les tests qui échouent**

Créer `tests/api/test_suwayomi_status.py` :

```python
"""Endpoint d'état du service Suwayomi.

Le lecteur en a besoin : les pages arrivent par des balises <img> vers le
proxy, et une <img> ne peut pas lire un corps JSON. Sans cet endpoint, le
lecteur ne peut pas distinguer « ça démarre » de « c'est cassé ».
"""

import pytest
from animetix.containers import Container
from core.ports.compute_lifecycle_port import ComputeLifecyclePort, WakeState
from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APIClient


class SpyLifecycle(ComputeLifecyclePort):
    def __init__(self, state=WakeState.ASLEEP):
        self.state = state
        self.ensure_awake_calls = 0

    def peek(self):
        return self.state

    def ensure_awake(self):
        self.ensure_awake_calls += 1
        return WakeState.STARTING


@pytest.fixture
def lifecycle():
    spy = SpyLifecycle()
    Container.persistence.suwayomi_lifecycle.override(spy)
    yield spy
    Container.persistence.suwayomi_lifecycle.reset_override()
    Container.persistence.suwayomi_lifecycle.reset()


@pytest.fixture
def auth_client(db):
    user = get_user_model().objects.create_user(username="lecteur", password="x")
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.mark.django_db
def test_get_rend_l_etat_sans_rien_demarrer(lifecycle):
    """Consulter l'état est public ET sans effet de bord. Si un GET réveillait
    la machine, n'importe quel robot d'indexation la rallumerait en boucle."""
    res = APIClient().get(reverse("api_suwayomi_status"))

    assert res.status_code == 200
    assert res.json()["state"] == "asleep"
    assert lifecycle.ensure_awake_calls == 0


@pytest.mark.django_db
def test_get_rend_running_quand_la_machine_tourne(lifecycle):
    lifecycle.state = WakeState.RUNNING

    res = APIClient().get(reverse("api_suwayomi_status"))

    assert res.json()["state"] == "running"


@pytest.mark.django_db
def test_post_reveille_pour_un_compte_connecte(lifecycle, auth_client):
    res = auth_client.post(reverse("api_suwayomi_status"))

    assert res.status_code == 200
    assert res.json()["state"] == "starting"
    assert lifecycle.ensure_awake_calls == 1


@pytest.mark.django_db
def test_post_est_refuse_a_un_anonyme(lifecycle):
    """C'est le bouton « réveiller » : le laisser public rendrait inutile la
    restriction posée sur le chemin d'erreur."""
    res = APIClient().post(reverse("api_suwayomi_status"))

    assert res.status_code in (401, 403)
    assert lifecycle.ensure_awake_calls == 0


@pytest.mark.django_db
def test_retry_after_est_expose_dans_le_corps(lifecycle):
    """Le front lit `retry_after` du corps pour cadencer sa reprise ; le mettre
    seulement en en-tête obligerait à lire les en-têtes d'un 200."""
    res = APIClient().get(reverse("api_suwayomi_status"))

    assert res.json()["retry_after"] == 15
```

- [ ] **Step 2: Lancer les tests pour vérifier qu'ils échouent**

Run: `pytest tests/api/test_suwayomi_status.py -v`
Expected: FAIL — `NoReverseMatch: Reverse for 'api_suwayomi_status' not found`

- [ ] **Step 3: Écrire la vue**

Créer `backend/api/animetix/api/core/suwayomi_status.py` :

```python
"""État du service Suwayomi, pour que le front puisse l'afficher sans deviner.

Séparé de `suwayomi.py`, qui approche déjà les 700 lignes et n'a aucune raison
d'accueillir une vue qui ne parle pas à l'adaptateur Suwayomi.
"""

from core.config import settings
from core.ports.compute_lifecycle_port import WakeState
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from .suwayomi import _lifecycle


class SuwayomiStatusView(APIView):
    """GET : état, sans effet de bord. POST : réveil, pour un compte connecté.

    Les deux verbes ne portent pas la même permission — d'où
    `get_permissions` plutôt qu'un `permission_classes` unique.
    """

    def get_permissions(self):
        if self.request.method == "POST":
            return [permissions.IsAuthenticated()]
        return [permissions.AllowAny()]

    def _payload(self, state: WakeState) -> dict:
        return {
            "state": state.value,
            "retry_after": settings.SUWAYOMI_RETRY_AFTER_SECONDS,
        }

    def get(self, request):
        # `peek` et non `ensure_awake` : un GET public qui allume une machine
        # serait rallumé en boucle par n'importe quel robot.
        return Response(self._payload(_lifecycle().peek()))

    def post(self, request):
        return Response(self._payload(_lifecycle().ensure_awake()))
```

- [ ] **Step 4: Exporter la vue et déclarer la route**

Dans `backend/api/animetix/api/core/__init__.py`, à côté des autres exports
Suwayomi :

```python
from .suwayomi_status import SuwayomiStatusView  # noqa: F401
```

Dans `backend/api/animetix/urls/domains/manga_urls.py`, après le bloc
`explore/suwayomi/sources/` :

```python
    path(
        "explore/suwayomi/status/",
        api_views.SuwayomiStatusView.as_view(),
        name="api_suwayomi_status",
    ),
```

- [ ] **Step 5: Lancer les tests pour vérifier qu'ils passent**

Run: `pytest tests/api/test_suwayomi_status.py -v`
Expected: PASS (5 tests)

- [ ] **Step 6: Régénérer le schéma OpenAPI**

```bash
python scripts/sync_api.py
git diff --stat schema.yaml
```

Ne **jamais** régénérer autrement : `sync_api.py` force SQLite, et un schéma
produit sur Postgres porte des bornes int32 au lieu des int64 attendus par la
CI, ce qui fait échouer le garde de fraîcheur à chaque exécution.

- [ ] **Step 7: Commit**

```bash
.venv-tools/Scripts/black backend/api/animetix/api/core/suwayomi_status.py tests/api/test_suwayomi_status.py
git add backend/api/animetix/ tests/api/test_suwayomi_status.py schema.yaml
git -c core.autocrlf=false commit -m "feat(suwayomi): le lecteur ne peut pas lire un JSON dans une balise img, d ou cet endpoint d etat"
```

---

### Task 5: Resserrer les permissions d'écriture

**Files:**
- Modify: `backend/api/animetix/api/core/suwayomi_downloads.py:74,173`
- Modify: `backend/api/animetix/api/core/suwayomi.py:463`
- Test: `tests/api/test_suwayomi_permissions.py`
- Modify: `tests/api/test_suwayomi_downloads.py` (fixture `auth_client`)

**Interfaces:**
- Consumes: rien
- Produces: rien (changement de comportement uniquement)

- [ ] **Step 1: Écrire les tests qui échouent**

Créer `tests/api/test_suwayomi_permissions.py` :

```python
"""Écriture réservée au propriétaire.

Suwayomi est MONO-utilisateur : une file de téléchargement, un jeu
d'extensions, pour tout le site. En ligne, laisser ces routes ouvertes signifie
qu'un visiteur remplit la file de tout le monde, ou désinstalle une extension
pour tout le monde. La régression correspondante est totalement silencieuse —
d'où ce fichier.
"""

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APIClient

WRITE_ROUTES = [
    ("api_suwayomi_downloads", {"media_id": 1, "chapter_numbers": [1]}),
    ("api_suwayomi_downloads_stop", {}),
    ("api_suwayomi_extensions_action", {"ids": ["x"], "action": "install"}),
]


@pytest.fixture
def plain_user(db):
    return get_user_model().objects.create_user(username="visiteur", password="x")


@pytest.fixture
def staff_user(db):
    return get_user_model().objects.create_user(
        username="proprio", password="x", is_staff=True
    )


@pytest.mark.django_db
@pytest.mark.parametrize("route,payload", WRITE_ROUTES)
def test_un_anonyme_ne_peut_pas_ecrire(route, payload):
    res = APIClient().post(reverse(route), payload, format="json")
    assert res.status_code in (401, 403)


@pytest.mark.django_db
@pytest.mark.parametrize("route,payload", WRITE_ROUTES)
def test_un_compte_ordinaire_ne_peut_pas_ecrire(route, payload, plain_user):
    """Être connecté ne suffit pas : l'état modifié est celui du serveur, pas
    celui de l'utilisateur."""
    client = APIClient()
    client.force_authenticate(user=plain_user)

    res = client.post(reverse(route), payload, format="json")

    assert res.status_code == 403


@pytest.mark.django_db
@pytest.mark.parametrize("route,payload", WRITE_ROUTES)
def test_le_staff_passe_la_barriere_de_permission(route, payload, staff_user):
    """On n'affirme pas un 200 : sans Suwayomi joignable la vue rend 503. Ce
    qui compte est que la permission ne soit PAS la cause du refus."""
    client = APIClient()
    client.force_authenticate(user=staff_user)

    res = client.post(reverse(route), payload, format="json")

    assert res.status_code not in (401, 403)


@pytest.mark.django_db
def test_la_lecture_reste_publique():
    """La décision produit est « lecture pour tous » : ce test rougit si un
    resserrement zélé emporte aussi les routes de lecture."""
    for route in ("api_suwayomi_sources", "api_suwayomi_downloads"):
        res = APIClient().get(reverse(route))
        assert res.status_code not in (401, 403), route
```

- [ ] **Step 2: Lancer les tests pour vérifier qu'ils échouent**

Run: `pytest tests/api/test_suwayomi_permissions.py -v`
Expected: FAIL — `test_un_compte_ordinaire_ne_peut_pas_ecrire` et
`test_un_anonyme_ne_peut_pas_ecrire` échouent (les routes acceptent tout).

- [ ] **Step 3: Resserrer les trois vues**

Dans `backend/api/animetix/api/core/suwayomi_downloads.py`, ligne 74
(`SuwayomiDownloadsView`), remplacer :

```python
    permission_classes = [permissions.AllowAny]
```

par :

```python
    # Lecture publique, écriture réservée : Suwayomi est mono-utilisateur, donc
    # empiler des téléchargements modifie l'état de TOUT le site. Le GET reste
    # ouvert (l'état de la file ne divulgue rien).
    def get_permissions(self):
        if self.request.method == "POST":
            return [permissions.IsAdminUser()]
        return [permissions.AllowAny()]
```

Ligne 173 (`SuwayomiDownloadsStopView`), remplacer :

```python
    permission_classes = [permissions.AllowAny]
```

par :

```python
    # Arrêter le téléchargeur arrête celui de tout le monde.
    permission_classes = [permissions.IsAdminUser]
```

Dans `backend/api/animetix/api/core/suwayomi.py`, ligne 463
(`SuwayomiExtensionsActionView`), remplacer :

```python
    permission_classes = [permissions.IsAuthenticated]
```

par :

```python
    # Installer ou désinstaller une extension modifie le serveur partagé :
    # `IsAuthenticated` laisserait n'importe quel compte le faire pour tous.
    permission_classes = [permissions.IsAdminUser]
```

- [ ] **Step 4: Ajuster la fixture des tests existants**

Dans `tests/api/test_suwayomi_downloads.py`, la fixture `auth_client`
(lignes 159-164) crée un utilisateur ordinaire qui n'a désormais plus le droit
de poster. La rendre staff :

```python
@pytest.fixture
def auth_client(db):
    # `is_staff` : depuis le passage en ligne, l'écriture sur la file est
    # réservée au propriétaire (cf. tests/api/test_suwayomi_permissions.py).
    user = get_user_model().objects.create_user(
        username="lecteur", password="x", is_staff=True
    )
    client = APIClient()
    client.force_authenticate(user=user)
    return client
```

- [ ] **Step 5: Lancer les tests pour vérifier qu'ils passent**

Run: `pytest tests/api/test_suwayomi_permissions.py tests/api/test_suwayomi_downloads.py -v`
Expected: PASS

- [ ] **Step 6: Vérifier l'ensemble des tests Suwayomi**

Run: `pytest tests/api/ tests/adapters/ -k suwayomi -v`
Expected: PASS

- [ ] **Step 7: Commit**

```bash
.venv-tools/Scripts/black backend/api/animetix/api/core/suwayomi.py backend/api/animetix/api/core/suwayomi_downloads.py tests/api/test_suwayomi_permissions.py tests/api/test_suwayomi_downloads.py
git add backend/api/animetix/ tests/api/
git -c core.autocrlf=false commit -m "fix(suwayomi): un anonyme pouvait remplir et arreter la file de telechargement de tout le site"
```

---

### Task 6: Mise en cache des pages de manga

**Files:**
- Modify: `backend/api/animetix/api/core/suwayomi.py:80-81`
- Test: `tests/api/test_suwayomi_image_proxy.py`

**Interfaces:**
- Consumes: `settings.SUWAYOMI_IMAGE_CACHE_SECONDS` (Task 2)
- Produces: rien

- [ ] **Step 1: Écrire le test qui échoue**

Créer `tests/api/test_suwayomi_image_proxy.py` :

```python
"""Cache des pages de manga.

Sans en-tête de cache, chaque relecture d'un chapitre refait transiter une
vingtaine d'images par Cloud Run : de l'egress facturé, et surtout des requêtes
qui réveillent ou maintiennent éveillée la VM. Une page de manga est immuable :
c'est ce qui décide si le modèle de réveil à la demande coûte trois dollars par
mois ou quinze.
"""

import base64
from unittest.mock import MagicMock, patch

import pytest
from django.urls import reverse
from rest_framework.test import APIClient


@pytest.mark.django_db
def test_les_pages_sont_mises_en_cache():
    encoded = base64.b64encode(b"/api/v1/manga/1/chapter/1/page/0").decode()
    fake = MagicMock()
    fake.status_code = 200
    fake.content = b"\xff\xd8\xff"  # entête JPEG
    fake.headers = {"Content-Type": "image/jpeg"}

    with patch(
        "animetix.api.core.suwayomi.safe_http_request", return_value=fake
    ):
        res = APIClient().get(
            reverse("api_suwayomi_image_proxy"), {"page_url": encoded}
        )

    assert res.status_code == 200
    assert "max-age=604800" in res["Cache-Control"]
    assert "public" in res["Cache-Control"]


@pytest.mark.django_db
def test_une_erreur_amont_n_est_jamais_mise_en_cache():
    """Mettre un 404 en cache une semaine graverait une page manquante pour
    tous les lecteurs, y compris après correction côté source."""
    encoded = base64.b64encode(b"/api/v1/manga/1/chapter/1/page/0").decode()
    fake = MagicMock()
    fake.status_code = 404
    fake.content = b""
    fake.headers = {}

    with patch(
        "animetix.api.core.suwayomi.safe_http_request", return_value=fake
    ):
        res = APIClient().get(
            reverse("api_suwayomi_image_proxy"), {"page_url": encoded}
        )

    assert res.status_code == 404
    assert not res.has_header("Cache-Control")
```

- [ ] **Step 2: Lancer les tests pour vérifier qu'ils échouent**

Run: `pytest tests/api/test_suwayomi_image_proxy.py -v`
Expected: FAIL — `KeyError: 'Cache-Control'`

- [ ] **Step 3: Poser l'en-tête sur les réponses réussies uniquement**

Dans `backend/api/animetix/api/core/suwayomi.py`, remplacer les lignes 80-81 :

```python
        if response.status_code == 200:
            content_type = response.headers.get("Content-Type", "image/jpeg")
            return HttpResponse(response.content, content_type=content_type)
```

par :

```python
        if response.status_code == 200:
            content_type = response.headers.get("Content-Type", "image/jpeg")
            proxied = HttpResponse(response.content, content_type=content_type)
            # Une page de manga ne change jamais. Sans cet en-tête, chaque
            # relecture refait transiter ~20 images par Cloud Run et réveille
            # la VM pour rien. `public` est sans risque : ces images ne
            # dépendent d'aucun utilisateur.
            proxied["Cache-Control"] = (
                f"public, max-age={settings.SUWAYOMI_IMAGE_CACHE_SECONDS}, immutable"
            )
            return proxied
```

L'en-tête n'est posé que dans la branche 200 : mettre en cache un 404 pendant
une semaine graverait une page manquante pour tous les lecteurs.

- [ ] **Step 4: Lancer les tests pour vérifier qu'ils passent**

Run: `pytest tests/api/test_suwayomi_image_proxy.py -v`
Expected: PASS (2 tests)

- [ ] **Step 5: Commit**

```bash
.venv-tools/Scripts/black backend/api/animetix/api/core/suwayomi.py tests/api/test_suwayomi_image_proxy.py
git add backend/api/animetix/api/core/suwayomi.py tests/api/test_suwayomi_image_proxy.py
git -c core.autocrlf=false commit -m "perf(suwayomi): chaque relecture refaisait transiter 20 images par Cloud Run"
```

---

### Task 7: Front — propagation de l'état

**Files:**
- Modify: `frontend/src/utils/apiClient.ts:74-79`
- Create: `frontend/src/pages/explore/tachidesk/hooks/suwayomiWake.ts`
- Test: `frontend/src/pages/explore/tachidesk/hooks/__tests__/suwayomiWake.test.ts`

**Interfaces:**
- Consumes: la forme `{error, state, message}` + `Retry-After` (Task 3)
- Produces:
  - type `SuwayomiWakeState = 'running' | 'starting' | 'asleep' | 'unreachable'`
  - `suwayomiWakeState(err: unknown): SuwayomiWakeState | null`
  - `suwayomiRetryDelayMs(err: unknown): number`

- [ ] **Step 1: Écrire les tests qui échouent**

Créer `frontend/src/pages/explore/tachidesk/hooks/__tests__/suwayomiWake.test.ts` :

```typescript
import { describe, it, expect } from 'vitest';
import { suwayomiWakeState, suwayomiRetryDelayMs } from '../suwayomiWake';

// L'erreur levée par `apiClient` est un `Error` enrichi de champs : c'est la
// forme réelle, pas un objet nu. Un test qui doublerait un objet nu passerait
// alors que le code de production reçoit un Error.
const wakeError = (state?: string, retryAfter?: number) => {
  const err = new Error('peu importe') as Error & {
    status?: number;
    state?: string;
    retryAfter?: number;
  };
  err.status = 503;
  err.state = state;
  err.retryAfter = retryAfter;
  return err;
};

describe('suwayomiWakeState', () => {
  it('extrait l état d un 503 enrichi', () => {
    expect(suwayomiWakeState(wakeError('starting'))).toBe('starting');
    expect(suwayomiWakeState(wakeError('asleep'))).toBe('asleep');
  });

  it('rend null pour une erreur qui n est pas un 503 Suwayomi', () => {
    const err = new Error('boom') as Error & { status?: number };
    err.status = 500;
    expect(suwayomiWakeState(err)).toBeNull();
  });

  it('rend null quand le backend ne porte pas encore le champ state', () => {
    // Pendant le déploiement, l'ancien backend renvoie un 503 sans `state`.
    // Inventer `unreachable` ici afficherait une panne là où l'ancien message
    // suffisait.
    expect(suwayomiWakeState(wakeError(undefined))).toBeNull();
  });

  it('ignore un état inconnu plutôt que de le propager', () => {
    expect(suwayomiWakeState(wakeError('hibernating'))).toBeNull();
  });

  it('rend null pour null et undefined', () => {
    expect(suwayomiWakeState(null)).toBeNull();
    expect(suwayomiWakeState(undefined)).toBeNull();
  });
});

describe('suwayomiRetryDelayMs', () => {
  it('convertit le Retry-After en millisecondes', () => {
    expect(suwayomiRetryDelayMs(wakeError('starting', 15))).toBe(15000);
  });

  it('retombe sur 15 s quand l en-tête manque', () => {
    expect(suwayomiRetryDelayMs(wakeError('starting'))).toBe(15000);
  });

  it('plafonne une valeur absurde plutôt que de figer la page', () => {
    // Un `Retry-After: 86400` renvoyé par un intermédiaire bloquerait la
    // reprise pendant une journée.
    expect(suwayomiRetryDelayMs(wakeError('starting', 86400))).toBe(60000);
  });
});
```

- [ ] **Step 2: Lancer les tests pour vérifier qu'ils échouent**

Run: `cd frontend && npx vitest run src/pages/explore/tachidesk/hooks/__tests__/suwayomiWake.test.ts`
Expected: FAIL — `Failed to resolve import "../suwayomiWake"`

- [ ] **Step 3: Écrire le module**

Créer `frontend/src/pages/explore/tachidesk/hooks/suwayomiWake.ts` :

```typescript
/**
 * Lecture de l'état du serveur manga porté par un 503.
 *
 * Module distinct de `suwayomiErrorMessage`, dont la signature ne change pas :
 * ses trois appelants et leurs tests continuent de fonctionner tels quels.
 */

export type SuwayomiWakeState = 'running' | 'starting' | 'asleep' | 'unreachable';

const KNOWN: readonly SuwayomiWakeState[] = ['running', 'starting', 'asleep', 'unreachable'];

const DEFAULT_RETRY_MS = 15_000;
/** Un intermédiaire peut renvoyer un `Retry-After` d'une journée : sans
 *  plafond, la page resterait figée jusqu'au rechargement manuel. */
const MAX_RETRY_MS = 60_000;

type WakeError = { status?: number; state?: string; retryAfter?: number };

const asWakeError = (err: unknown): WakeError | null =>
  err && typeof err === 'object' ? (err as WakeError) : null;

/**
 * État du serveur, ou `null` si l'erreur n'en porte pas.
 *
 * `null` couvre deux cas volontairement confondus : une erreur qui n'est pas
 * un 503 Suwayomi, et un 503 émis par un backend pas encore déployé. Dans les
 * deux cas l'appelant doit retomber sur le message générique — inventer
 * `unreachable` afficherait une panne à la place d'un message correct.
 */
export const suwayomiWakeState = (err: unknown): SuwayomiWakeState | null => {
  const e = asWakeError(err);
  if (!e || e.status !== 503) return null;
  const state = e.state as SuwayomiWakeState | undefined;
  return state && KNOWN.includes(state) ? state : null;
};

export const suwayomiRetryDelayMs = (err: unknown): number => {
  const e = asWakeError(err);
  const seconds = e?.retryAfter;
  if (typeof seconds !== 'number' || !Number.isFinite(seconds) || seconds <= 0) {
    return DEFAULT_RETRY_MS;
  }
  return Math.min(seconds * 1000, MAX_RETRY_MS);
};
```

- [ ] **Step 4: Accrocher `state` et `retryAfter` dans apiClient**

Dans `frontend/src/utils/apiClient.ts`, remplacer les lignes 74-79 :

```typescript
      // On attache le code HTTP à l'erreur pour permettre une gestion fine en aval
      // (ex. ne pas retenter les 4xx dans React Query).
      const error = new Error(errorMessage) as Error & { status?: number };
      error.status = response.status;
      throw error;
```

par :

```typescript
      // On attache le code HTTP à l'erreur pour permettre une gestion fine en aval
      // (ex. ne pas retenter les 4xx dans React Query).
      const error = new Error(errorMessage) as Error & {
        status?: number;
        state?: string;
        retryAfter?: number;
      };
      error.status = response.status;
      // 503 {state} : le serveur manga dort, démarre, ou est en panne. Même
      // précédent que `maintenance` ci-dessus — un champ métier du corps,
      // remonté tel quel pour que l'appelant décide.
      if (typeof errorData?.state === 'string') {
        error.state = errorData.state;
      }
      const retryAfter = Number(response.headers.get('Retry-After'));
      if (Number.isFinite(retryAfter) && retryAfter > 0) {
        error.retryAfter = retryAfter;
      }
      throw error;
```

- [ ] **Step 5: Lancer les tests pour vérifier qu'ils passent**

Run: `cd frontend && npx vitest run src/pages/explore/tachidesk/hooks/__tests__/suwayomiWake.test.ts`
Expected: PASS (8 tests)

- [ ] **Step 6: Vérifier les types et l'absence de régression**

```bash
cd frontend && npm run check-types && npx vitest run src/pages/explore/tachidesk
```

- [ ] **Step 7: Commit**

```bash
git add frontend/src/utils/apiClient.ts frontend/src/pages/explore/tachidesk/hooks/suwayomiWake.ts frontend/src/pages/explore/tachidesk/hooks/__tests__/suwayomiWake.test.ts
git -c core.autocrlf=false commit -m "feat(front): remonter l etat du serveur manga porte par le 503"
```

---

### Task 8: Front — reprise automatique et avis

**Files:**
- Create: `frontend/src/pages/explore/tachidesk/hooks/useSuwayomiWakeRetry.ts`
- Create: `frontend/src/pages/explore/tachidesk/components/SuwayomiWakeNotice.tsx`
- Test: `frontend/src/pages/explore/tachidesk/hooks/__tests__/useSuwayomiWakeRetry.test.ts`
- Modify: `frontend/src/pages/explore/tachidesk/hooks/useSourceExtensions.ts:28-34`
- Modify: `frontend/src/pages/explore/tachidesk/components/ExtensionsTab.tsx`
- Modify: `frontend/src/pages/explore/TachideskExplorerPage.tsx`
- Modify: `frontend/src/features/manga-reader/offline/ServerQueueSection.tsx`

**Interfaces:**
- Consumes: `suwayomiWakeState`, `suwayomiRetryDelayMs`, `SuwayomiWakeState` (Task 7)
- Produces:
  - `useSuwayomiWakeRetry(error: unknown, reload: () => void | Promise<void>): { attempts: number; givenUp: boolean }`
  - `<SuwayomiWakeNotice state={...} authenticated={...} />`

- [ ] **Step 1: Écrire les tests qui échouent**

Créer `frontend/src/pages/explore/tachidesk/hooks/__tests__/useSuwayomiWakeRetry.test.ts` :

```typescript
import { renderHook, act } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { useSuwayomiWakeRetry } from '../useSuwayomiWakeRetry';

const startingError = (retryAfter = 15) => {
  const err = new Error('démarrage') as Error & {
    status?: number;
    state?: string;
    retryAfter?: number;
  };
  err.status = 503;
  err.state = 'starting';
  err.retryAfter = retryAfter;
  return err;
};

beforeEach(() => vi.useFakeTimers());
afterEach(() => vi.useRealTimers());

describe('useSuwayomiWakeRetry', () => {
  it('ne relance rien tant qu il n y a pas d erreur', () => {
    const reload = vi.fn();
    renderHook(() => useSuwayomiWakeRetry(null, reload));

    act(() => {
      vi.advanceTimersByTime(60_000);
    });

    expect(reload).not.toHaveBeenCalled();
  });

  it('relance après le délai annoncé', () => {
    const reload = vi.fn();
    renderHook(() => useSuwayomiWakeRetry(startingError(15), reload));

    // Avant l'échéance, rien : une reprise immédiate martèlerait un serveur
    // qui met une minute à démarrer.
    act(() => {
      vi.advanceTimersByTime(14_000);
    });
    expect(reload).not.toHaveBeenCalled();

    act(() => {
      vi.advanceTimersByTime(1_500);
    });
    expect(reload).toHaveBeenCalledTimes(1);
  });

  it('ne relance pas sur un état qui n est pas starting', () => {
    const reload = vi.fn();
    const asleep = startingError();
    (asleep as unknown as { state: string }).state = 'asleep';

    renderHook(() => useSuwayomiWakeRetry(asleep, reload));
    act(() => {
      vi.advanceTimersByTime(120_000);
    });

    // `asleep` signifie « personne ne l'a démarrée ». Repasser en boucle
    // n'allumerait rien et masquerait l'invitation à se connecter.
    expect(reload).not.toHaveBeenCalled();
  });

  it('abandonne après le plafond de tentatives', () => {
    const reload = vi.fn();
    const { result, rerender } = renderHook(
      ({ err }) => useSuwayomiWakeRetry(err, reload),
      { initialProps: { err: startingError(15) as unknown } },
    );

    // L'erreur persiste : on simule 9 échéances, une de plus que le plafond.
    for (let i = 0; i < 9; i += 1) {
      act(() => {
        vi.advanceTimersByTime(15_500);
      });
      rerender({ err: startingError(15) });
    }

    expect(reload).toHaveBeenCalledTimes(8);
    expect(result.current.givenUp).toBe(true);
  });

  it('remet le compteur à zéro quand l erreur disparaît', () => {
    const reload = vi.fn();
    const { result, rerender } = renderHook(
      ({ err }) => useSuwayomiWakeRetry(err, reload),
      { initialProps: { err: startingError(15) as unknown } },
    );

    act(() => {
      vi.advanceTimersByTime(15_500);
    });
    expect(result.current.attempts).toBe(1);

    rerender({ err: null });
    expect(result.current.attempts).toBe(0);
    expect(result.current.givenUp).toBe(false);
  });
});
```

**Vérification par mutation (obligatoire, Step 5) :** ces tests affirment un
appel effectif après avancée des minuteries, pas un `waitFor(mock appelé)` —
lequel réussit au premier essai synchrone et ne prouve rien.

- [ ] **Step 2: Lancer les tests pour vérifier qu'ils échouent**

Run: `cd frontend && npx vitest run src/pages/explore/tachidesk/hooks/__tests__/useSuwayomiWakeRetry.test.ts`
Expected: FAIL — `Failed to resolve import "../useSuwayomiWakeRetry"`

- [ ] **Step 3: Écrire le hook**

Créer `frontend/src/pages/explore/tachidesk/hooks/useSuwayomiWakeRetry.ts` :

```typescript
import { useEffect, useRef, useState } from 'react';
import { suwayomiWakeState, suwayomiRetryDelayMs } from './suwayomiWake';

/** Huit tentatives à quinze secondes couvrent ~2 min 30, largement au-delà des
 *  40-90 s d'un démarrage à froid. Au-delà, insister masquerait une panne
 *  derrière une roue qui tourne : la page doit dire qu'elle a renoncé. */
const MAX_ATTEMPTS = 8;

/**
 * Relance `reload` tant que le serveur manga annonce qu'il démarre.
 *
 * Ne relance QUE sur `starting`. Sur `asleep`, la machine est éteinte et
 * personne ne l'a demandée : repasser en boucle n'allumerait rien et
 * masquerait l'invitation à se connecter.
 */
export function useSuwayomiWakeRetry(
  error: unknown,
  reload: () => void | Promise<void>,
): { attempts: number; givenUp: boolean } {
  const [attempts, setAttempts] = useState(0);
  // `reload` change d'identité à chaque rendu chez la plupart des appelants ;
  // le lire via une ref évite de réarmer la minuterie à chaque rendu, ce qui
  // la repousserait indéfiniment et n'appellerait jamais rien.
  const reloadRef = useRef(reload);
  reloadRef.current = reload;

  const state = suwayomiWakeState(error);

  useEffect(() => {
    if (state !== 'starting') {
      setAttempts(0);
      return undefined;
    }
    if (attempts >= MAX_ATTEMPTS) return undefined;

    const timer = setTimeout(() => {
      setAttempts((n) => n + 1);
      void reloadRef.current();
    }, suwayomiRetryDelayMs(error));

    return () => clearTimeout(timer);
  }, [state, attempts, error]);

  return { attempts, givenUp: state === 'starting' && attempts >= MAX_ATTEMPTS };
}
```

- [ ] **Step 4: Écrire le composant d'avis**

Créer `frontend/src/pages/explore/tachidesk/components/SuwayomiWakeNotice.tsx` :

```tsx
import type { SuwayomiWakeState } from '../hooks/suwayomiWake';

interface Props {
  state: SuwayomiWakeState | null;
  authenticated: boolean;
  givenUp?: boolean;
  onWake?: () => void;
}

/**
 * Avis unique pour les trois situations du serveur manga.
 *
 * Trois textes distincts, parce que les trois appellent trois gestes
 * différents : patienter, se connecter, ou revenir plus tard. Un message
 * générique laisserait l'utilisateur sans action.
 */
export function SuwayomiWakeNotice({ state, authenticated, givenUp, onWake }: Props) {
  if (!state || state === 'running') return null;

  if (givenUp) {
    return (
      <div role="status" className="rounded-lg border border-border bg-card p-4 text-sm">
        Le serveur manga met plus de temps que prévu. Recharge la page dans
        quelques minutes.
      </div>
    );
  }

  if (state === 'starting') {
    return (
      <div role="status" className="rounded-lg border border-border bg-card p-4 text-sm">
        <span
          aria-hidden="true"
          className="mr-2 inline-block h-3 w-3 animate-pulse rounded-full bg-primary"
        />
        Le serveur manga démarre, environ une minute. La page se recharge toute seule.
      </div>
    );
  }

  if (state === 'asleep') {
    return (
      <div role="status" className="rounded-lg border border-border bg-card p-4 text-sm">
        Le serveur manga est en veille.{' '}
        {authenticated ? (
          <button type="button" onClick={onWake} className="underline">
            Le démarrer
          </button>
        ) : (
          <span>Connecte-toi pour le démarrer.</span>
        )}
      </div>
    );
  }

  return (
    <div role="status" className="rounded-lg border border-border bg-card p-4 text-sm">
      Le serveur manga est indisponible. Réessaie dans quelques minutes.
    </div>
  );
}
```

- [ ] **Step 5: Vérifier les tests par mutation**

Lancer d'abord :

Run: `cd frontend && npx vitest run src/pages/explore/tachidesk/hooks/__tests__/useSuwayomiWakeRetry.test.ts`
Expected: PASS (5 tests)

Puis neutraliser temporairement l'appel — remplacer
`void reloadRef.current();` par `void 0;` — et relancer.
Expected: FAIL sur au moins `relance après le délai annoncé` et
`abandonne après le plafond de tentatives`.

**Rétablir l'appel** et relancer pour confirmer le retour au vert. Si les tests
passent avec l'appel neutralisé, ils ne mesurent rien et doivent être réécrits.

- [ ] **Step 6: Masquer les commandes d'écriture aux non-staff**

Dans `frontend/src/pages/explore/tachidesk/hooks/useSourceExtensions.ts`,
`useAuthStore` est déjà importé (ligne 4). Exposer la capacité d'écriture pour
que l'onglet Extensions masque ses boutons au lieu de les laisser renvoyer 403 :

```typescript
  // Depuis le passage en ligne, installer une extension modifie le serveur
  // partagé et est réservé au staff. Un bouton qui renvoie 403 est pire qu'un
  // bouton absent : l'appelant masque, il ne désactive pas.
  // `user?.is_staff` est le motif déjà utilisé partout dans ce dépôt
  // (cf. `components/RequireStaff.tsx`, `Navbar.tsx`, `MaintenanceGate.tsx`).
  const canManageExtensions = useAuthStore((s) => Boolean(s.user?.is_staff));
```

et l'ajouter à l'objet retourné par le hook.

Puis, dans `frontend/src/pages/explore/tachidesk/components/ExtensionsTab.tsx`,
recevoir `canManageExtensions` en propriété depuis
`frontend/src/pages/explore/TachideskExplorerPage.tsx` (qui compose déjà le
hook) et n'afficher les boutons d'action que sous cette condition :

```tsx
{canManageExtensions && (
  <button type="button" onClick={() => onAction(extension)} /* … */>
    {extension.installed ? 'Désinstaller' : 'Installer'}
  </button>
)}
```

Même traitement pour la mise en file côté lecteur, dans
`frontend/src/features/manga-reader/offline/ServerQueueSection.tsx` : le bouton
de mise en file et le bouton d'arrêt ne sont rendus que si l'utilisateur est
staff. Lire la capacité au même endroit que le reste
(`useAuthStore((s) => Boolean(s.user?.is_staff))`) plutôt que de la faire
descendre depuis quatre niveaux de propriétés.

Ne PAS se contenter de `disabled` : un bouton grisé annonce une action qui
n'existe pas pour cet utilisateur.

- [ ] **Step 7: Lancer l'ensemble des tests front concernés**

```bash
cd frontend && npm run check-types && npx vitest run src/pages/explore/tachidesk
```
Expected: PASS

- [ ] **Step 8: Commit**

```bash
git add frontend/src/pages/explore/tachidesk/
git -c core.autocrlf=false commit -m "feat(front): attendre le demarrage du serveur manga sans faire tourner une roue indefiniment"
```

---

### Task 9: Décision d'extinction (VM)

**Files:**
- Create: `deploy/suwayomi/idle_shutdown.py`
- Create: `tests/deploy/__init__.py`
- Test: `tests/deploy/test_idle_shutdown.py`

**Interfaces:**
- Consumes: rien
- Produces:
  - `ShutdownInputs` (dataclass) : `idle_seconds: float`,
    `queue_length: int`, `uptime_seconds: float`, `awake_seconds: float`
  - `ShutdownPolicy` (dataclass) : `idle_timeout_s`, `min_uptime_s`, `max_awake_s`
  - `should_shutdown(inputs: ShutdownInputs, policy: ShutdownPolicy) -> tuple[bool, str]`

- [ ] **Step 1: Écrire les tests qui échouent**

Créer `tests/deploy/__init__.py` (vide) et `tests/deploy/test_idle_shutdown.py` :

```python
"""Décision d'extinction de la VM Suwayomi.

Cette logique est en Python et pas en bash précisément pour être ici. Du bash
sur une VM est du code que personne ne relit et que rien ne vérifie — c'est
exactement là que ce genre de mécanisme pourrit en silence, et c'est ce qui a
laissé un job nocturne brûler quatre heures de GPU par nuit pendant des
semaines.
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "deploy" / "suwayomi"))

from idle_shutdown import ShutdownInputs, ShutdownPolicy, should_shutdown  # noqa: E402

POLICY = ShutdownPolicy(idle_timeout_s=1200, min_uptime_s=300, max_awake_s=21600)


def inputs(**kwargs):
    base = dict(
        idle_seconds=3600.0, queue_length=0, uptime_seconds=3600.0, awake_seconds=3600.0
    )
    base.update(kwargs)
    return ShutdownInputs(**base)


def test_machine_inactive_et_file_vide_s_eteint():
    decision, reason = should_shutdown(inputs(), POLICY)
    assert decision is True
    assert "inactif" in reason


def test_une_requete_recente_empeche_l_extinction():
    decision, reason = should_shutdown(inputs(idle_seconds=60.0), POLICY)
    assert decision is False
    assert "requête" in reason


def test_une_file_non_vide_empeche_l_extinction():
    """Éteindre ici tuerait un téléchargement en cours. L'inactivité HTTP ne
    dit rien du travail de fond."""
    decision, reason = should_shutdown(inputs(queue_length=3), POLICY)
    assert decision is False
    assert "téléchargement" in reason


def test_une_machine_qui_vient_de_demarrer_ne_s_eteint_pas():
    """Sans ce garde, un réveil peut s'éteindre avant que la première requête
    n'arrive — la machine oscillerait sans jamais servir."""
    decision, reason = should_shutdown(
        inputs(uptime_seconds=120.0, idle_seconds=120.0), POLICY
    )
    assert decision is False
    assert "démarrage" in reason


def test_le_plafond_dur_l_emporte_sur_une_file_pleine():
    """Garde-fou budgétaire : une file énorme maintiendrait sinon la facture
    ouverte indéfiniment."""
    decision, reason = should_shutdown(
        inputs(queue_length=500, idle_seconds=10.0, awake_seconds=25000.0), POLICY
    )
    assert decision is True
    assert "plafond" in reason


def test_le_plafond_dur_respecte_quand_meme_l_uptime_minimal():
    """Un plafond mal configuré ne doit pas produire une machine qui s'éteint
    dès l'allumage."""
    decision, _ = should_shutdown(
        inputs(uptime_seconds=60.0, awake_seconds=99999.0, queue_length=0), POLICY
    )
    assert decision is False


@pytest.mark.parametrize("idle", [1199.0, 1200.0, 1201.0])
def test_la_frontiere_d_inactivite_est_stricte(idle):
    decision, _ = should_shutdown(inputs(idle_seconds=idle), POLICY)
    assert decision is (idle >= 1200.0)
```

- [ ] **Step 2: Lancer les tests pour vérifier qu'ils échouent**

Run: `pytest tests/deploy/test_idle_shutdown.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'idle_shutdown'`

- [ ] **Step 3: Écrire le module**

Créer `deploy/suwayomi/idle_shutdown.py` :

```python
#!/usr/bin/env python3
"""Éteint la VM Suwayomi quand plus personne ne s'en sert.

Exécuté par `suwayomi-idle.timer` toutes les deux minutes. La décision est
isolée dans `should_shutdown`, une fonction pure testée dans le dépôt : c'est
la seule partie qui peut se tromper de façon coûteuse.
"""

import json
import os
import subprocess
import sys
import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Tuple

ACCESS_LOG = Path(os.environ.get("SUWAYOMI_ACCESS_LOG", "/var/log/caddy/access.log"))
SUWAYOMI_URL = os.environ.get("SUWAYOMI_LOCAL_URL", "http://127.0.0.1:4568")


@dataclass(frozen=True)
class ShutdownInputs:
    idle_seconds: float
    queue_length: int
    uptime_seconds: float
    awake_seconds: float


@dataclass(frozen=True)
class ShutdownPolicy:
    idle_timeout_s: float
    min_uptime_s: float
    max_awake_s: float


def should_shutdown(
    inputs: ShutdownInputs, policy: ShutdownPolicy
) -> Tuple[bool, str]:
    """Décide de l'extinction, et dit pourquoi.

    L'ordre des règles est significatif : l'uptime minimal passe AVANT le
    plafond dur, sinon un plafond mal configuré éteindrait la machine dès
    l'allumage et elle oscillerait sans jamais servir.
    """
    if inputs.uptime_seconds < policy.min_uptime_s:
        return False, "démarrage récent, on laisse arriver la première requête"

    if inputs.awake_seconds >= policy.max_awake_s:
        # Garde-fou budgétaire : il l'emporte même sur une file non vide.
        return True, "plafond d'éveil atteint"

    if inputs.queue_length > 0:
        return False, f"téléchargement en cours ({inputs.queue_length} en file)"

    if inputs.idle_seconds < policy.idle_timeout_s:
        return False, f"requête il y a {int(inputs.idle_seconds)} s"

    return True, f"inactif depuis {int(inputs.idle_seconds)} s"


def _idle_seconds() -> float:
    """Âge de la dernière requête relayée par Caddy.

    Journal absent = aucune requête depuis le démarrage : on rend un âge
    énorme plutôt que zéro, sinon une VM réveillée par erreur et jamais
    sollicitée resterait allumée pour toujours.
    """
    try:
        return time.time() - ACCESS_LOG.stat().st_mtime
    except FileNotFoundError:
        return float("inf")


def _queue_length() -> int:
    """Taille de la file de téléchargement.

    En cas d'échec, rend 1 (« occupé ») et non 0 : ne pas savoir ne doit
    jamais autoriser à tuer un téléchargement.
    """
    payload = json.dumps(
        {"query": "{downloadStatus{queue{position}}}"}
    ).encode()
    request = urllib.request.Request(
        f"{SUWAYOMI_URL}/api/graphql",
        data=payload,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            body = json.load(response)
        return len(body["data"]["downloadStatus"]["queue"])
    except Exception as exc:  # noqa: BLE001
        print(f"file illisible ({exc}) — on suppose occupé", file=sys.stderr)
        return 1


def _uptime_seconds() -> float:
    return float(Path("/proc/uptime").read_text().split()[0])


def main() -> int:
    policy = ShutdownPolicy(
        idle_timeout_s=float(os.environ.get("IDLE_TIMEOUT_MINUTES", "20")) * 60,
        min_uptime_s=float(os.environ.get("MIN_UPTIME_MINUTES", "5")) * 60,
        max_awake_s=float(os.environ.get("MAX_AWAKE_HOURS", "6")) * 3600,
    )
    uptime = _uptime_seconds()
    inputs = ShutdownInputs(
        idle_seconds=_idle_seconds(),
        queue_length=_queue_length(),
        uptime_seconds=uptime,
        # La machine est éteinte entre deux usages : son uptime EST sa durée
        # d'éveil courante.
        awake_seconds=uptime,
    )
    decision, reason = should_shutdown(inputs, policy)
    print(f"{'extinction' if decision else 'maintien'} : {reason}")
    if decision:
        subprocess.run(["/sbin/shutdown", "-h", "now"], check=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
```

- [ ] **Step 4: Lancer les tests pour vérifier qu'ils passent**

Run: `pytest tests/deploy/test_idle_shutdown.py -v`
Expected: PASS (9 tests)

- [ ] **Step 5: Commit**

```bash
.venv-tools/Scripts/black deploy/suwayomi/idle_shutdown.py tests/deploy/test_idle_shutdown.py
git add deploy/suwayomi/idle_shutdown.py tests/deploy/
git -c core.autocrlf=false commit -m "feat(suwayomi): decider l extinction en Python teste, pas en bash que personne ne relit"
```

---

### Task 10: Image de la VM — compose, Caddy, provisionnement

**Files:**
- Create: `deploy/suwayomi/docker-compose.yml`
- Create: `deploy/suwayomi/Caddyfile`
- Create: `deploy/suwayomi/extensions.json`
- Create: `deploy/suwayomi/provision_extensions.py`
- Create: `deploy/suwayomi/startup-script.sh`
- Create: `deploy/suwayomi/systemd/suwayomi-idle.service`
- Create: `deploy/suwayomi/systemd/suwayomi-idle.timer`

**Interfaces:**
- Consumes: la liste de `pkgName` issue de Task 1 ; `idle_shutdown.py` (Task 9)
- Produces: l'arborescence synchronisée vers
  `gs://animetix-deploy-assets/suwayomi/` par Task 11

- [ ] **Step 1: Écrire le compose**

Créer `deploy/suwayomi/docker-compose.yml` :

```yaml
# Suwayomi n'est jamais exposé directement : Caddy est le seul port ouvert, et
# c'est lui qui vérifie le jeton et horodate les requêtes pour la veille.
services:
  suwayomi:
    image: ghcr.io/suwayomi/tachidesk:stable
    container_name: suwayomi
    restart: unless-stopped
    # Écoute sur la boucle locale uniquement : rien ne doit pouvoir contourner
    # Caddy, pas même depuis le VPC.
    ports:
      - "127.0.0.1:4568:4567"
    volumes:
      - /mnt/suwayomi-data:/home/suwayomi/.local/share/Tachidesk
    environment:
      # 2 Go de RAM au total sur une e2-small : laisser la JVM prendre le
      # défaut la ferait tuer par l'OOM killer sous charge.
      - JAVA_OPTS=-Xmx1g

  caddy:
    image: caddy:2-alpine
    container_name: caddy
    restart: unless-stopped
    network_mode: host
    volumes:
      - ./Caddyfile:/etc/caddy/Caddyfile:ro
      - /var/log/caddy:/var/log/caddy
    environment:
      - SUWAYOMI_TOKEN=${SUWAYOMI_TOKEN}
```

- [ ] **Step 2: Écrire le Caddyfile**

Créer `deploy/suwayomi/Caddyfile` :

```caddyfile
# Le journal d'accès n'est pas de la journalisation : c'est le signal
# d'inactivité que lit `idle_shutdown.py`. Le supprimer empêcherait la machine
# de s'éteindre, sans autre symptôme que la facture.
:4567 {
	log {
		output file /var/log/caddy/access.log
		format json
	}

	# Le contrôle est ici plutôt que dans Suwayomi : son mode
	# d'authentification n'a très probablement jamais tourné dans ce projet
	# (SUWAYOMI_PASSWORD est vide par défaut), et l'activer au moment de la
	# mise en ligne empilerait deux inconnues. Caddy compare deux chaînes.
	@unauthorized not header Authorization "Bearer {$SUWAYOMI_TOKEN}"
	respond @unauthorized 401

	reverse_proxy 127.0.0.1:4568 {
		# L'en-tête est retiré avant relais : Suwayomi n'a pas à le connaître.
		header_up -Authorization
	}
}
```

- [ ] **Step 3: Écrire la liste d'extensions**

Créer `deploy/suwayomi/extensions.json`, en reportant **les `pkgName` retenus
en Task 1** (ne pas inventer : ceux qui étaient bloqués n'ont rien à faire ici) :

```json
{
  "repo": "https://raw.githubusercontent.com/keiyoushi/extensions/repo/index.min.json",
  "packages": [
    "eu.kanade.tachiyomi.extension.all.mangadex",
    "eu.kanade.tachiyomi.extension.all.comicklive"
  ]
}
```

Les `pkgName` sont ceux mesurés en tâche 1. Deux confirmés fonctionnels depuis
une IP GCP le 2026-08-25 : `all.mangadex` et `all.comicklive` (chaîne complète
jusqu'aux images). Compléter avec les autres verdicts `utilisable` du fichier de
constatations — et ne PAS inscrire ici une source mesurée comme bloquée.

- [ ] **Step 4: Écrire le provisionnement**

Créer `deploy/suwayomi/provision_extensions.py` :

```python
#!/usr/bin/env python3
"""Rejoue le dépôt d'extensions et les installations, de façon idempotente.

Remplace la séquence faite à la main en local : ajouter le dépôt Keiyoushi,
rafraîchir la liste, installer les paquets déclarés. Versionner cette liste est
ce qui rend la VM reconstructible — l'état opaque d'un disque copié ne l'est
pas.
"""

import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
CONFIG = json.loads((HERE / "extensions.json").read_text(encoding="utf-8"))
URL = "http://127.0.0.1:4568/api/graphql"


def query(document: str, variables: dict | None = None) -> dict:
    payload = json.dumps({"query": document, "variables": variables or {}}).encode()
    request = urllib.request.Request(
        URL, data=payload, headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(request, timeout=120) as response:
        body = json.load(response)
    if body.get("errors"):
        raise RuntimeError(body["errors"])
    return body["data"]


def wait_for_suwayomi(timeout_s: int = 300) -> None:
    """Attend que la JVM réponde. Sans cette attente, le provisionnement
    échouerait au premier démarrage et la VM repartirait vide."""
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        try:
            query("{aboutServer{version}}")
            return
        except (urllib.error.URLError, OSError, RuntimeError):
            time.sleep(5)
    raise SystemExit("Suwayomi n'a pas répondu dans le délai imparti")


def ensure_repo() -> None:
    # Noms vérifiés par introspection sur Suwayomi v2.3.2243 le 2026-08-25 :
    # c'est `addExtensionStore(input:{indexUrl})` et la requête `extensionStores`.
    # `createExtensionRepo`/`extensionRepos` n'existent PAS sur cette version —
    # l'erreur renvoyée est un `FieldUndefined`, pas un échec réseau.
    # Suwayomi NORMALISE l'URL fournie : on lui passe `.../repo/index.min.json`
    # et il enregistre `https://github.com/keiyoushi/extensions/raw/repo/index.pb`
    # (constaté le 2026-08-25). Comparer la valeur de configuration à ce qui est
    # stocké ne correspondrait JAMAIS, et le dépôt serait ré-ajouté à chaque
    # démarrage. On compare donc sur une empreinte stable de l'URL.
    stem = CONFIG["repo"].split("://", 1)[-1].split("/")[1]  # ex. "keiyoushi"
    existing = [
        node["indexUrl"]
        for node in query("{extensionStores{nodes{indexUrl name}}}")["extensionStores"]["nodes"]
    ]
    if any(stem in url for url in existing):
        print(f"dépôt déjà présent : {existing}")
        return
    query(
        "mutation($u:String!){addExtensionStore(input:{indexUrl:$u}){extensionStore{name indexUrl}}}",
        {"u": CONFIG["repo"]},
    )
    print("dépôt ajouté")


def install_packages() -> None:
    # `fetchExtensions` télécharge l'index complet : plusieurs minutes au
    # premier appel, d'où le timeout généreux de `query`.
    query("mutation{fetchExtensions(input:{}){extensions{pkgName}}}")
    installed = {
        node["pkgName"]
        for node in query("{extensions{nodes{pkgName isInstalled}}}")["extensions"]["nodes"]
        if node["isInstalled"]
    }
    for package in CONFIG["packages"]:
        if package in installed:
            print(f"{package} : déjà installé")
            continue
        query(
            "mutation($p:String!){updateExtension(input:{id:$p,patch:{install:true}}){extension{pkgName}}}",
            {"p": package},
        )
        print(f"{package} : installé")


def main() -> int:
    wait_for_suwayomi()
    ensure_repo()
    install_packages()
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 5: Écrire le script de démarrage**

Créer `deploy/suwayomi/startup-script.sh` :

```bash
#!/bin/bash
# Volontairement minuscule : la configuration vit dans GCS, pas dans les
# métadonnées de l'instance. La changer devient un renvoi de fichiers plus un
# redémarrage, sans reconstruire la VM.
set -euo pipefail

BUCKET="gs://animetix-deploy-assets/suwayomi"
APP_DIR="/opt/suwayomi"
DATA_DIR="/mnt/suwayomi-data"
MARKER="${DATA_DIR}/.provisioned"

if ! command -v docker >/dev/null 2>&1; then
  apt-get update
  apt-get install -y docker.io docker-compose-v2 python3
fi

# Disque persistant : formaté au premier démarrage seulement.
if ! blkid /dev/disk/by-id/google-suwayomi-data >/dev/null 2>&1; then
  mkfs.ext4 -F /dev/disk/by-id/google-suwayomi-data
fi
mkdir -p "${DATA_DIR}" /var/log/caddy
mountpoint -q "${DATA_DIR}" || mount /dev/disk/by-id/google-suwayomi-data "${DATA_DIR}"

mkdir -p "${APP_DIR}"
gsutil -m rsync -r -d "${BUCKET}" "${APP_DIR}"

SUWAYOMI_TOKEN="$(gcloud secrets versions access latest --secret=suwayomi-token)"
export SUWAYOMI_TOKEN

cd "${APP_DIR}"
docker compose up -d

# Provisionnement au PREMIER démarrage seulement : l'opération est idempotente
# mais coûte une minute, et la rejouer à chaque réveil allongerait pour rien
# les 40-90 s que l'utilisateur attend déjà.
if [ ! -f "${MARKER}" ]; then
  python3 "${APP_DIR}/provision_extensions.py" && touch "${MARKER}"
fi

install -m 644 "${APP_DIR}/systemd/suwayomi-idle.service" /etc/systemd/system/
install -m 644 "${APP_DIR}/systemd/suwayomi-idle.timer" /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now suwayomi-idle.timer
```

- [ ] **Step 6: Écrire les unités systemd**

Créer `deploy/suwayomi/systemd/suwayomi-idle.service` :

```ini
[Unit]
Description=Éteint la VM Suwayomi quand plus personne ne s'en sert

[Service]
Type=oneshot
Environment=IDLE_TIMEOUT_MINUTES=20
Environment=MIN_UPTIME_MINUTES=5
Environment=MAX_AWAKE_HOURS=6
ExecStart=/usr/bin/python3 /opt/suwayomi/idle_shutdown.py
```

Créer `deploy/suwayomi/systemd/suwayomi-idle.timer` :

```ini
[Unit]
Description=Vérifie toutes les deux minutes si la VM Suwayomi peut s'éteindre

[Timer]
# `OnBootSec` généreux : la décision protège déjà contre une extinction
# précoce, mais inutile de la solliciter pendant que la JVM démarre.
OnBootSec=5min
OnUnitActiveSec=2min

[Install]
WantedBy=timers.target
```

- [ ] **Step 7: Vérifier la syntaxe des fichiers**

```bash
python -c "import json,pathlib; json.loads(pathlib.Path('deploy/suwayomi/extensions.json').read_text())" && echo "json ok"
python -m py_compile deploy/suwayomi/provision_extensions.py && echo "python ok"
bash -n deploy/suwayomi/startup-script.sh && echo "bash ok"
docker run --rm -v "$(pwd)/deploy/suwayomi/Caddyfile:/etc/caddy/Caddyfile:ro" caddy:2-alpine caddy validate --config /etc/caddy/Caddyfile
```

- [ ] **Step 8: Commit**

```bash
git add deploy/suwayomi/
git -c core.autocrlf=false commit -m "feat(suwayomi): la VM se reconstruit a l identique depuis le depot, pas depuis un disque copie"
```

---

### Task 11: Script de déploiement de l'infrastructure

**Files:**
- Create: `scripts/deploy/gcp/deploy_suwayomi.py`

**Interfaces:**
- Consumes: `deploy/suwayomi/` (Task 10)
- Produces: l'instance `animetix-suwayomi`, l'adresse interne statique, les
  trois règles de pare-feu, et l'IP à écrire dans `SUWAYOMI_URL`

- [ ] **Step 1: Écrire le script**

Créer `scripts/deploy/gcp/deploy_suwayomi.py` :

```python
"""Provisionne l'infrastructure de la VM Suwayomi, de façon idempotente.

Modes :
  --check    lecture seule : dit ce qui manque ; sort != 0 si une ressource
             manque. C'est le diagnostic à lancer quand le service ne répond
             plus.
  --dry-run  affiche les commandes gcloud sans les exécuter
  --apply    crée les ressources ; les créations tolèrent « already exists »

Création seule, jamais de suppression. Aucune valeur de secret n'est passée en
argument — même contrat que bootstrap_infra.py.

Ce script n'est PAS branché sur la CI, et il ne doit pas l'être : `deploy-to-prod`
ne construit que l'image web. Un déploiement vert ne dit rien de l'état de
cette VM.
"""

import argparse
import shutil
import subprocess
import sys

PROJECT_ID = "animetix"
REGION = "europe-west9"
# europe-west9-a n'avait plus de capacité e2-small le 2026-08-25 (la création
# échoue sur `resource_availability`, pas sur un quota). Le sous-réseau étant
# RÉGIONAL, changer de zone ne change rien à l'adressage ni au pare-feu.
ZONE = "europe-west9-b"
FALLBACK_ZONES = ("europe-west9-c", "europe-west9-a")
SUBNET = "default"
SUBNET_RANGE = "10.200.0.0/20"
IAP_RANGE = "35.235.240.0/20"

INSTANCE = "animetix-suwayomi"
ADDRESS = "animetix-suwayomi-ip"
DISK = "animetix-suwayomi-data"
TAG = "suwayomi"
BUCKET_PREFIX = "gs://animetix-deploy-assets/suwayomi"
# e2-medium reste un simple changement de valeur si 2 Go s'avèrent trop justes
# pour la JVM ; la machine dormant la plupart du temps, l'écart réel est faible.
MACHINE_TYPE = "e2-small"


def run(cmd, check=True, capture=True):
    resolved = shutil.which(cmd[0])
    if resolved:
        cmd[0] = resolved
    print(f"Running: {' '.join(cmd)}")
    result = subprocess.run(cmd, text=True, capture_output=capture)
    if result.returncode != 0 and check:
        print(result.stdout)
        print(result.stderr, file=sys.stderr)
        sys.exit(result.returncode)
    return result


def exists(cmd):
    return run(cmd, check=False).returncode == 0


CHECKS = {
    "adresse interne": [
        "gcloud", "compute", "addresses", "describe", ADDRESS,
        f"--region={REGION}", f"--project={PROJECT_ID}",
    ],
    "disque de données": [
        "gcloud", "compute", "disks", "describe", DISK,
        f"--zone={ZONE}", f"--project={PROJECT_ID}",
    ],
    "instance": [
        "gcloud", "compute", "instances", "describe", INSTANCE,
        f"--zone={ZONE}", f"--project={PROJECT_ID}",
    ],
    "pare-feu deny-all": [
        "gcloud", "compute", "firewall-rules", "describe",
        f"{TAG}-deny-all", f"--project={PROJECT_ID}",
    ],
    "pare-feu allow-vpc": [
        "gcloud", "compute", "firewall-rules", "describe",
        f"{TAG}-allow-vpc", f"--project={PROJECT_ID}",
    ],
    "pare-feu allow-iap": [
        "gcloud", "compute", "firewall-rules", "describe",
        f"{TAG}-allow-iap", f"--project={PROJECT_ID}",
    ],
    "secret suwayomi-token": [
        "gcloud", "secrets", "describe", "suwayomi-token",
        f"--project={PROJECT_ID}",
    ],
}


def check():
    missing = [label for label, cmd in CHECKS.items() if not exists(cmd)]
    for label in CHECKS:
        print(f"  {'MANQUANT' if label in missing else 'ok      '}  {label}")
    return 1 if missing else 0


def creation_commands():
    """Ordre significatif : les règles de pare-feu AVANT l'instance.

    L'instance reçoit une IP externe éphémère ; le VPC porte
    `default-allow-ssh` en 0.0.0.0/0 à la priorité 65534. Créer la machine
    avant le refus large l'exposerait sur le port 22 pendant l'intervalle.
    """
    return [
        # Refus large d'abord : il couvre les règles par défaut (65534), et les
        # deux autorisations ciblées passent devant grâce à leur priorité 900.
        ["gcloud", "compute", "firewall-rules", "create", f"{TAG}-deny-all",
         "--direction=INGRESS", "--priority=1000", "--action=DENY",
         "--rules=all", "--source-ranges=0.0.0.0/0",
         f"--target-tags={TAG}", "--network=default", f"--project={PROJECT_ID}"],
        ["gcloud", "compute", "firewall-rules", "create", f"{TAG}-allow-vpc",
         "--direction=INGRESS", "--priority=900", "--action=ALLOW",
         "--rules=tcp:4567", f"--source-ranges={SUBNET_RANGE}",
         f"--target-tags={TAG}", "--network=default", f"--project={PROJECT_ID}"],
        ["gcloud", "compute", "firewall-rules", "create", f"{TAG}-allow-iap",
         "--direction=INGRESS", "--priority=900", "--action=ALLOW",
         "--rules=tcp:22", f"--source-ranges={IAP_RANGE}",
         f"--target-tags={TAG}", "--network=default", f"--project={PROJECT_ID}"],
        # Adresse STATIQUE : elle doit rester valable pendant que l'instance
        # dort, puisque SUWAYOMI_URL est figée dans la config Cloud Run.
        ["gcloud", "compute", "addresses", "create", ADDRESS,
         f"--region={REGION}", f"--subnet={SUBNET}",
         "--purpose=GCE_ENDPOINT", f"--project={PROJECT_ID}"],
        ["gcloud", "compute", "disks", "create", DISK, f"--zone={ZONE}",
         "--size=20GB", "--type=pd-balanced", f"--project={PROJECT_ID}"],
        ["gcloud", "compute", "instances", "create", INSTANCE,
         f"--zone={ZONE}", f"--machine-type={MACHINE_TYPE}",
         "--image-family=debian-12", "--image-project=debian-cloud",
         "--boot-disk-size=20GB",
         f"--disk=name={DISK},device-name=suwayomi-data,mode=rw,auto-delete=no",
         f"--private-network-ip={ADDRESS}",
         f"--subnet={SUBNET}", f"--tags={TAG}",
         "--scopes=https://www.googleapis.com/auth/cloud-platform",
         "--metadata-from-file=startup-script=deploy/suwayomi/startup-script.sh",
         f"--project={PROJECT_ID}"],
    ]


def apply():
    for cmd in creation_commands():
        # `check=False` : une ressource déjà présente n'est pas une erreur, et
        # le script doit rester rejouable sans état préalable.
        result = run(cmd, check=False)
        if result.returncode != 0 and "already exists" not in (result.stderr or ""):
            print(result.stderr, file=sys.stderr)
            sys.exit(result.returncode)
    run(["gsutil", "-m", "rsync", "-r", "-d", "deploy/suwayomi", BUCKET_PREFIX])
    ip = run([
        "gcloud", "compute", "addresses", "describe", ADDRESS,
        f"--region={REGION}", f"--project={PROJECT_ID}", "--format=value(address)",
    ]).stdout.strip()
    print(f"\nÀ poser sur animetix-web : SUWAYOMI_URL=http://{ip}:4567")
    print("Puis accorder à son compte de service compute.instances.get/start :")
    print(
        f"  gcloud compute instances add-iam-policy-binding {INSTANCE} "
        f"--zone={ZONE} --project={PROJECT_ID} "
        "--member=serviceAccount:836616987676-compute@developer.gserviceaccount.com "
        "--role=roles/compute.instanceAdmin.v1"
    )
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--check", action="store_true")
    group.add_argument("--dry-run", action="store_true")
    group.add_argument("--apply", action="store_true")
    args = parser.parse_args()

    if args.check:
        return check()
    if args.dry_run:
        for cmd in creation_commands():
            print(" ".join(cmd))
        return 0
    return apply()


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 2: Vérifier le mode `--dry-run`**

Run: `python scripts/deploy/gcp/deploy_suwayomi.py --dry-run`
Expected: six commandes gcloud affichées, aucune exécutée. Vérifier que le
refus de pare-feu apparaît **avant** la création de l'instance.

- [ ] **Step 3: Vérifier le mode `--check` sur une infrastructure absente**

Run: `python scripts/deploy/gcp/deploy_suwayomi.py --check; echo "exit=$?"`
Expected: sept lignes `MANQUANT`, `exit=1`

- [ ] **Step 4: Créer le secret puis appliquer**

```bash
python -c "import secrets; print(secrets.token_urlsafe(32))"
# Créer le secret avec la valeur générée (jamais en argument de ligne de commande) :
gcloud secrets create suwayomi-token --project=animetix --data-file=-
# Coller la valeur, puis Ctrl-D

python scripts/deploy/gcp/deploy_suwayomi.py --apply
```

- [ ] **Step 5: Câbler le service web**

Avec l'IP affichée à l'étape précédente :

```bash
gcloud run services update animetix-web --region=europe-west9 --project=animetix \
  --update-env-vars=SUWAYOMI_URL=http://<IP>:4567,SUWAYOMI_LIFECYCLE=gce,SUWAYOMI_GCE_PROJECT=animetix,SUWAYOMI_GCE_ZONE=europe-west9-b,SUWAYOMI_GCE_INSTANCE=animetix-suwayomi \
  --update-secrets=SUWAYOMI_PASSWORD=suwayomi-token:latest
```

Puis exécuter la liaison IAM affichée par `--apply`.

- [ ] **Step 6: Vérifier que `--check` est désormais vert**

Run: `python scripts/deploy/gcp/deploy_suwayomi.py --check; echo "exit=$?"`
Expected: sept lignes `ok`, `exit=0`

- [ ] **Step 7: Commit**

```bash
.venv-tools/Scripts/black scripts/deploy/gcp/deploy_suwayomi.py
git add scripts/deploy/gcp/deploy_suwayomi.py
git -c core.autocrlf=false commit -m "feat(deploy): provisionner la VM Suwayomi, pare-feu ferme avant que la machine existe"
```

---

### Task 12: Vérification en production et documentation

**Files:**
- Create: `scripts/verify/verify_suwayomi.py`
- Modify: `docs/COMMANDS.md`

**Interfaces:**
- Consumes: tout ce qui précède
- Produces: la preuve fonctionnelle, et la preuve que le modèle de coût tient

- [ ] **Step 1: Écrire le script de vérification**

Créer `scripts/verify/verify_suwayomi.py` :

```python
"""Vérifie que Suwayomi fonctionne réellement en production.

Ce n'est PAS un `/health`. Ce dépôt s'est fait piéger deux fois par une sonde
répondant « en ligne » pendant que le service était mort : un `/health` servi
par le service web ne dit rien de la VM, et un `/health` de Suwayomi ne dit
rien des sources. On parcourt donc la vraie chaîne, avec un verdict par étape.

Usage :
  python scripts/verify/verify_suwayomi.py --base-url https://animetix.xyz --token <session>
  python scripts/verify/verify_suwayomi.py --cold-start
  python scripts/verify/verify_suwayomi.py --sleep-check
"""

import argparse
import json
import subprocess
import sys
import time

import httpx

PROJECT = "animetix"
ZONE = "europe-west9-b"
INSTANCE = "animetix-suwayomi"


def instance_status() -> str:
    result = subprocess.run(
        ["gcloud", "compute", "instances", "describe", INSTANCE,
         f"--zone={ZONE}", f"--project={PROJECT}", "--format=value(status)"],
        text=True, capture_output=True, check=True,
    )
    return result.stdout.strip()


def functional_chain(base_url: str, token: str | None) -> int:
    """Sources → recherche → fiche → chapitres → pages → une vraie image."""
    api = f"{base_url.rstrip('/')}/api/v1/explore/suwayomi"
    cookies = {"sessionid": token} if token else {}
    client = httpx.Client(timeout=120.0, cookies=cookies, follow_redirects=True)
    failures = 0

    def step(label, fn):
        nonlocal failures
        try:
            value = fn()
            print(f"  ok        {label}")
            return value
        except Exception as exc:  # noqa: BLE001
            print(f"  ECHEC     {label} : {exc}")
            failures += 1
            return None

    sources = step("sources", lambda: client.get(f"{api}/sources/").raise_for_status().json())
    if not sources:
        print("\nAucune source : la suite n'a pas de sens.")
        return 1

    source_id = sources[0]["id"]
    results = step(
        f"recherche sur {sources[0]['name']}",
        lambda: client.post(
            f"{api}/search/", json={"source_id": source_id, "query": "", "page": 1}
        ).raise_for_status().json(),
    )
    if not results or not results.get("mangas"):
        return 1

    manga_id = results["mangas"][0]["id"]
    step(
        "fiche",
        lambda: client.post(
            f"{api}/manga-details/", json={"suwayomi_manga_id": manga_id}
        ).raise_for_status().json(),
    )
    chapters = step(
        "chapitres",
        lambda: client.post(
            f"{api}/manga-chapters/", json={"suwayomi_manga_id": manga_id}
        ).raise_for_status().json(),
    )
    if not chapters:
        return 1

    # L'image est l'étape qui compte : c'est la seule qui prouve que la chaîne
    # entière (source → Suwayomi → Caddy → Django → client) porte des octets.
    def fetch_image():
        response = client.get(f"{base_url.rstrip('/')}/api/v1/media/Manga/suwayomi-image/",
                              params={"page_url": chapters[0].get("pageUrl", "")})
        response.raise_for_status()
        assert len(response.content) > 1000, "image suspecte (moins d'un kilo-octet)"
        assert "max-age" in response.headers.get("Cache-Control", ""), "pas de cache"
        return len(response.content)

    step("image de page (octets + Cache-Control)", fetch_image)
    return 1 if failures else 0


def cold_start(base_url: str) -> int:
    """Mesure le démarrage à froid réel, machine éteinte au départ."""
    if instance_status() != "TERMINATED":
        print(f"L'instance est {instance_status()} : éteins-la d'abord.")
        return 1
    api = f"{base_url.rstrip('/')}/api/v1/explore/suwayomi/sources/"
    started = time.time()
    with httpx.Client(timeout=30.0) as client:
        while time.time() - started < 300:
            response = client.get(api)
            if response.status_code == 200:
                print(f"démarrage à froid : {time.time() - started:.0f} s")
                return 0
            time.sleep(5)
    print("pas de 200 en 5 minutes")
    return 1


def sleep_check(wait_minutes: int = 25) -> int:
    """La VM se rendort-elle vraiment ?

    C'est la SEULE preuve que le coût annoncé est le coût réel. Sans elle, une
    machine qui ne s'éteint jamais ne se manifeste que sur la facture — comme
    le job nocturne qui a brûlé quatre heures de GPU par nuit pendant des
    semaines.
    """
    print(f"attente de {wait_minutes} min sans trafic…")
    time.sleep(wait_minutes * 60)
    status = instance_status()
    print(f"statut : {status}")
    return 0 if status == "TERMINATED" else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="https://animetix.xyz")
    parser.add_argument("--token", default=None, help="cookie sessionid d'un compte staff")
    parser.add_argument("--cold-start", action="store_true")
    parser.add_argument("--sleep-check", action="store_true")
    args = parser.parse_args()

    if args.cold_start:
        return cold_start(args.base_url)
    if args.sleep_check:
        return sleep_check()
    return functional_chain(args.base_url, args.token)


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 2: Exécuter la chaîne fonctionnelle**

Run: `python scripts/verify/verify_suwayomi.py --base-url https://animetix.xyz --token <sessionid>`
Expected: cinq lignes `ok`, sortie 0.

- [ ] **Step 3: Mesurer le démarrage à froid**

```bash
gcloud compute instances stop animetix-suwayomi --zone=europe-west9-b --project=animetix
python scripts/verify/verify_suwayomi.py --cold-start
```
Expected: un temps compris entre 40 et 120 s. Au-delà, augmenter
`SUWAYOMI_BOOT_GRACE_SECONDS` et le plafond de reprises du front.

- [ ] **Step 4: Vérifier que la machine se rendort**

Run: `python scripts/verify/verify_suwayomi.py --sleep-check`
Expected: `statut : TERMINATED`, sortie 0.

Si la machine est encore `RUNNING`, diagnostiquer sur place :

```bash
gcloud compute ssh animetix-suwayomi --zone=europe-west9-b --tunnel-through-iap \
  --command="systemctl status suwayomi-idle.timer; journalctl -u suwayomi-idle.service -n 20"
```

- [ ] **Step 5: Vérifier qu'un téléchargement empêche l'extinction**

Depuis un compte staff, mettre un chapitre en file, puis attendre au-delà de la
fenêtre d'inactivité et confirmer que le statut reste `RUNNING`, puis qu'il
passe à `TERMINATED` une fois la file vidée.

- [ ] **Step 6: Documenter dans docs/COMMANDS.md**

Ajouter à la table des commandes :

```markdown
| `python scripts/deploy/gcp/deploy_suwayomi.py --check` | Root | Diagnostique l'infrastructure de la VM Suwayomi ; sort != 0 si une ressource manque. |
| `python scripts/deploy/gcp/deploy_suwayomi.py --apply` | Root | Provisionne la VM Suwayomi. **Manuel** : `deploy-to-prod` ne construit que l'image web et ne déploie JAMAIS cette VM. |
| `python scripts/verify/verify_suwayomi.py` | Root | Vérifie la vraie chaîne Suwayomi en production (sources → pages → image). Pas un `/health`. |
| `python scripts/verify/verify_suwayomi.py --sleep-check` | Root | Vérifie que la VM se rendort — la seule preuve que le coût annoncé est le coût réel. |
```

Ajouter également, en prose, près de la section déploiement :

> La VM Suwayomi n'est pas déployée par la CI. Un `git push` vert ne dit rien
> de son état : une dépendance ou un fichier de `deploy/suwayomi/` n'arrive en
> production que par `deploy_suwayomi.py --apply` suivi d'un redémarrage de
> l'instance.

- [ ] **Step 7: Lancer la suite complète**

```bash
pytest tests/api tests/adapters tests/deploy -q
cd frontend && npm run test && npm run check-types
```
Expected: PASS

- [ ] **Step 8: Commit**

```bash
.venv-tools/Scripts/black scripts/verify/verify_suwayomi.py
git add scripts/verify/verify_suwayomi.py docs/COMMANDS.md
git -c core.autocrlf=false commit -m "feat(verify): sonder la vraie chaine Suwayomi, pas un health qui ment"
```

---

## Couverture de la spec

| Section de la spec | Tâche |
| --- | --- |
| §3 risque de faisabilité | Task 1 |
| §4 topologie, adressage, pare-feu, coût | Task 11 |
| §5 réveil (port, adaptateurs, ruée, droit de réveil) | Tasks 2, 3 |
| §5 extinction (quatre règles, plafond) | Task 9 |
| §6 compose, Caddy, GCS, auto-provisionnement, auth Caddy | Task 10 |
| §6 déploiement manuel documenté | Tasks 11, 12 |
| §7 permissions | Task 5 |
| §7 endpoint d'état | Task 4 |
| §7 forme du 503 | Task 3 |
| §7 front (apiClient, wake, reprise, avis, masquage) | Tasks 7, 8 |
| §7 cache des images | Task 6 |
| §8 configuration | Task 2 |
| §10 tests (dont régénération de schema.yaml) | Tasks 2-9, Task 4 step 6 |
| §12 vérification en production | Task 12 |
