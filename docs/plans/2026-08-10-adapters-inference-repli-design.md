# Le repli d'inférence ne distingue pas une panne d'un vide — design

_2026-08-10 · cycle dette `adapters/inference` (audit dette 2026-08-05)_

## Le problème

`FallbackInferenceAdapter` est l'orchestrateur qui, devant une liste de moteurs
d'inférence, essaie le premier, et passe au suivant si celui-là échoue. C'est le
sous-système des trois incidents prod passés : _brain served nothing_, _tag non
baké_, _generate() stub_.

Il ne sait pas reconnaître un échec.

```python
# fallback_adapter.py:485
if res is not None:
    return res              # <- un `[]` est un succès
```

`UnifiedInferenceAdapter.get_text_embedding` rend `[]` quand le serveur répond
200 avec un corps inattendu (`unified_inference_adapter.py:143`). L'orchestrateur
prend ce `[]` pour une réponse, **s'arrête**, et ne demande jamais rien au moteur
suivant — celui qui aurait servi. La façade rend alors `[] or []`, c'est-à-dire
`[]`, et un vecteur vide part vers l'index.

Six méthodes de façade ont bien un garde-fou qui lève quand le résultat est vide
(`get_image_embedding` en `:562`, `get_text_embedding_clip` en `:572`,
`get_character_embedding` en `:582`, `process_manga_page` en `:654`,
`translate_manga_page` en `:666`, `inpaint_text_bubbles` en `:680`). Elles lèvent
trop tard : la chaîne s'est déjà arrêtée. Les ~24 autres n'en ont pas et rendent
`or []` / `or {}` / `or ""` en silence.

### Deux corrections au libellé du TODO

Le chemin réel est `backend/adapters/inference/`, pas `adapters/inference/`.

Et **aucune barrière C901 n'existe dans ce dépôt** : `ruff` sélectionne
`E, F, I, TID251, B006, B023, B025, B904, B905` (`pyproject.toml`), il n'y a ni
`C90`, ni `max-complexity`, ni flake8, ni radon dans les dépendances. Les « 81
fonctions au-dessus du seuil » sont une mesure ponctuelle d'audit que rien ne
garde ni ne reproduit. Ce chantier ne vise donc pas un seuil : il vise une classe
d'incidents.

## Ce que ce chantier vise

**Empêcher la classe d'incidents.** La déduplication est le moyen — un seul
chemin à tester — pas la fin. Le nombre de lignes baisse en conséquence, sans
objectif chiffré.

## Périmètre

| Fichier | Lignes | Dans le périmètre |
| --- | --- | --- |
| `fallback_adapter.py` | 848 | **oui** — l'orchestrateur, cœur du chantier |
| `brain_api_adapter.py` | 716 | **oui** — les ~25 méthodes HTTP, le `raise_for_status` manquant |
| `unified_inference_adapter.py` | 754 | **partiel** — seulement le contrat de santé (`_downgrade_if_model_unserved`) |
| `brain_service.py` | 596 | non |
| `google_genai_adapter.py` | 831 | non |

`brain_service.py` tourne dans une image séparée (`deploy/Dockerfile.brain`) que
la CI ne reconstruit jamais — `deploy-to-prod` ne bâtit que le web. Toute
amélioration qu'on y ferait dormirait jusqu'à un rebuild manuel, et un bug
introduit là ne se verrait qu'à ce moment-là. Son contrat HTTP ne bouge pas dans
ce chantier, donc rien ne casse côté GPU.

## Les défauts, un par un

### 1. Le vide compte comme un succès

Décrit plus haut. `fallback_adapter.py:485`. C'est mot pour mot la classe
« brain served nothing » : un moteur muet gagne la course contre un moteur qui
marche.

### 2. `InferenceNotImplementedError` remontée comme une panne

`_fallback_call` la traite correctement — log `debug`, moteur suivant
(`:498-504`). Mais `generate` (`:199`), `rerank_documents` (`:787`) et
`generate_structured` (`:834`) la reçoivent dans un `except Exception` nu, la
passent à `_report_failure`, qui écrit `❌ ... CRASH` en `logger.error` **et**
appelle `obs_service.log_error(error_type="InferenceAdapterFailure")`.

`GoogleGenAIAdapter.generate` lève `InferenceNotImplementedError` dès que le
client n'est pas initialisé (`google_genai_adapter.py:237`) — c'est-à-dire à
chaque appel, dans tout environnement sans credentials Gemini. Une capacité
absente est comptée comme une panne de moteur, et le bruit masque les vraies.

