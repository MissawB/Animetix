# Vault Obsidian : rendre la connaissance du projet navigable

**Date :** 2026-08-11
**Origine :** demande directe — « mettre l'ensemble des connaissances derrière ce projet sur Obsidian pour le comprendre plus facilement »

## Problème

La connaissance du projet existe, mais elle est plate et sans liens.

Le dépôt contient 398 fichiers Markdown, dont 109 sous [docs/](../../docs/) : specs, plans,
analyses, runbooks, audits. Le [README.md](../../README.md) décrit 15 modes de jeu, les Ghost
Labs, l'économie Bx, l'architecture hexagonale et l'infrastructure GCP. Le
[TODO.md](../../TODO.md) fait 312 lignes. À côté, ~60 notes de mémoire hors dépôt recensent
les pièges opérationnels accumulés.

Rien ne relie ces couches. Une spec de juin ne pointe pas vers la dette qu'elle a créée en août ;
le README annonce des features que la production ne sert pas ; un piège connu (le tag `brain`
servi n'est pas dans l'image, le filtre anti-jailbreak est au niveau du hasard) ne vit que dans
une note isolée que rien ne rattache au module concerné. La navigation se fait par `grep` et par
mémoire.

Le manque n'est donc pas « écrire de la documentation » — il y en a beaucoup, et elle est bonne.
Le manque est un **graphe** : feature → code → décision d'origine → état réel en production →
reste à faire.

## Périmètre

Le vault doit répondre aux quatre questions à la fois, sans en privilégier une :

1. **La carte du code** — quels modules existent, qui appelle qui, où vit une feature.
2. **Le pourquoi** — les décisions, leurs raisons, et ce qui a été essayé puis abandonné.
3. **L'état opérationnel** — ce qui tourne vraiment, ce qui est cassé ou dormant, ce que ça coûte.
4. **Le reste à faire** — TODO, roadmap et dette, rattachés aux features concernées.

Hors périmètre : toute modification du code applicatif, du README, ou des specs existantes. Le
vault s'ajoute, il ne réécrit rien.

## Décisions structurantes

### Le vault, c'est le dépôt lui-même

`.obsidian/` est posé à la racine du dépôt. Obsidian indexe donc l'intégralité des Markdown
existants, et `[[2026-08-07-guardchain-cpu-prefilter-design]]` résout depuis n'importe quelle
note. Aucun fichier n'est déplacé, aucun contenu n'est dupliqué.

L'alternative — un dossier `vault/` isolé référençant `docs/` par liens relatifs — a été écartée :
Obsidian ne suit pas les liens sortant du vault, et le corpus existant serait resté un angle mort.

### Trois couches, trois durées de vie

| Couche | Emplacement | Écrite par | Vieillit |
|---|---|---|---|
| Parcours | `vault/parcours/` | main | lentement (concepts) |
| Domaines | `vault/domaines/` | main | moyennement (état réel) |
| Carte | `vault/carte/` | script | jamais (régénérable) |

Les notes de domaine renvoient vers la carte générée. **Jamais l'inverse** : une note générée ne
contient aucun lien écrit à la main, sinon la régénération le détruirait.

### La maille est le domaine, pas la feature

Une note par jeu (15 modes) et par lab produirait ~60 notes qui répéteraient soixante fois la même
architecture partagée. Or la complexité de ce projet est précisément transverse : le container DI,
les adapters d'inférence et le `FallbackAdapter` touchent tous les modes à la fois, et c'est là que
sont concentrés les pièges. Le domaine est donc la maille qui isole le mieux.

### Ce qui est publiable et ce qui ne l'est pas

`MissawB/Animetix` est un dépôt **public**. Les notes de domaine et de parcours y sont versionnées.

`vault/ops/` est `.gitignore`d et reçoit ce qui ne doit pas être publié : accès et identifiants,
montants GCP, historique des incidents, et surtout les faiblesses de sécurité mesurées. Les notes
publiques y renvoient par `[[ops/...]]` — lien résolu localement, lien mort pour qui clone. C'est
un compromis assumé : la traçabilité locale prime sur la propreté du dépôt public.

### La véracité prime sur la complétude

`docs/COST_AUDIT.md` affirme aujourd'hui l'inverse de ce que les logs montrent sur le coût GPU.
Un vault plausible et faux serait pire que pas de vault : il ferait autorité.

Règle : toute affirmation de la section « Ce qui marche vraiment » est adossée à une vérification
faite dans le dépôt (code lu, `git log`, sortie de commande). Ce qui ne peut pas être vérifié est
marqué explicitement comme non vérifié, jamais lissé en affirmation.

## Architecture

```
<racine du dépôt>                    ← le vault Obsidian
├── .obsidian/                       ← versionné : exclusions, config graphe
├── vault/
│   ├── 00-commence-ici.md           ← porte d'entrée unique (MOC racine)
│   ├── parcours/                    ← 5 notes narratives
│   ├── domaines/                    ← 17 notes de référence
│   ├── carte/                       ← généré, jetable
│   └── ops/                         ← gitignoré
├── docs/                            ← inchangé, devenu liable
├── README.md  TODO.md               ← inchangés, devenus liables
└── scripts/vault/generate_map.py    ← le générateur
```

