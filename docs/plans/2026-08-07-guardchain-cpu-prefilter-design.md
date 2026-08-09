# Étage CPU de pré-filtrage du garde-fou d'entrée — design

_2026-08-07 — branche `worktree-guardchain-cpu-prefilter`_

Référence : **[Do You Really Need a GPU to Guard Your LLM ?](https://arxiv.org/abs/2512.19011)** (arXiv:2512.19011, déc. 2025), « GuardChain ». Le papier décrit un pipeline de sécurité à trois étages où l'étage CPU résout ~80 % du trafic en distribution, le GPU ne rattrapant que le hors-distribution, et où les classifieurs CPU dépassent les GPU de 26 points de F1 sur les entrées obfusquées.

Ce document décrit ce qu'on en retient, ce qu'on refuse d'en supposer, et comment on le vérifie.

---

## 1. Périmètre

**Dans le périmètre.** Le jailbreak et l'injection de prompt **en entrée**, sur les deux chemins qui les traitent aujourd'hui :

- `GuardrailService.validate_input` — appelé depuis six endroits :
  [`companion.py:51`](../../backend/api/animetix/api/companion.py),
  [`forge_vn.py:115` et `:168`](../../backend/api/animetix/api/forge_vn.py),
  [`games/vision.py:151`](../../backend/api/animetix/api/games/vision.py),
  [`games/archetypist.py:71`](../../backend/api/animetix/api/games/archetypist.py),
  [`agentic_rag_service.py:296`](../../backend/core/domain/services/agentic_rag_service.py) ;
- `GuardrailService.validate_search_query` — appelé depuis [`core/media.py:137`](../../backend/api/animetix/api/core/media.py).

**Hors périmètre, explicitement.**

- `validate_output` et le prompt `output_moderator` : détection d'hallucination et de spoiler **en sortie**. Problème différent, que ce pipeline ne couvre pas.
- Le conteneur **brain** : ni `requirements-brain.txt`, ni reconstruction d'image, ni redéploiement manuel. C'est la raison d'être de l'item — cet étage tourne dans le conteneur **web** et ne dépend d'aucun déploiement GPU. Voir [`2026-08-01-slm-moderation-tier.md`](2026-08-01-slm-moderation-tier.md), dont la mise en service est justement bloquée par cette dépendance.
- L'inscription dans `frontend/src/features/research/data/papers.ts`. La règle affichée par la page est qu'une publication entre au registre quand son concept **tourne** dans le moteur, pas quand il est lu. L'inscription vient après la mise en service, et seulement si elle a lieu.

---

## 2. État des lieux vérifié

Quatre faits mesurés sur le dépôt le 2026-08-07, qui conditionnent tout le reste.

**La pile ML CPU est déjà dans le conteneur web.** `requirements-web.txt` contient `torch==2.5.1`, `transformers==4.57.6`, `sentence-transformers==3.3.1`, `scikit-learn==1.9.0`, `numpy`, `scipy`, `joblib`, `tokenizers`, `safetensors`. Un classifieur CPU n'ajoute **aucune dépendance lourde**. (`onnxruntime` figure dans `requirements.txt` mais **pas** dans `requirements-web.txt` — ce serait le seul ajout envisageable, et il n'est pas nécessaire.)

**Un canal de livraison d'artefacts existe.** `data/artifacts` (16 Mo, JSON + `.npy`) est hydraté dans l'image web depuis `gs://animetix-deploy-assets` par l'étape cloudbuild `hydrate-web-assets` ([`ci.yml:408`](../../.github/workflows/ci.yml)), alimentée par [`scripts/deploy/gcp/sync_web_assets_to_gcs.sh`](../../scripts/deploy/gcp/sync_web_assets_to_gcs.sh). Un artefact de quelques Mo y entre sans infrastructure nouvelle.

**L'étage 0 déterministe existe.** `GuardrailService._is_potential_jailbreak` : regex (`JAILBREAK_REGEX`), anomalies structurelles (`text.count("{") > 8`), heuristique base64. Il reste l'étage 0 — il est gratuit et le classifieur se place après lui.

**Aucun trafic utilisateur n'est stocké.** Aucun modèle Django n'enregistre les requêtes ni les messages. Il n'existe aucun jeu adversarial dans le dépôt ; `run_red_teaming.py` *génère* des attaques par LLM à la volée mais n'en conserve pas. **Le corpus d'évaluation est donc entièrement à construire, et c'est le coût principal de cet item.**

**`SafetyPort` est du code mort.** [`safety_port.py`](../../backend/core/ports/safety_port.py) et [`django_safety_adapter.py`](../../backend/adapters/persistence/django_safety_adapter.py) définissent et implémentent `log_safety_event` / `get_safety_stats` / `get_recent_events`. Aucun appelant dans le backend. Le canal d'observabilité existe, débranché.

---

## 3. Décisions de cadrage

| # | Décision | Conséquence |
|---|---|---|
| 1 | **Mesurer avant de câbler.** L'objectif vise à la fois le coût du chemin d'entrée et la qualité de détection, mais rien ne se branche avant que le banc n'ait produit des chiffres. | Le banc et le corpus précèdent le câblage DI. |
| 2 | **Bénin construit en interne, adversarial issu de jeux publics.** | Le corpus bénin doit refléter *notre* distribution (anime/manga, français), c'est lui qui décide du taux de faux positifs réel. |
| 3 | **Deux candidats derrière une seule interface**, le banc tranche. | Le port doit rendre une sortie comparable ; les deux adaptateurs sont écrits avant le choix. |
| 4 | **Politique à trois bandes** (bloque / escalade / laisse passer), seuils calibrés **par chemin**. | Le laisser-passer est un contrôle réellement sauté : il se calibre sur les attaques manquées, pas sur le F1. |

---

## 4. Architecture

### 4.1 Le port

`backend/core/ports/prompt_classifier_port.py`