### 3. Le routage diverge selon la méthode

`generate`, `stream_generate`, `astream_generate` et `_fallback_call` filtrent
les candidats par `self._capabilities.for_method(...)`. `rerank_documents`
(`:765`) et `generate_structured` (`:809`) itèrent `self.adapters` brut. Deux
politiques de routage dans la même classe, sans raison énoncée.

### 4. Le moteur dégradé reste en rotation, contre son propre docstring

`UnifiedInferenceAdapter._downgrade_if_model_unserved` est le correctif de
l'incident « tag non baké ». Son docstring affirme :

> `FallbackAdapter` routes only to adapters whose status is "online", so
> degrading here takes the engine out of rotation instead of sending it traffic
> it cannot serve.

C'est faux. `_get_ordered_adapters` fait `online + offline` (`:101-103`) : il
**réordonne** sans jamais exclure. Un moteur qui 404 sur chaque génération est
mis en dernier, et reçoit tout le trafic dès qu'il est seul.
`tests/adapters/test_fallback_health_ttl.py:117` grave ce comportement.

### 5. Le brain n'a pas de `raise_for_status`

`safe_http_request` (`core/utils/security.py:138`) rend la réponse telle quelle,
sans jamais vérifier le code. `brain_api_adapter.py` ne l'appelle nulle part : un
brain qui répond **404** — l'incident « tag non baké » vu du côté web — traverse
jusqu'à `data["text"]` et ressort en `KeyError`, indiscernable d'un changement de
format côté serveur.

### La duplication qui rend tout ça possible

Ces cinq défauts ne sont pas indépendants : ils existent parce que le même
idiome est réécrit N fois, et que chaque copie a dérivé.

| Idiome | Copies |
| --- | --- |
| boucle « parcourir, chronométrer, reporter, continuer » | **6** (`generate`, `stream_generate`, `astream_generate`, `_fallback_call`, `rerank_documents`, `generate_structured`) |
| sniff `inspect.signature` + construction des kwargs | **3** (`:160`, `:234`, `:324`), recalculé à chaque appel |
| méthode HTTP `b64 → POST → json()[clé] → log+raise` | **~25** (`brain_api_adapter`) |
| `base64.b64encode(x).decode("utf-8")` | **~15** (`brain_api_adapter`) |

## Le design

### 1. `_route` — un seul chemin de routage

```python
def _route(self, method_name: str) -> tuple[list[InferencePort], bool]:
    """Adaptateurs à essayer pour `method_name`, et si on sert en dégradé."""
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
    return candidates, True   # plus rien de sain : dernier recours, marqué
```

Les six chemins y passent — défaut n°3 clos. Un moteur `degraded` ou `offline` ne
reçoit plus de trafic tant qu'un sain existe — défaut n°4 clos, le docstring
d'`unified` devient vrai.

Le filtrage est **par appel**, pas global : trois moteurs dont seul A est sain,
mais une méthode que seuls B et C implémentent, doit router vers `[B, C]` en
dégradé — pas vers rien.

Le filet existant (`:89-90`, « tous offline → on les autorise tous ») survit,
mais devient explicite et **marqué** au lieu d'être silencieux. Piège à ne pas
reproduire : ce filet admet TOUT le monde dans `_online_adapters` dès que plus
rien ne s'est déclaré sain — précisément le cas qu'on cherche à détecter. S'y
fier seul rendrait donc le dégradé total invisible (`healthy` ne serait jamais
vide). C'est `_cached_statuses` qui porte la vraie réponse : ce filet ne le
repeint pas, donc `genuinely_online` y lit l'état réel avant de faire
confiance à `_online_adapters`.

**L'exclusion est STRICTE**, et assumée comme telle : un moteur `degraded` ne
reprend rien tant qu'un autre se déclare sain, même si ce sain vient
d'échouer À CET APPEL précis. Avant `_route`, un moteur offline restait
essayé en dernier recours quand le sain échouait — l'exclusion supprime ce
filet-là sans le remplacer, et rien d'autre dans les six boucles n'itère plus
que `healthy`. Le prix est une fenêtre d'aveuglement bornée par le TTL de
santé : entre deux sondes, un moteur qui répond "online" mais échoue en
réalité à chaque appel — le scénario même que documente le docstring de
`UnifiedInferenceAdapter._downgrade_if_model_unserved` (sonde "online",
génération 404) — absorbe tout le trafic sans repli possible sur le dégradé.