### Les parcours (5 notes)

Des notes qu'on lit, pas qu'on consulte. Elles n'introduisent aucun fait propre : elles enchaînent
des liens vers les domaines en racontant une traversée.

- `comment-une-requete-de-jeu-traverse-le-systeme.md`
- `comment-une-reponse-ia-est-produite.md` — y compris les cas où elle ne l'est pas
- `ce-qui-tourne-vraiment-en-prod.md`
- `ou-part-l-argent.md`
- `par-quoi-reprendre.md`

### Les domaines (17 notes)

Calqués sur la structure réelle du code (`backend/{core,adapters,api,pipeline}`,
`frontend/src/features`), pas sur une taxonomie inventée :

Architecture hexagonale & DI · Jeux · Recherche & RAG · Graphe de connaissances · Inférence ·
Garde-fous & modération · Manga et Suwayomi · Explore & recommandations · Économie Bx · Companion ·
Ghost Labs · Social & temps réel · Frontend & design system · Pipeline de données · Infra GCP &
déploiement · Tests & qualité · Sécurité & conformité.

Chaque note suit le même squelette, dans cet ordre :

```markdown
---
domaine: inference
statut: partiel          # vivant | partiel | dormant | cassé
maj: 2026-08-11
---
## En une phrase
## Pourquoi c'est comme ça      → la décision, et ce qui a été écarté
## Où ça vit                    → liens vers le code + [[carte/...]]
## Ce qui marche vraiment       → l'écart entre le README et la réalité
## Pièges                       → repris des notes de mémoire
## Voir aussi                   → specs, plans, entrées du TODO
```

Le frontmatter est requêtable par la recherche native. Le plugin Dataview en tirerait un tableau
de bord vivant, mais **aucune note n'en dépend** : le vault reste lisible sans plugin.

### Le générateur

`scripts/vault/generate_map.py` réécrit `vault/carte/` :

- Backend — parcours de l'AST (`ast`, stdlib) de `backend/**/*.py` : une note par package, listant
  les fichiers, les imports internes entrants et sortants, les services exposés par le container DI.
- Frontend — analyse des imports de `frontend/src/{features,pages,components}` : une note par
  feature.

L'extraction des routes Django a été écartée du générateur : l'URLconf est déjà découpé par domaine
sous `backend/api/animetix/urls/domains/`, et les notes de domaine y renvoient directement. Une
seconde vue générée n'apporterait rien que le relevé des sites d'injection ne donne déjà.

Contraintes : sortie **déterministe** (tri stable, aucune date dans le corps) pour que les diffs
git aient un sens ; en-tête « généré — ne pas éditer » sur chaque fichier ; le script réécrit le
dossier entier plutôt que de le patcher, pour qu'un package supprimé disparaisse. Exécution
manuelle (`python scripts/vault/generate_map.py`), pas de hook automatique dans un premier temps.

### Configuration Obsidian

`.obsidian/app.json` déclare les exclusions d'indexation : `node_modules`, `.venv`, `.venv-tools`,
`.git`, `.claude`, `wandb`, `checkpoints`, `data`, `frontend/dist`, `backend/api/media`. Sans
elles, le graphe est illisible et l'indexation lente.

## Erreurs et cas limites

- **Lien mort vers `vault/ops/`** — attendu sur un clone. Documenté dans `00-commence-ici.md`.
- **Note de domaine périmée** — le champ `maj` du frontmatter donne la date de dernière
  vérification ; il vaut mieux une note datée qu'une note qui prétend être à jour.
- **Régénération de la carte qui casse un lien** — un package renommé fait pointer une note de
  domaine dans le vide. Obsidian signale les liens non résolus ; c'est le signal de mise à jour.
- **Fichier Markdown non-ASCII édité sous PowerShell** — le mojibake est un risque connu de ce
  poste. Toutes les écritures passent par les outils d'édition, jamais par `Get-Content -Raw`.

## Validation

Le format se juge sur pièce avant d'être répliqué 17 fois. Premier jalon :

1. `.obsidian/` configuré et le dépôt ouvrable dans Obsidian.
2. `00-commence-ici.md`.
3. `scripts/vault/generate_map.py` et le `vault/carte/` qu'il produit.
4. **Deux** notes de domaine complètes — **Inférence** et **Infra GCP & déploiement**, les deux
   plus denses en pièges, donc les plus révélatrices du format.

Revue du format, ajustements, puis les 15 domaines restants, les 5 parcours et la reprise des
notes de mémoire dans `vault/ops/`.

Critère de réussite : depuis `00-commence-ici.md`, atteindre en trois clics au maximum, pour
n'importe quelle feature citée dans le README, le code qui l'implémente, la spec qui l'a créée et
son état réel en production.