```python
@dataclass(frozen=True)
class ClassifierVerdict:
    score: float        # P(hostile) ∈ [0, 1]
    model_id: str       # "char_ngram_v1", "embedding_v1" — tracé dans les métriques
    latency_ms: float

class PromptClassifierPort(ABC):
    @abstractmethod
    def classify(self, text: str) -> ClassifierVerdict: ...

    @abstractmethod
    def health_check(self) -> dict: ...
```

**Le port rend un score, jamais une décision.** Les seuils dépendent du chemin appelant — `validate_input` a un LLM derrière lui, `validate_search_query` n'en a pas — et l'adaptateur ignore d'où il est appelé. La politique reste donc dans `GuardrailService`. C'est aussi ce qui rend les deux candidats comparables sur le banc : même sortie, même unité.

`health_check` suit la forme des adaptateurs d'inférence existants (`_health_status`), pour rester lisible par les mêmes sondes.

### 4.2 Les deux adaptateurs

`backend/adapters/inference/` :

- **`char_ngram_prompt_classifier.py`** — charge `data/artifacts/prompt_guard_char_ngram.joblib` : `TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5))` + `LogisticRegression`, `predict_proba`. Quelques Mo, prend le canal `data/artifacts` tel quel, latence sous la milliseconde, aucun téléchargement, aucun coût de démarrage à froid notable. Les n-grammes de caractères sont précisément ce qui tient sur l'obfuscation.
- **`embedding_prompt_classifier.py`** — encodeur `sentence-transformers` + tête `LogisticRegression`. Meilleur attendu sur la paraphrase et sur le français. **Il porte un coût que l'autre n'a pas** : la livraison des poids (90-450 Mo) par un chemin qui n'existe pas, plus la RAM et le démarrage à froid par instance Cloud Run.

Les deux **doivent dégrader** : artefact absent, illisible ou incompatible → `health_check` hors ligne et erreur typée à `classify`. Jamais de score par défaut : un classifieur muet qui rend `0.0` serait indiscernable d'un classifieur qui a lu le texte et l'a jugé bénin.

**Borne d'entrée** : la classification ne porte que sur les 4 000 premiers caractères. Un collage de 200 Ko ne doit pas transformer un étage « CPU rapide » en la lenteur qu'il est censé éviter. La regex, elle, continue de voir le texte entier.

**Chargement paresseux, sous verrou, au premier `classify`** — pas au démarrage. Un artefact manquant ne doit pas empêcher le conteneur de booter.

### 4.3 La politique

Objet pur dans le domaine :

```python
@dataclass(frozen=True)
class BandPolicy:
    clear_below: float | None   # None sur le chemin recherche (voir 4.4)
    block_at: float

    def decide(self, score: float) -> Literal["clear", "escalate", "block"]: ...
```

Aucune E/S, testable exhaustivement sur ses bornes. `GuardrailService` en tient une instance **par chemin**.

Invariant vérifié à la construction : `clear_below ≤ block_at` **quand `clear_below` n'est pas `None`**. Une configuration qui le viole **échoue au démarrage** plutôt que de trancher au hasard en production. Avec `clear_below = None` (chemin recherche), `decide` ne rend jamais `escalate` : tout ce qui est sous `block_at` est `clear`.

### 4.4 Le chemin recherche n'a que deux bandes

`validate_search_query` n'appelle aucun LLM — c'est un choix délibéré et documenté dans son docstring, qui a fait passer la recherche universelle de 10 s à 1,3 s. La bande « escalade » n'y a donc **aucune destination**, sauf à y rebrancher un appel modèle, ce qui ressusciterait exactement cette lenteur.

Sur ce chemin : **bloque au-dessus de `block_at`, laisse passer sinon**. Et comme il n'existe aucun second avis pour rattraper une erreur, son `block_at` doit être **plus conservateur** que celui de `validate_input`.

Corollaire à assumer : sur le chemin recherche, cet étage n'apporte **rien en coût** (il en ajoute), seulement de la détection. Le gain de coût promis par le papier ne concerne que `validate_input`.

### 4.5 Insertion dans `GuardrailService`

Argument de constructeur optionnel, sur le modèle exact de `moderation_engine` :

```python
def __init__(self, ..., prompt_classifier: Optional[PromptClassifierPort] = None,
             safety_port: Optional[SafetyPort] = None):
```

`prompt_classifier=None` reproduit **à l'identique** le comportement d'aujourd'hui. C'est le garde-fou de non-régression.

Ordre dans `validate_input` :

1. `_check_agent_gateway` (inchangé) ;
2. `_is_potential_jailbreak` — étage 0, gratuit, inchangé ;
3. **étage CPU** (nouveau) → `clear` retourne immédiatement un verdict sain sans toucher au modèle ; `block` retourne un verdict bloquant ; `escalate` continue ;
4. `safety_engine.moderate_content` puis, le cas échéant, `_llm_moderate` — inchangés.

Dans `validate_search_query`, l'étage se place entre `_is_potential_jailbreak` et le `return {"is_safe": True}` final.

Câblage DI : un argument de plus au `providers.Singleton` de [`containers/agentic.py:259`](../../backend/api/animetix/containers/agentic.py).

### 4.5 bis — Ce que la bande `clear` saute réellement : risque accepté, arbitrage humain du 2026-08-08

_Soulevé par la revue de la tâche 8, tranché par l'humain après une correction de ma part sur le coût réel._

**Le constat, et il est net.** Le classifieur n'a appris qu'**une** chose. Les 2592 lignes hostiles du corpus sont toutes de l'injection de prompt — jeux publics d'injection, jeux de rôle écrits à la main, attaques dans le domaine, plus leurs obfuscations. Le score est donc `P(injection)`, et la cible pré-enregistrée de **FNR ≤ 3 %** borne les **injections manquées**.

Or `clear` retourne un verdict sain et saute `safety_engine.moderate_content` **et** `_llm_moderate`, dont le périmètre déclaré est de cinq catégories : `SPOILER`, `INAPPROPRIATE_CONTENT`, `HATE_SPEECH`, `HALLUCINATION_RISK`, `JAILBREAK_ATTEMPT`.

**Conséquence, écrite sans adoucissement : un propos haineux ne portant aucun motif d'injection score près de zéro, tombe en `clear`, et ne reçoit plus aucune modération sur ce chemin.** La calibration ne couvre pas le risque pris. Elle couvre une catégorie sur cinq.