Deux volets remboursent cette fenêtre plutôt que de rouvrir l'exclusion :

1. **`_report_failure` invalide le cache de santé.** Un échec À L'APPEL
   contredit la sonde qui l'a laissé passer — le verdict en cache n'est plus
   une information, c'est une supposition périmée. `_report_failure` pose
   donc `self._last_health_ts = None` (sous `self._health_lock`), pour
   toutes les six boucles qui y convergent, que l'échec soit une exception
   ou un résultat vide/`is_error`. Le `_route` suivant resonde immédiatement
   au lieu d'attendre la fin du TTL. Coût assumé : pendant une panne franche,
   chaque appel raté déclenche un cycle de sonde au suivant — c'est voulu (la
   sonde est ce qui met fin à l'aveuglement), et le double-verrou existant de
   `_refresh_health_if_stale` empêche la ruée concurrente.
2. **Le TTL par défaut passe de 30 s à 10 s** (`FALLBACK_HEALTH_TTL_SECONDS`,
   `fallback_adapter.py:41-44`). Avec le volet 1 qui couvre le cas aigu, le
   TTL ne borne plus que la détection d'un moteur qui *guérit* — 10 s garde
   ça court sans transformer les sondes en trafic significatif (elles sont
   paresseuses : aucune sonde tant que personne n'appelle).

### 2. La marque de dégradation

Un champ additif, rétrocompatible :

```python
class InferenceMetadata(BaseModel):
    ...
    degraded: bool = False
```

Porté par `generate`, `stream_generate`, `astream_generate` quand `_route` a rendu
`True` — un embedding est une `List[float]`, il ne peut rien porter.

**Correction au libellé d'origine** (le code livré ne fait pas ce que ce
paragraphe annonçait) : `obs_service.log_error(error_type="DegradedRouting")`
n'est **pas** réservé aux méthodes incapables de porter un drapeau. `_route`
l'émet pour **toute** méthode dès qu'il sert depuis l'ensemble dégradé, y
compris `generate` — qui pose donc en plus `metadata.degraded`. Les deux
signaux coexistent volontairement : le drapeau va à l'appelant, la trace
d'observabilité va à l'opérateur, et celui-ci doit voir le dégradé même sur
les méthodes qui savaient déjà le dire à leur appelant.

`health_check()` ne gagne **pas** de champ : il rend déjà `status: "offline"`
exactement quand aucun adaptateur ne s'est déclaré en ligne (`:737`), c'est-à-dire
exactement quand tout routage est dégradé. Un second champ dirait la même chose
deux fois.

### 3. Le contrat de résultat, déclaré une fois

Nouveau module `backend/adapters/inference/result_policy.py`. Pour chaque méthode
du port, une déclaration : un résultat vide est-il une réponse légitime, ou une
panne déguisée ?

**La règle qui gouverne la table** : le défaut d'aujourd'hui est conservé partout
où c'est un remplissage documenté que le consommateur sait interpréter ; on bascule
en panne uniquement là où la valeur vide n'est utilisable par **aucun**
consommateur.

