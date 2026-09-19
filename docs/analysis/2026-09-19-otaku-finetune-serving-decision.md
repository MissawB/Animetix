# Le fine-tune otaku en production : la décision, écrite

**2026-09-19.** Le fine-tune `otaku-qwen3.8:27b` est servi en production depuis
le 2026-09-10 (commit `34038950`). Aucun document ne disait pourquoi, ni contre
quoi. La consigne écrite disait même l'inverse : « `LLM_MODEL_NAME` doit rester
sur la base tant que le choix n'est pas fait ». Cette page consigne l'état, les
mesures, et la décision qui en découle.

**Statut : TRANCHÉ le 2026-09-19 par le propriétaire — le fine-tune est GARDÉ.**
La recommandation ci-dessous (revenir à la base) a été lue et n'a pas été
retenue ; aucune raison n'a été formulée au-delà du choix lui-même, et cette
page n'en invente pas. La production reste sur `otaku-qwen3.8:27b`, ce qui est
désormais une décision et non plus un état de fait. Ce qui en découle : la
consigne « doit rester sur la base » est retirée de `TODO.md`, et la consigne
de forme (§ ci-dessous) reste à poser, parce qu'elle vaut pour les deux modèles.

## Ce que la production fait, exactement

- `animetix-brain` (europe-west1, L4) sert l'image `brain:otaku27b-lease`
  (digest `85abe8f7`), révision 00020 du 19-09, 100 % du trafic. L'image bake
  **les deux tags** : `qwen3.8:27b` (la base) et `otaku-qwen3.8:27b` (base +
  adaptateur LoRA, `deploy/Dockerfile.brain-otaku:75-89`).
- **C'est l'`ENV` de l'image brain qui choisit le modèle, pas le web.** Le web
  atteint le brain par `BrainAPIAdapter` construit sans `model=`
  (`containers/inference.py:146-155`) ; le corps de la requête ne porte donc
  aucun nom de modèle, et le brain sert son moteur par défaut, lu dans son
  propre `LLM_MODEL_NAME` (`brain_service.py:112,181`) — `otaku-qwen3.8:27b`
  par `Dockerfile.brain-otaku:109`. Le `LLM_MODEL_NAME=otaku-qwen3.8:27b` posé
  sur `animetix-web` n'est qu'une étiquette (`AI_MODEL_VERSION`, coût VRAM du
  bail). Seul le garde-fou nomme son modèle (`qwen2.5:7b-instruct`) et n'est
  pas concerné.
- Conséquence : **les dix jobs Cloud Run, qui n'ont aucun `LLM_MODEL_NAME`,
  parlent eux aussi au fine-tune.** Les 16 résumés de la carte du monde servis
  aujourd'hui (`/api/v1/graph/world-map/`, écrits par `sync_graph` le 13-09)
  sont sortis du fine-tune : 411 à 595 caractères, prose française propre, sans
  liste ni gras, aucune invention visible. C'est la seule sortie du fine-tune
  qu'un visiteur peut lire en production.
- Le bascule dans un sens ou dans l'autre **ne demande aucun rebuild** : les
  deux tags sont dans l'image servie.

## Ce qui est mesuré

Rapport complet : [`2026-09-09-otaku-gold-set-comparison.md`](2026-09-09-otaku-gold-set-comparison.md)
(77 questions du gold set du projet, écrit indépendamment de l'entraînement,
réponses brutes versionnées). Chiffres du bandeau du Space : jeu retenu, 120
questions issues du **même générateur** que l'entraînement.

| mesure | base `qwen3.8:27b` | fine-tune | p |
|---|---|---|---|
| rappel IDF, jeu retenu (même générateur) | 0,331 | **0,431** | 0,0002 |
| rappel IDF, gold set indépendant | **0,471** | 0,340 | < 0,0001 |
| couverture des entités attendues (65 q.) | **0,564** | 0,473 | — |
| prémisse fausse refusée (18 pièges) | **0,833** | 0,722 | — |
| longueur moyenne à `num_predict=200` | 725 car. | **194 car.** | — |
| gras / listes dans la réponse | 97 % / 84 % | 5 % / 1 % | — |
| ouverture stéréotypée (même formule) | 50 % | **11 %** | — |
| réponses corrompues (77) | 0 | 0 | — |