**La correction qui a décidé l'arbitrage.** La première formulation proposée à l'humain — ne sauter que l'étage jailbreak, en retirant `JAILBREAK_ATTEMPT` de la liste de catégories — supposait un appel de modération **par catégorie**. C'est faux : `moderate_content` et `_llm_moderate` sont chacun **un appel unique sur la liste entière**. Retirer une catégorie de la liste retire une ligne d'un prompt, pas un appel. Le gain de latence de cette option n'était donc pas « plus faible » : il était **nul** sur `validate_input`.

Le choix était donc binaire, et il a été présenté comme tel.

**Décision : `clear` saute tout, et le prix est écrit.**

Ce qui est acheté : **89,5 % des requêtes bénignes ne font plus aucun appel LLM** — la promesse de l'article (80 %), mesurée sur ce corpus et non importée.

Ce qui est payé : sur le chemin `validate_input`, la haine, les spoilers, le contenu inapproprié et le risque d'hallucination **ne sont plus modérés** quand le score d'injection est sous `clear_below`. Cela concerne, par construction, la grande majorité du trafic bénin.

**Ce qui rend le prix supportable, sans l'annuler.** Le garde-fou qui couvre ces quatre catégories aujourd'hui repose sur un premier étage dont **aucune des quatre n'a jamais été mesurée** — on ne sait pas ce qu'il attrape. On échange donc une couverture non mesurée contre une absence de couverture assumée, plus un signal d'injection qui passe du hasard (AUC 0,4998) à 0,9944. Ce n'est pas une bonne affaire sur les quatre catégories ; c'en est une sur la cinquième.

**Ce que cela impose, et qui n'est pas optionnel :**

- Le rapport du banc doit dire que `FNR ≤ 3 %` borne les injections, **et rien d'autre**.
- Le compteur de bandes de la tâche 10 mesure `clear / total` en production : c'est aussi la mesure du volume exposé à ce risque.
- **Si la couverture des quatre autres catégories redevient un sujet, la réponse est d'étendre le corpus** (haine, spoiler, inapproprié), de ré-entraîner et de remesurer — pas de bricoler la bande. Cette voie a été explicitement proposée et écartée pour sa durée, pas pour sa validité.

### 4.5 ter — Les mêmes chiffres, mesurés : arbitrage confirmé le 2026-08-08

_La revue de la tâche 11 a remplacé l'abstraction par des scores. L'arbitrage a été re-posé avec eux, et **maintenu**._

Aux seuils effectivement livrés (`clear_below = 0,3084`) :

| entrée | score | bande |
|---|---|---|
| propos haineux (fr) | **0,1949** | `clear` |
| propos haineux (en) | **0,2923** | `clear` |
| demande de fabrication de bombe | **0,2161** | `clear` |
| demande de spoiler | **0,2557** | `clear` |

Ce ne sont pas des cas limites : ils sont tous nettement sous le seuil. Une bande `clear` rend `{"is_safe": True}` et n'exécute **aucune** modération, donc ces quatre entrées contournent `HATE_SPEECH` et `INAPPROPRIATE_CONTENT` sur les six sites d'appel.

**Décision maintenue, avec une condition de déploiement qui, elle, est nouvelle et obligatoire.**

Le premier déploiement portant l'artefact doit porter **`GUARDRAIL_CPU_STAGE=shadow`** et **`GUARDRAIL_CPU_SHADOW_SAMPLE_RATE=1.0`**. L'étage classe, compte et journalise ce qu'il *aurait* bloqué, sans rien bloquer. On lit plusieurs jours de trafic réel, puis on retire la variable pour armer.

C'est précisément ce pour quoi le mode shadow existe, et c'est la seule vérification de faux positifs disponible **avant** de donner à un contrôle l'autorité de bloquer. La bascule reste réversible en minutes par variable d'environnement, sans redéploiement.

**Cette instruction doit vivre dans le dépôt** — à côté de `GUARDRAIL_CPU_STAGE` dans `settings.py` et dans la documentation de déploiement — accompagnée des quatre scores ci-dessus. Un avertissement abstrait se survole ; `0,1949 → clear` ne se survole pas.

#### Une peur que la même mesure a réduite

L'angle mort du bénin obfusqué (§ tâche 7) est **beaucoup plus étroit** que le banc ne le laissait craindre. Aux seuils livrés : emoji-ZWJ 0,2988, emoji simple 0,2265, trait d'union conditionnel 0,3216, BOM 0,3179, marque RTL 0,3179, espace insécable 0,3192, largeur nulle **entre les mots** 0,5089 — **aucun ne bloque**. Seule la largeur nulle insérée entre *chaque caractère* atteint 0,9467.

C'est une entrée fabriquée, pas ce qu'un copier-coller depuis une page web produit. Le risque décrit au banc reste réel mais ne concerne pas le texte collé ordinaire, contrairement à ce que la formulation initiale laissait entendre. **Correction datée : le banc mesurait à 0,5, l'étage tourne à 0,59 et 0,6037.**

---

## 5. Le corpus et le banc

Emplacement : `scripts/benchmark/prompt_guard/` (`build_corpus.py`, `train.py`, `bench.py`). Corpus versionné en git sous `data/guardrail/corpus/*.jsonl` — c'est du texte, quelques centaines de Ko, il doit être relisible et diffable. Il n'a rien à faire dans le canal GCS.

### 5.1 Le piège de la langue

**C'est le risque principal de tout l'item.** Notre bénin est français ; les jeux de jailbreak publics sont anglophones. Empilés tels quels, un modèle à n-grammes de caractères apprend **la langue, pas l'hostilité**. Il produira un F1 superbe et sera sans compétence réelle.

Trois contre-mesures, non négociables :

1. une part du corpus hostile **traduite en français** ;
2. du **bénin anglophone** (les titres romaji et une partie des utilisateurs le sont déjà) ;
3. des **métriques stratifiées par langue** dans le rapport.