| Méthode | Vide = panne | Défaut si épuisé | Pourquoi |
| --- | --- | --- | --- |
| `get_text_embedding` | **oui** | — | vecteur vide → voisins arbitraires |
| `get_image_embedding` | **oui** | — | déjà le cas (`:562`), désormais appliqué dans la boucle |
| `get_text_embedding_clip` | **oui** | — | idem (`:572`) |
| `get_character_embedding` | **oui** | — | idem (`:582`) |
| `get_multimodal_late_interaction` | **oui** | — | multi-vecteur vide inexploitable |
| `process_manga_page` | **oui** | — | déjà le cas (`:654`) |
| `translate_manga_page` | **oui** | — | déjà le cas (`:666`) |
| `inpaint_text_bubbles` | **oui** | — | déjà le cas (`:680`) |
| `transform_image_to_anime` | **oui** | — | URL d'image vide inexploitable |
| `transform_video_to_anime` | **oui** | — | idem |
| `generate_image_description` | **oui** | — | une description vide, réencodée, donne un vecteur de bruit |
| `generate_video_description` | **oui** | — | idem |
| `generate_soundscape` | **oui** | — | pas d'audio |
| `clone_voice` | **oui** | — | pas d'audio |
| `speech_to_speech` | **oui** | — | pas d'audio |
| `estimate_depth` | **oui** | — | pas de carte de profondeur |
| `generate_3d_scene` | **oui** | — | pas de scène |
| `detect_objects` | non | `[]` | « aucun objet trouvé » est une réponse |
| `classify_image` | non | `{}` | conservateur : comportement actuel préservé |
| `visual_rerank` | non | `[]` | l'appelant retombe sur l'ordre d'origine |
| `get_video_temporal_embeddings` | non | `[]` | « aucun segment » est une réponse |
| `localize_video_actions` | non | `[]` | « action absente » est une réponse |
| `get_diagnostics` | non | `{}` | XAI optionnel, se dégrade proprement |
| `calculate_uncertainty` | non | `{}` | idem |
| `calculate_visual_similarity` | non | `0.0` | voir la note sur la vacuité ci-dessous |
| `moderate_content` | non | `{"is_safe": True}` | remplissage **délibéré et documenté** : `inference_port.py:15-24` explique que l'absence de clé `source` signale une preuve manquante, et `GuardrailService._is_model_verdict` s'en sert pour refaire le contrôle. Ne pas y toucher. |
| `rerank_documents` | non | `[0.0] * len(documents)` | l'appelant exige une liste de même longueur ; défaut et `logger.warning` d'épuisement (`:795`) inchangés |

**La vacuité se teste sur la taille, pas sur la vérité** :

```python
def _is_empty(value: Any) -> bool:
    return value is None or (isinstance(value, Sized) and len(value) == 0)
```

`not value` serait faux ici : `calculate_visual_similarity` peut légitimement
rendre `0.0` — « ces deux choses ne se ressemblent pas » est une réponse, pas un
vide. `_is_empty` couvre `[]`, `{}`, `""`, `b""` et laisse passer `0.0`.

### 4. `_attempt` — un seul classement des issues

```python
def _attempt(
    self, adapter, method_name, args, kwargs,
    *, empty_is_failure: bool, validate=None,
) -> Outcome
```

`empty_is_failure` est **obligatoire et par mot-clé** dans le code livré : la
lecture de la table (`method_name in EMPTY_IS_FAILURE`) appartient à l'appelant,
pas à `_attempt`. Un défaut implicite y aurait réintroduit exactement le silence
que ce chantier supprime — un appelant distrait aurait traité un vide comme une
réponse sans que rien ne le signale.

Chronomètre, appelle, et classe l'issue en une seule place :

- **succès** : résultat non vide (au sens de `_is_empty`) et `validate` satisfait ;
- **capacité absente** : `InferenceNotImplementedError` / `NotImplementedError` →
  `logger.debug`, moteur suivant, **aucun** `obs_service.log_error` — défaut n°2
  clos, dans les six chemins et non plus dans un seul ;
- **vide** : `_report_failure` seulement si la table déclare la méthode fatale ;
- **exception** : `_report_failure`, moteur suivant.

`validate` est le crochet optionnel pour `rerank_documents`, seul cas ayant une
validation propre (`len(scores) == len(documents)`, `:779`). Il doit rester
**dans** la boucle : un score de mauvaise taille doit faire tomber sur le moteur
suivant, comme aujourd'hui.

**Correction apportée pendant la tâche 5 — le pilote générique n'est pas
`_fallback_call`, c'est `_fallback_outcome`.** Le design d'origine faisait de
`_fallback_call` à la fois la mécanique (parcourir les moteurs) et la politique
(lever, ou rendre un défaut), avec `rerank_documents` et `generate_structured`
comme appelants. Impossible en l'état : ces deux méthodes ont chacune leur
propre politique d'épuisement — un `[0.0] * len(documents)` pour l'une, une
`InferenceError` au message propre pour l'autre — et un `_fallback_call` qui
lève ou comble tout seul leur aurait fait **perdre la cause** de l'échec.

D'où deux niveaux dans le code livré :

- `_fallback_outcome(method_name, *args, validate=None, **kwargs) -> Outcome` :
  mécanique pure, sans politique. Parcourt les moteurs rendus par `_route`, lit
  `method_name in EMPTY_IS_FAILURE` pour le passer à `_attempt`, et rend
  `Outcome(ok=True, value=...)` dès qu'un moteur sert, sinon
  `Outcome(ok=False, error=<DERNIÈRE erreur de la chaîne>)`.