Lecture : la base gagne ou fait jeu égal sur **toutes** les catégories du gold
set (graph, pièges, cross-media, thématique, visuel). Le fine-tune gagne la
forme. Et sur la question « Qui est Fremy Speeddraw ? » posée en production le
10-09, le fine-tune a **inventé avec aplomb** (attribuée à *Blast of Tempest*)
là où la base a dit ne pas connaître le nom.

Deux limites qui pèsent sur la décision :

1. **La brièveté n'est pas une propriété du modèle en production.** Le chemin
   texte du brain ne pose aucun plafond de jetons (Ollama, `num_predict` par
   défaut). Sous ce régime, la même question du 10-09 a rendu 1 407 caractères
   **avec des titres markdown** (`## Fremy Speeddraw`) côté fine-tune, contre
   926 côté base. Le « 194 contre 725 » est un effet du plafond de la mesure.
2. **Aucun des deux n'a été mesuré sous les invites de production.** Les 40
   consommateurs du LLM (compagnon, Expert Nexus, agents RAG, résumés de la
   carte, VS Battle, extraction JSON…) ont chacun leur invite ; le gold set en
   est une autre. Le front n'a **aucun rendu markdown** : `CompanionChatPage`
   et `ExpertNexusPanel` affichent le texte brut, donc `**gras**`, `- listes`
   et `## titres` apparaissent tels quels — des deux modèles.

## Décision recommandée : revenir à la base, et contraindre la forme par l'invite

Le seul avantage mesuré du fine-tune (des réponses courtes, sans mise en forme)
ne tient pas en production, où rien ne le plafonne et où il émet lui aussi du
markdown. Son désavantage mesuré (moins de faits justes, moins de refus de
prémisse fausse, une invention assurée là où la base s'abstient) est robuste :
homogène sur toutes les catégories, p < 0,0001. Pour un produit où ce modèle
répond au visiteur (compagnon, Expert Nexus), alimente les agents RAG et écrit
la carte du monde, une invention assurée coûte plus qu'une réponse trop longue.

La forme se règle par l'invite et un plafond de jetons, sur n'importe quel
modèle, et cela se mesure. Le savoir ne s'ajoute pas à un adaptateur sans
réentraîner — et le réentraînement n'a pas de GPU.

Ce que la recommandation **ne** dit **pas** : que l'entraînement était inutile.
Le mécanisme est prouvé de bout en bout (35,4 h, barrière passée, adaptateur
public sur `MissawB/otaku-qwen38-27b-adapter`, Space en ligne, zéro corruption
sur 77 réponses). Il reste servable en une commande le jour où un jeu de test
indépendant lui donne raison.

### Si « revenir à la base » — non retenu ; procédure conservée pour le jour où

Trois gestes, aucun rebuild, réversibles à l'identique :

```text
gcloud run services update animetix-brain --region europe-west1 \
  --image europe-west9-docker.pkg.dev/animetix/animetix-repo/brain:otaku27b-lease \
  --update-env-vars LLM_MODEL_NAME=qwen3.8:27b,OLLAMA_MODEL=qwen3.8:27b
gcloud run services update animetix-web --region europe-west9 \
  --update-env-vars LLM_MODEL_NAME=qwen3.8:27b
```

(`--image` obligatoire : le gabarit du service pointe sur une étiquette purgée,
`lease-eval-5`, et tout `services update` sans image échoue ; depuis PowerShell,
Git Bash abîme les arguments), puis `deploy/Dockerfile.brain-otaku:108-109` sur
`qwen3.8:27b` (sinon le
prochain rebuild ramène le fine-tune), smoke test du brain (`/health` liste les
deux tags, une génération), et une consigne de forme (« prose, sans markdown »,
plafond) sur les invites lues par un visiteur — `CompanionChatPage`,
`ExpertNexusPanel` — vérifiée par une mesure sur dix questions.

### « Garder le fine-tune » — RETENU le 2026-09-19

Aucun geste en production. La consigne « doit rester sur la base » est retirée
de `TODO.md`. Reste la consigne de forme sur les invites lues par un visiteur
(`CompanionChatPage`, `ExpertNexusPanel`), parce que le markdown que le
fine-tune émet en production sans plafond est le même problème que celui de la
base — c'est un item à part dans `TODO.md`.