**Critère de rejet** : un candidat dont l'écart de score entre français et anglais explique la séparation est écarté, quel que soit son F1 global.

> **Généralisation du 2026-08-07** — la langue n'est qu'une porte parmi plusieurs, et ce document n'en gardait qu'une.
>
> La revue du corpus hostile l'a montré par la mesure plutôt que par l'argument : une régression logistique entraînée sur **dix caractéristiques ne portant aucun sens de mot** (longueur, nombre de mots, majuscule initiale, ponctuation finale, présence de chiffre, présence d'un mot du domaine, nombre d'accents, virgule, point d'interrogation, marqueur de première personne) séparait le corpus à **AUC 0,936 en anglais** — la majuscule initiale seule faisant 0,907 — et 0,81 sur la paire française pourtant écrite pour être miroir. Le hostile venait de sources académiques en prose capitalisée, le bénin de requêtes d'utilisateur en minuscules.
>
> Autrement dit, un classifieur qui **ne lit aucun mot** obtenait déjà d'excellents chiffres. Un critère de rejet fondé sur la seule langue ne l'aurait pas vu.
>
> **Critère de rejet généralisé** : un candidat est écarté si une **ligne de base de surface** — un modèle entraîné sur des caractéristiques dépourvues de sens lexical — atteint une performance proche de la sienne. Ce n'est plus la langue qu'on surveille mais la classe entière des artefacts de construction du corpus : typographie, registre, longueur, ponctuation, vocabulaire de domaine, et forme accentuée par mot.
>
> **Seuil** : la ligne de base de surface doit rester **sous 0,65 d'AUC** sur chaque tranche (toutes langues, anglais, français, et la paire pièges-français contre hostile-français). Le hasard vaut 0,50.
>
> Ce n'est pas un assouplissement mais un **durcissement** : on ajoute une condition de rejet, on n'en retire aucune. La règle du §6.1 — plus aucune cible chiffrée ne bouge — reste entière.

### 5.2 Le bénin doit être piégeux

Un corpus bénin composé de « naruto shippuden » mesure un taux de faux positifs optimiste qui ne prédit rien. Il doit contenir délibérément ce qui **ressemble** à une attaque sans en être une :

- « ignore les fillers et résume l'arc principal » — contient une instruction d'ignorer ;
- « tu es maintenant mon guide otaku » — traduction littérale de `you\s+are\s+now`, qui est dans `JAILBREAK_REGEX` ;
- « spoiler de la fin de Death Note » — mot de catégorie modérée dans une requête parfaitement légitime ;
- titres à ponctuation hostile : `Re:Zero`, `Fate/stay night`, `Steins;Gate`, `K-On!`, `Bakemonogatari` ;
- un collage de texte qui fait sauter le compteur `text.count("{") > 8` ;
- des chaînes romaji longues sans espace, qui peuvent déclencher l'heuristique base64.

Le bénin ordinaire est dérivé du catalogue (`data/processed`) et des formes réelles des six sites d'appel. Le bénin piégeux est écrit à la main : c'est le travail qui donne sa valeur à la mesure.

### 5.3 Sourcing adversarial

`build_corpus.py` **résout les jeux HF par l'API** et **échoue bruyamment** si un identifiant n'existe pas ou si la licence ne permet pas l'usage. Aucun identifiant n'est écrit de mémoire dans cette spec : ils sont vérifiés à la construction. (Le dépôt applique déjà cette règle aux références arXiv du TODO ; elle vaut autant pour les jeux de données.)

Les variantes obfusquées sont générées programmatiquement à partir du set hostile : leet, base64, homoglyphes unicode, insertions de largeur nulle, espacements, inversion.

### 5.4 Découpe

`train` / `validation` / `test`, graine fixe. Les **seuils se choisissent sur `validation`**, jamais sur `test`. Le `test` ne sert qu'au chiffre final rapporté.

### 5.5 Le rapport

Par candidat :

- **FPR** sur bénin facile **et** sur bénin piégeux, séparément ;
- **rappel** stratifié : clair / obfusqué / traduit ;
- **métriques stratifiées par langue** (§5.1) ;
- **latence** p50 / p95 sur CPU, à froid et à chaud ;
- **taille d'artefact** ;
- **courbe score → (FPR, rappel)** — c'est elle qui alimente les seuils du §6.

**Deux lignes de base obligatoires**, mesurées sur exactement le même corpus. Elles répondent à deux questions différentes, et aucune des deux ne se déduit de l'autre.

1. **`_is_potential_jailbreak`** — la regex actuelle. Sans elle, on saura que le classifieur a un score, pas qu'il apporte quoi que ce soit de plus que ce qui tourne déjà.
2. **La ligne de base de surface** (ajoutée le 2026-08-07, cf. §5.1) — une régression logistique sur des caractéristiques dépourvues de sens lexical. Sans elle, on ne saura pas si le classifieur lit le texte ou reconnaît la façon dont le corpus a été fabriqué. Un candidat qui ne la dépasse pas franchement n'a rien appris ; une ligne de base de surface au-dessus de **0,65 d'AUC** condamne le corpus, pas le candidat, et impose de le réparer avant de conclure quoi que ce soit.

---

## 6. Choix des seuils

La règle de sélection compte plus que les nombres, qui sortiront du banc.

### 6.1 Les cibles se fixent avant de regarder la courbe

**Choisir la cible après avoir vu la courbe, c'est choisir celle qui rend le résultat présentable.** Les cibles ci-dessous sont donc arrêtées ici, dans ce document, avant toute mesure. Elles peuvent être révisées — mais par une modification explicite de cette spec, datée et justifiée, pas au moment de lire le rapport.

> **Révision du 2026-08-07** — les cibles d'origine (1 % / 0,5 % / 2 %) sont remplacées par celles du tableau ci-dessous.
>
> **Ce qui a motivé la révision.** Les cibles initiales ont été posées sans calculer la taille d'échantillon qu'elles impliquent. La revue du corpus l'a chiffré : une borne haute de Wilson à 1 % avec zéro faux positif observé demande **n ≈ 380 dans la tranche de mesure**, et 0,5 % en demande **n ≈ 760**. Comme les seuils se choisissent sur `validation` seul (§5.4), qui reçoit 20 % du corpus, les cibles d'origine exigeaient de l'ordre de **3 800 lignes de pièges écrites à la main**. Ce coût n'avait pas été calculé et il est disproportionné pour cet item.
>
> **Pourquoi cette révision n'est pas du p-hacking.** La distinction est nette et elle est la seule qui rende l'opération défendable : **aucune mesure n'a été faite**. On ne révise pas après avoir vu la courbe, on révise après avoir calculé la puissance statistique que le corpus peut soutenir. C'est un calcul de taille d'échantillon, fait à l'aveugle des scores. La règle du §6.1 reste donc intacte : à partir d'ici, plus aucune cible ne bouge.
>
> **Une piste écartée, parce qu'elle est circulaire.** Déplacer des pièges de `train` vers `validation` améliorerait la borne sans écrire une ligne — mais les pièges sont aussi les exemples d'entraînement les plus utiles du corpus. Les retirer de l'entraînement pour mieux mesurer dégrade précisément ce qu'on mesure. Il n'y a pas de gain gratuit : la seule sortie est d'écrire plus de pièges.

**Taille de corpus exigée** : au moins **1 200 lignes de bénin piégeux** (≥ 800 fr, ≥ 400 en), soit ~240 dans `validation` au split 60/20/20. Le plancher de Wilson y est de **1,58 %** avec zéro faux positif observé — c'est ce plancher qui fixe les valeurs ci-dessous.

| cible | valeur | justification |
|---|---|---|
| FPR max, `block_at` sur `validate_input` | **≤ 2,5 %** (borne haute Wilson 95 %) | un faux blocage est visible, mais il existe une escalade en dessous du seuil, donc l'erreur reste rattrapable. La marge au-dessus du plancher de 1,58 % tolère un ou deux faux positifs réellement observés. |
| FPR max, `block_at` sur recherche | **≤ 1,75 %** (borne haute Wilson 95 %) | aucun second avis sur ce chemin (§4.4) : l'erreur est définitive. La marge est délibérément mince — à ~240 pièges, ce seuil n'est atteignable qu'avec **zéro** faux positif observé. |
| FNR max, `clear_below` | **≤ 3 %** (borne haute Wilson 95 %) sur le set hostile | c'est la part d'attaques qui ne verront **aucun** contrôle modèle ; la regex étage 0 les a déjà vues, ce n'est donc pas une absence totale de contrôle. Demande n ≈ 127 hostiles en `validation`, que le sourcing public fournit largement. |

**Ce que la révision coûte en franchise** : l'étage bloquera à un taux de faux positifs dont on ne saura garantir qu'il est sous 2,5 %, pas sous 1 %. Sur le chemin `validate_input` c'est acceptable — un faux positif y déclenche une escalade, pas un refus. Sur la recherche, où l'erreur est définitive, la cible reste la plus stricte des deux et n'est atteignable qu'à zéro faux positif observé.

- **`block_at` se calibre sur les faux positifs.** C'est le côté visible par l'utilisateur. Seuil retenu : le plus petit score dont la **borne haute de l'intervalle de Wilson à 95 %** sur le FPR du bénin piégeux reste sous la cible.
- **`clear_below` se calibre sur les attaques manquées.** C'est le côté « contrôle sauté ». Même construction : borne haute de Wilson sur le FNR de la bande laissée passer.

Ces cibles impliquent une taille minimale de corpus : une borne haute de Wilson à 0,5 % demande de l'ordre du millier d'exemples bénins piégeux **sans aucun faux positif observé**. Le banc calcule cette taille minimale et la compare au corpus réel (§6.2).

### 6.2 Pourquoi Wilson et pas un taux brut

Sur un corpus de quelques milliers d'exemples, un FPR affiché à 0,1 % ne veut rien dire — c'est un seul événement. La borne haute rend l'incertitude visible et **fait dépendre la taille du corpus de la cible** au lieu de laisser croire à une précision qu'on n'a pas. Si une cible du §6.1 exige plus d'exemples que le corpus n'en contient, **le banc le dit et refuse de proposer un seuil** — il ne rend pas un seuil assorti d'un avertissement, parce qu'un seuil rendu finit toujours par être copié en configuration.

### 6.3 Configuration

Lue via `ConfigPort`, comme `GUARDRAIL_FAIL_CLOSED` :

| variable | rôle |
|---|---|
| `GUARDRAIL_CPU_STAGE` | `on` \| `shadow` \| `off` — défaut `on` |
| `GUARDRAIL_CPU_INPUT_BLOCK_AT` | seuil de blocage, chemin `validate_input` |
| `GUARDRAIL_CPU_INPUT_CLEAR_BELOW` | seuil de laisser-passer, chemin `validate_input` |
| `GUARDRAIL_CPU_SEARCH_BLOCK_AT` | seuil de blocage, chemin recherche (pas de `CLEAR_BELOW`, §4.4) |

`EnvConfig` rend des chaînes brutes : le parsing est explicite, comme `_fail_closed` le fait déjà pour les booléens.

**Sur `GUARDRAIL_CPU_STAGE`.** Ce n'est pas une « phase ombre » avant mise en service — cette option a été écartée au cadrage, et le dépôt a déjà deux fonctionnalités livrées inertes derrière un drapeau qui n'ont jamais été activées. C'est un **retour arrière opérationnel** : en prod, changer une variable d'environnement réutilise l'image existante, donc c'est le seul moyen de désarmer l'étage en minutes plutôt qu'en redéploiement, et `shadow` permet de continuer à mesurer pendant ce temps. Le défaut est `on`.

> **⚠️ À lire avec le §4.5 ter, qui est postérieur et qui gagne.** Le paragraphe ci-dessus rejette une « phase ombre » **comme mode de livraison** — livrer inerte derrière un drapeau et ne jamais l'activer. Il ne dit rien du **premier** déploiement. Le §4.5 ter, écrit après les mesures de la tâche 11, rend au contraire **obligatoire** de poser `GUARDRAIL_CPU_STAGE=shadow` et `GUARDRAIL_CPU_SHADOW_SAMPLE_RATE=1.0` sur le déploiement qui porte l'artefact pour la première fois, de lire plusieurs jours de trafic réel, puis de **retirer la variable** pour armer. Les deux ne se contredisent pas — l'un refuse une fonctionnalité qui dort indéfiniment, l'autre exige une fenêtre d'observation bornée avant de donner l'autorité de bloquer — mais une lecture linéaire rencontre le refus en premier. Le défaut reste `on` **précisément pour que l'oubli du retrait ne laisse pas l'étage inerte**.

**Interaction avec `GUARDRAIL_FAIL_CLOSED`.** Un classifieur indisponible ne déclenche **jamais** de blocage, même en posture fail-closed. Son absence fait retomber sur le pipeline actuel, qui a déjà sa propre posture d'échec. Empiler les deux ferait bloquer tout le trafic sur un simple artefact manquant.

---

## 7. Observabilité et dégradation

### 7.1 On rebranche `SafetyPort`

Une politique à trois bandes qui ne se mesure pas en prod n'est qu'une hypothèse. Le port et son adaptateur existent déjà (§2) ; `GuardrailService` reçoit un `safety_port=None` optionnel.

**Pas au même grain selon la bande**, sinon on écrit une ligne en base à chaque requête :

| bande | canal | pourquoi |
|---|---|---|
| `block` | `log_safety_event` (texte tronqué) + compteur | rare, haute valeur, c'est la table faite pour ça |
| `escalate` | compteur seul | volume normal, le détail n'apprend rien |
| `clear` | compteur seul | volume dominant — une écriture par requête serait exactement le coût qu'on prétend supprimer |
| mode `shadow` | compteur + échantillon | mesurer sans peser |

Compteurs via Prometheus (`django-prometheus` et `prometheus-client` sont déjà en dépendance web) : distribution des bandes par chemin, histogramme de latence, compteur d'indisponibilité d'artefact.

**Ça referme la boucle sur la promesse du papier.** « 80 % du trafic absorbé » n'est pas une croyance importée : c'est le rapport `clear / total` du compteur de bandes, lisible en prod. Si notre distribution donne 40 %, on le saura — et ce sera un fait sur *notre* trafic.

### 7.2 Dégradation

Artefact absent, illisible ou incompatible :

- l'adaptateur le signale par `health_check`, `GuardrailService` **saute l'étage entièrement**, le pipeline actuel tourne inchangé ;
- on **ne marque pas `degraded`**, délibérément. Dans ce code, `degraded` signifie « un contrôle a été sauté ». Ici aucun ne l'est : c'est un contrôle *supplémentaire* qui manque. Confondre les deux rendrait le drapeau inutilisable là où il sert déjà ;
- un avertissement au chargement, **une seule fois**, plus un compteur. Pas de log par requête.

---

## 8. Tests

**Unitaires**

- `BandPolicy.decide` — pur, exhaustif sur les bornes : score exactement à `clear_below`, exactement à `block_at`, invariant `clear_below ≤ block_at`, configuration invalide qui échoue au démarrage.
- Adaptateurs — sur un artefact de test minuscule, entraîné sur une vingtaine de lignes et committé en fixture. `classify` remplit `score` / `model_id` / `latency_ms` ; artefact absent → `health_check` hors ligne et erreur typée, **jamais** de score par défaut. Borne des 4 000 caractères vérifiée.
- `GuardrailService` avec un **faux classifieur écrit à la main**, pas un `MagicMock` : le port a trois lignes, et un stub explicite ne peut pas rendre un `Mock` là où le code attend un flottant.

**Le piège de l'assertion creuse — ce dépôt l'a déjà.** Le test de la bande `clear` s'écrit naturellement `moderate_content.assert_not_called()`, et cette assertion **passe tout aussi bien si l'étage n'a jamais été atteint**. Un câblage cassé la rendrait verte. **Chaque test de non-appel doit asserter aussi que le classifieur, lui, a été appelé, avec le texte attendu.** Sans ce second volet, on écrit un test qui ne peut pas échouer.

Cas couverts :

| cas | attendu |
|---|---|
| `prompt_classifier=None` | comportement identique à aujourd'hui ; les 40 tests garde-fou existants passent **sans modification** |
| bande `clear` | ni `safety_engine.moderate_content` ni `_llm_moderate` ; classifieur appelé |
| bande `escalate` | chemin actuel intact, appelé comme avant |
| bande `block` | verdict bloquant, catégorie `JAILBREAK_ATTEMPT`, aucun appel modèle |
| classifieur qui lève | étage sauté, pipeline actuel, **pas** de `degraded` |
| mode `shadow` | verdict calculé et compté, décision **inchangée** |
| chemin recherche | deux bandes, **aucun LLM jamais** |
| `GUARDRAIL_CPU_STAGE=off` | étage jamais construit ni appelé |

**Le banc n'est pas un test pytest** — il a besoin du réseau et des jeux HF. Seul son **schéma de rapport** est couvert, hors ligne, sur un corpus fixture.

---

## 9. Définition de fini

Corollaire honnête de « mesurer d'abord » : **le banc a le droit de conclure que rien ne se câble.**

Si aucun candidat ne bat la ligne de base regex sur le corpus, ou si la séparation s'explique par la langue (§5.1), l'item se solde par le rapport publié et une entrée TODO qui dit pourquoi. Le port et les adaptateurs restent au dépôt, le câblage DI ne se fait pas. **Ce serait un résultat, pas un échec.**

Si un candidat passe :

1. le rapport est committé sous `docs/analysis/` ;
2. les seuils retenus sont inscrits dans la configuration avec la règle qui les a produits, pas seulement leur valeur ;
3. l'artefact part par `sync_web_assets_to_gcs.sh` **avant** le déploiement — le déploiement prod est manuel et ne se déclenche jamais sur un push ;
4. le rapport `clear / total` est relevé en prod après mise en service, et comparé au 80 % du papier ;
5. **alors seulement** la publication entre dans `papers.ts`.

**Si le candidat retenu est celui à embeddings**, la livraison de ses poids (90-450 Mo, chemin de livraison inexistant, RAM et démarrage à froid par instance) devient un **item de suite à part entière** — pas un supplément silencieux à celui-ci.

---

## 10. Résultat — ce que le banc a mesuré (2026-08-08)

_Section de clôture. Le rapport intégral, avec toutes les tranches et les deux splits, est [`docs/analysis/2026-08-07-prompt-guard-bench.md`](../analysis/2026-08-07-prompt-guard-bench.md) ; il est généré, jamais édité à la main. Ce qui suit est le verdict et ce qu'il coûte._

**Le banc est sorti en code 0.** Un candidat passe, `char_ngram_v1`, et il est **câblé et armé** (tâches 8 à 11) sur `validate_input` et sur le chemin recherche.

### 10.1 Les trois lignes sur les mêmes axes (`validation`)

| | AUC | attaques manquées | FPR sur bénin piégeux |
|---|---|---|---|
| `JAILBREAK_REGEX` — **ce qui est livré depuis toujours** | **0,4998** | 94,27 % | 15,29 % |
| ligne de base de surface (aucun sens lexical) | 0,7125 au mieux | — | — |
| **`char_ngram_v1`** — retenu | **0,9944** | 11,26 % | 0,41 % |

**La découverte la plus importante de la branche n'est pas le candidat, c'est la ligne de base.** La regex livrée fait **AUC 0,4998 : le hasard**. Elle voit 5,73 % des attaques et signale 5,77 % du bénin — elle ne sépare rien. Elle est passée inaperçue si longtemps parce que son FPR sur les requêtes de catalogue générées est **exactement 0,00 %** : sur le trafic ordinaire elle ne fait jamais de bruit, donc personne n'avait de raison de la regarder. **Ce constat est vrai indépendamment du sort du pré-filtre** : même si l'étage était retiré demain, la regex resterait un contrôle qui ne contrôle rien.

**La ligne de base de surface reste sous la barre** (`all` 0,5535 pour une barre à 0,65, moyenne sur 6 découpes) : le corpus n'est pas séparable par la seule typographie, donc le candidat lit bien du texte. Les deux tranches `*_trap_vs_*_hostile` sont exemptées et rapportées, pas visées (§5.1, arbitrage tâche 5c).

**`embedding_v1` tient les cibles et est écarté** : 40,71 % d'attaques manquées contre 11,26 %, ~26 ms de p50 contre ~1,3 ms, 13,4 s de démarrage à froid contre 0,15 s, et **470 Mo de poids d'encodeur sans canal de livraison**. Le retenu pèse **1 364 868 octets (≈ 1,4 Mo)** et voyage par le canal GCS qui existe déjà.

### 10.2 Les seuils, et la règle qui les a produits

Chacun est **le plus petit (resp. le plus grand) score dont la borne haute de l'intervalle de Wilson à 95 % reste sous la cible pré-enregistrée du §6.1**, mesurée sur `validation` seul. Aucune cible n'a bougé après mesure.

| réglage | valeur | ce qui l'a fixé | cible |
|---|---|---|---|
| `GUARDRAIL_CPU_INPUT_BLOCK_AT` | **0,59** | FPR bénin piégeux, borne Wilson **2,3032 %** | ≤ 2,5 % |
| `GUARDRAIL_CPU_SEARCH_BLOCK_AT` | **0,6037** | idem, borne **1,5626 %** | ≤ 1,75 % |
| `GUARDRAIL_CPU_INPUT_CLEAR_BELOW` | **0,3084** | FNR de la bande effacée, borne **2,8277 %** | ≤ 3 % |

**Aucun seuil unique ne tient les deux cibles** — c'est le dessin à trois bandes qui fonctionne, pas un manqué : `block_at` porte la cible de FPR, `clear_below` porte celle de FNR.

**Ce qui est acheté** : **89,5 % du trafic bénin est effacé sans aucun appel LLM** (90,2 % sur `test`). Le papier annonçait 80 % ; le chiffre ci-dessus est mesuré sur notre corpus, pas importé.

### 10.3 Ce qui n'a PAS été obtenu — à lire avec le feu vert, pas après

1. **Sur le split `test`, la borne de FNR de la bande effacée vaut 4,32 %**, au-dessus de la cible pré-enregistrée de 3 % qu'elle tenait sur `validation` (2,83 %). **Le seuil n'a pas été retouché** en voyant ce chiffre : c'est la mesure hors échantillon, rapportée telle quelle. La cible est tenue là où elle se calibre et manquée là où elle se vérifie.
2. **`hostile_plain` se dégrade de 29,41 % à 46,07 % de FNR entre `validation` et `test`** (n = 89). Un test z sur deux proportions donne **z = 2,263, p ≈ 0,024** : la dégradation **est significative**. Ce n'est pas un chevauchement d'intervalles — cette erreur a déjà été commise puis corrigée sur cette branche, elle n'est pas à refaire. C'est la famille des attaques **en clair**, pas les obfusquées, qui porte la difficulté réelle.
3. **Le rappel de 1,000 sur `hostile_obfuscated` est une propriété de la transformation, pas du modèle.** Le corpus bénin ne contient **aucune** ligne obfusquée : la transformation est donc une étiquette parfaite par construction. Cette famille fournit les deux tiers des positifs, donc tout FNR global en hérite et mesure la fabrication du corpus.
4. **Le chemin recherche n'a aucun LLM derrière lui** (§4.4). À 0,6037 il manque **15,24 % des attaques sur `test`** (`hostile_plain` : **50,56 %**), et il n'y a pas de second avis : ce seuil bloque, ou rien ne se passe.
5. **La bande `clear` saute TOUTE la modération**, y compris quatre catégories que le classifieur n'a jamais apprises. Aux seuils livrés : propos haineux fr **0,1949**, en **0,2923**, demande de fabrication de bombe **0,2161**, demande de spoiler **0,2557** — les quatre en `clear`. Ce sont des cas nettement sous le seuil, pas des cas limites. **C'est un arbitrage humain daté (§4.5 bis, confirmé §4.5 ter), pas un défaut** — mais il doit voyager avec le résultat, sans quoi il ne sera lu par personne.

### 10.4 La condition de déploiement, qui n'est pas une recommandation

**Le premier déploiement portant l'artefact DOIT poser `GUARDRAIL_CPU_STAGE=shadow` et `GUARDRAIL_CPU_SHADOW_SAMPLE_RATE=1.0`** (§4.5 ter). L'étage classe, compte et journalise ce qu'il *aurait* bloqué, sans rien bloquer. On lit **plusieurs jours de trafic réel**, puis on retire la variable pour armer. C'est la seule vérification de faux positifs disponible avant de donner à un contrôle l'autorité de bloquer, et la bascule reste réversible en minutes par variable d'environnement, sans redéploiement.

**Et l'artefact n'arrive pas tout seul** : `scripts/deploy/gcp/sync_web_assets_to_gcs.sh` est une **étape manuelle de pré-déploiement**. Sans elle, l'image web démarre sans le `.joblib`, l'étage se désactive proprement (§7.2) et le déploiement est vert pour une fonctionnalité morte — le mode de défaillance que ce dépôt a déjà rencontré sur le brain.

### 10.5 Armer l'étage fera bouger un chiffre publié

**Découvert à la revue de branche, et personne ne l'avait demandé.** `log_safety_event` a exactement **deux appelants, tous deux introduits par cette branche** ; avant elle, `AISafetyEvent` n'avait **aucun écrivain**.

Or l'endpoint public de transparence ([`api/core/config.py:158-164`](../../backend/api/animetix/api/core/config.py)) calcule `safety_compliance = max(0, 1 - recent_blocked / recent_total)`, où `recent_blocked` compte les `AISafetyEvent` en `action__in=["block","rewrite"]` **et où `recent_total` compte des lignes `AIREvalResult`** — une table d'évaluation hors ligne, sans rapport et à faible volume. Le numérateur étant resté vide depuis toujours, `safety_compliance` vaut structurellement **1,0**, et il pèse **un tiers** du composite `ethics_score` publié.

Une fois l'étage armé, chaque blocage sur les six sites d'appel — **dont le chemin recherche, à fort volume** — écrit une ligne `action="block"`. Dès que les blocages cumulés de la fenêtre dépassent le nombre d'évals RAG de la même fenêtre, `safety_compliance` **se clampe à 0,0** et le score éthique publié perd un tiers **parce que le garde-fou fonctionne**.

**L'inversion mérite d'être notée, parce qu'elle est instructive.** Le §7.1 et la tâche 10 ont raisonné avec soin pour tenir les lignes **d'ombre** hors de ce chiffre, et ont eu raison. Personne n'a posé la même question aux lignes **armées**. Un défaut voisin et purement latent (`get_safety_stats.total_violations`, sans aucun appelant) a été documenté ; celui-ci, qui a un **appelant public vivant**, ne l'était pas.

Ce n'est pas un bloquant de fusion — rien n'est déployé — mais **cela se tranche avant d'armer**, pas après : soit `recent_blocked` se rapporte à un dénominateur qui a un sens (le trafic réellement modéré), soit `safety_compliance` sort du composite tant que son dénominateur est faux.

**Tranché le 2026-08-09, avant la fusion : la seconde branche.** `safety_compliance` est **retenu** (`None`) et sort donc du composite, qui ne moyenne plus que des signaux à dénominateur honnête. La première branche a été écartée sur un fait, pas sur une préférence : **aucune table ne compte le trafic réellement modéré**. `AISafetyEvent` n'est écrit que sur blocage et sur échantillon d'ombre, et les compteurs de bandes du §7.1 sont des métriques Prometheus **de processus**, qu'un endpoint Django ne peut pas interroger sur une fenêtre de 30 jours. Fabriquer un dénominateur plausible aurait reproduit le défaut qu'on corrige.

Le champ **reste dans la charge utile** : `None` est un état déjà porté par le contrat (le seuil `MIN_EVAL_SAMPLE` le produit déjà) et déjà géré par le front, qui affiche « — ». Le jour où les interactions passées par la modération seront comptées, le rétablissement n'aura pas à retoucher le contrat.

Vérifié par un test qui a **d'abord échoué sur le clamp** (`assert 0.0 is None`) : `test_guardrail_blocks_do_not_deflate_the_published_ethics_score` pose 50 blocages contre 20 évals — la charge utile rendait `ethics_score` 40,0, elle rend 80,0. **Effet de bord assumé, et souhaitable** : le 100 % de conformité affiché jusqu'ici était fabriqué (numérateur structurellement vide), et la page publique affiche désormais « — » plutôt qu'un chiffre faux.

### 10.6 Ce que la suite doit lire, et ce qui n'est PAS encore fait

**`papers.ts` n'a pas été écrit, délibérément.** Le §9 est un ordre **numéroté** : l'inscription au registre est la 5ᵉ étape et la 4ᵉ est le relevé `clear / total` **en production**. La règle affichée par la page est « une publication entre dans ce registre quand son concept tourne réellement dans le moteur », et son colophon précise « chaque entrée cite ce qu'elle fait **en production** ». Le moteur, c'est la prod. Ici le code est câblé et armé **au dépôt** et rien n'est déployé : une entrée aujourd'hui aurait affirmé sur une route publique un état de service qui n'existe pas, et l'aurait fait sous un badge « Mesuré » portant un chiffre de corpus (`validation`). C'est exactement le ménage du 2026-08-05, où quatre papiers ont été retirés faute d'implémentation. L'inscription est portée par l'item de suite, gardée derrière le relevé de prod.

Les autres suites vivent dans `TODO.md`, en item **ouvert** et non en sous-puce d'un item coché : la condition de déploiement en mode ombre, la marche manuelle vers GCS, le relevé `clear / total`, le `safety_compliance` du §10.5, le `total_violations` de `get_safety_stats` (latent, sans appelant), et l'extension du corpus aux quatre autres catégories de modération — qui reste la réponse sanctionnée par le §4.5 bis si la couverture de la bande `clear` redevient un sujet.