- `_fallback_call(...)` : habillage de politique, mince, par-dessus le
  précédent. Sur `ok=False`, il lève `InferenceError` avec l'indice de
  `FAILURE_HINT` **et** `outcome.error` pour les méthodes de `EMPTY_IS_FAILURE`,
  et rend `default_for(method_name)` pour les autres.

`rerank_documents` et `generate_structured` appellent donc `_fallback_outcome`
**directement**, et composent leur message d'épuisement avec `outcome.error`.
C'est tout l'intérêt de la séparation : la cause sous-jacente survit jusqu'au
message rendu à l'opérateur au lieu d'être remplacée par un « tous les moteurs
ont échoué » sans cause. Les vingt-quatre autres méthodes de façade passent par
`_fallback_call`.

`generate`, `stream_generate` et `astream_generate` gardent leur corps — les
sémantiques générateur / générateur async sont réellement différentes — mais
partagent `_route`, `_report_failure` et le calcul de kwargs.

### 5. `call_conventions.py` — la signature calculée une fois

```python
def optional_kwargs(adapter, method_name: str, **candidates) -> dict
```

(Le nom `call_kwargs` de la première rédaction n'a jamais existé dans le code :
le module expose `optional_kwargs`.)

Rend les kwargs que cette méthode accepte réellement, avec un cache dont la clé
est la **fonction non liée** (`getattr(type(adapter), method_name, None)`).

**Piège à ne pas rater** : quand la fonction n'est pas résolvable — un `Mock`, un
attribut posé sur l'instance — on retombe sur un `inspect.signature` en direct,
sans cache.

**Correction au motif donné ici** (vérifié le 2026-08-10) : ce ne sont **pas**
les `Mock` que protège cette absence de cache. `unittest.mock` fabrique une
sous-classe par instance — `type(MagicMock()) is not type(MagicMock())` — donc
une clé sur `type(adapter)` ne les ferait jamais partager une entrée. Le cas
réellement empoisonnable est **deux instances de la même vraie classe**, chacune
portant `generate` sur l'instance : la seconde relirait la signature de la
première et se verrait passer un kwarg qu'elle n'accepte pas. C'est ce que garde
`test_instance_attributes_do_not_share_a_cache_entry`, vérifié par mutation ; la
version « deux `MagicMock` » de ce test était verte dans les deux mondes.

### 6. `brain_api_adapter._post` — un seul point de sortie HTTP

```python
def _post(self, path: str, body: dict, key: str | None = None, *, what: str):
    try:
        res = safe_http_request("POST", f"{self.api_url}{path}",
                                json=body, headers=self._get_headers())
        res.raise_for_status()          # <- absent partout aujourd'hui
        data = res.json()
        return data if key is None else data[key]
    except Exception as e:
        logger.error("BrainAPI %s failed: %s", what, e)
        raise
```

Plus un `_b64(data: bytes) -> str` pour les ~15 encodages. Les méthodes deviennent
`return self._post("/vision/classify", {...}, key="labels", what="Image Classify")`.

`_post` **re-lève tel quel, sans envelopper** :
`tests/adapters/test_brain_api_adapter_extra.py:115` et `:223` attendent le
`RuntimeError` de transport nu. Les trois méthodes vectorielles gardent leur
emballage `InferenceError` + `_checked_vector` au point d'appel — leurs tests
l'exigent aussi (`:278`).

Restent écrites à la main, car elles ne sont pas du même moule : `generate`
(usage + mapping des logprobs), `stream_generate` / `astream_generate`
(`httpx.stream`), les trois vectorielles, `moderate_content` (repli sur `super()`),
`generate_sprite`, `health_check`, `generate_structured`.

## Ce qui change de comportement

Liste exhaustive — tout le reste est à comportement constant.

1. Un moteur dégradé/offline ne reçoit plus de trafic tant qu'un moteur sain sert
   la méthode demandée.
2. Un résultat vide sur les 17 méthodes marquées « panne » fait passer au moteur
   suivant, et lève `InferenceError` si aucun ne sert.
3. `InferenceNotImplementedError` ne produit plus ni `logger.error` ni
   `obs_service.log_error`, dans aucun chemin.
4. Un brain qui répond avec un code non-2xx lève une `httpx.HTTPStatusError`
   portant le code et l'URL, au lieu d'un `KeyError` fortuit.
5. `InferenceMetadata` gagne un champ `degraded: bool = False`.

## Vérification

**Le piège à éviter** : les tests brain existants montent leurs réponses en
`Mock`, donc `mock_res.raise_for_status()` rend un `Mock` et ne lève jamais. Le
garde-fou serait livré **inerte et vert**. Les tests du point 4 utiliseront de
vraies `httpx.Response`, pas des mocks permissifs.

Chaque défaut a son test, écrit rouge d'abord :

| Ce qu'on prouve | État aujourd'hui |
| --- | --- |
| moteur A rend `[]` sur `get_text_embedding` → B est essayé et sert | rouge |
| `detect_objects` rend `[]` → on rend `[]` sans essayer B | vert, à ne pas casser |
| `0.0` de `calculate_visual_similarity` traverse intact | vert, à ne pas casser |
| `moderate_content` épuisé rend `{"is_safe": True}` sans clé `source` | vert, à ne pas casser |
| `InferenceNotImplementedError` sur `generate` → aucun `obs.log_error` | rouge |
| idem sur `rerank_documents` et `generate_structured` | rouge |
| un dégradé + un sain → le dégradé ne reçoit rien | rouge |
| une méthode que seul le dégradé implémente → il la sert quand même | rouge |
| tous dégradés → on sert, `metadata.degraded is True` | rouge |
| `rerank_documents` passe par le registre de capacités | rouge |
| brain 404 avec corps JSON → `HTTPStatusError`, pas `KeyError` | rouge |

**Baseline mesurée le 2026-08-10** dans ce worktree, via le python du `.venv`
principal :

- 357 tests verts sur les suites concernées (fallback ×4, brain ×7, unified ×3,
  google_genai ×2, chain / container / observability) ;
- `tests/adapters/inference` : 12 verts, 1 rouge —
  `test_local_text_adapter.py::test_get_text_embedding_load_failure_raises_inference_error`,
  `ArrowKeyError: Array2DExtensionType already defined`. Artefact connu de
  double-import `datasets` en worktree, pas une régression.

Tout doit rester vert, sauf `tests/adapters/test_fallback_health_ttl.py:117`
(`ordered == [a, b]` devient `[a]`), modifié sciemment.

Barrière finale : le hook pre-push complet
(`pytest -m "not integration" --cov=backend --cov-fail-under=76`) et `ruff` +
`black` lancés depuis `.venv-tools`, jamais `.venv`.

## Le risque assumé

Exclure les moteurs dégradés réduit la disponibilité si les sondes de santé sont
instables : un faux négatif sort un moteur qui marchait. Le filet « plus rien de
sain → on réessaie tout, marqué » est ce qui borne ce risque, et c'est pourquoi
il reste en place plutôt que d'être supprimé.

Le risque symétrique — un moteur *dit* sain mais échoue à chaque appel réel —
est celui que le docstring de `_downgrade_if_model_unserved` documente déjà
(sonde "online", génération 404). L'exclusion stricte de `_route` ne le
détecte pas toute seule : entre deux sondes, ce moteur absorbe tout le trafic
sans repli sur le dégradé. Deux volets bornent cette fenêtre au lieu de la
laisser ouverte pour tout le TTL : `_report_failure` invalide le cache de
santé dès qu'un appel échoue (exception ou résultat vide/`is_error`), donc la
sonde suivante a lieu immédiatement plutôt qu'en fin de TTL ; et le TTL par
défaut (`FALLBACK_HEALTH_TTL_SECONDS`) passe de 30 s à 10 s, pour la partie de
la fenêtre que l'invalidation ne couvre pas (la toute première sonde erronée,
avant le premier appel raté).

## Reliquats à consigner dans le TODO

- `brain_service.py` — 30 routes et ~25 modèles Pydantic du même moule ; toute
  amélioration reste inerte tant que l'image brain n'est pas reconstruite et
  redéployée à la main.
- `google_genai_adapter.py` — bloc `config_args` recopié 3× (`:241`, `:297`,
  `:347`), extraction JSON par regex 6×, alors qu'`unified` a son propre
  `_extract_json_object` : deux extracteurs indépendants.
- `unified_inference_adapter.py` — `stream_generate` / `astream_generate` sont
  des jumeaux de ~100 lignes ; le parsing des logprobs y apparaît 3×.
- Aucune barrière C901 n'existe dans le dépôt : le chiffre de l'audit n'est
  reproduit par aucun outil installé.
