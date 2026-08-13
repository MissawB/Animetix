---
domaine: securite-conformite
statut: partiel
maj: 2026-08-13
---

# Sécurité & conformité

## En une phrase

Le dépôt est public sous Apache 2.0, ses contrôles de sécurité les plus efficaces sont des tests
qui interdisent des motifs de code, et sa surface de risque la plus sous-estimée est un bucket de
déploiement dont l'accès en écriture vaut l'exécution de code.

## Pourquoi c'est comme ça

**Le dépôt est public**, ce qui gouverne tout le reste : ce qui est écrit ici est lisible par
n'importe qui. C'est la raison d'être de la couche `vault/ops/`, gitignorée, qui reçoit les accès,
les montants et les faiblesses **mesurées** — voir [[ops/failles-connues]]. La règle du vault est
donc : dire qu'un contrôle existe et où il vit, sans publier son taux d'échec.

**La licence est Apache 2.0** ([`LICENSE`](../../LICENSE)), avec un
[`NOTICE`](../../NOTICE) au nom de MissawB (2026). Apache 2.0 impose de conserver le `NOTICE` dans
les redistributions — c'est le point qu'un fork oublie le plus souvent.

**Les contrôles les plus solides du dépôt sont des interdictions de motif**, pas des scanners.
[`tests/security/`](../../tests/security/) contient **5** fichiers, et leurs noms disent
exactement ce qu'ils interdisent : `test_no_hardcoded_gemini_model.py`,
`test_no_hardcoded_local_model.py`, `test_no_raw_trust_remote_code.py`,
`test_no_scattered_local_model_env.py`, `test_b104_fix.py`. Chacun échoue quand un motif
réapparaît quelque part dans l'arbre. C'est une forme de sécurité qui vieillit bien : elle ne
dépend d'aucun service externe et s'exécute à chaque CI.

`test_no_raw_trust_remote_code.py` mérite d'être compris : `trust_remote_code=True` dans la
bibliothèque `transformers` autorise l'exécution de code arbitraire venant du Hub. L'interdire par
test est plus fort que de le documenter.

## Où ça vit

- [`tests/security/`](../../tests/security/) — les cinq gardes de motif.
- [`docs/SECURITY_AUDIT_NOTES.md`](../../docs/SECURITY_AUDIT_NOTES.md) — les décisions prises sur
  les vulnérabilités de dépendances, pour ne pas ré-instruire deux fois le même dossier.
- [`docs/LICENSE_REVIEW_NOTES.md`](../../docs/LICENSE_REVIEW_NOTES.md) — la revue des licences des
  dépendances.
- [`LICENSE`](../../LICENSE) et [`NOTICE`](../../NOTICE).
- [`docs/REWARDED_ADS.md`](../../docs/REWARDED_ADS.md) — la conformité publicitaire, qui est une
  contrainte de conformité au même titre que la licence.
- [`backend/api/animetix_project/settings.py:814-820`](../../backend/api/animetix_project/settings.py)
  — la chaîne de confiance de l'artefact du garde-fou, commentée en toutes lettres.

Cartes : [[backend-api-animetix_project]], [[backend-adapters-inference]].

## Ce qui marche vraiment

### Un rapport de scanner peut mesurer un dépôt qui n'existe plus

C'est l'enseignement de [`SECURITY_AUDIT_NOTES.md`](../../docs/SECURITY_AUDIT_NOTES.md), et il vaut
au-delà de la sécurité. Un rapport Snyk du 2026-06-26 signalait 13 paquets Python vulnérables. La
vérification a montré qu'il **analysait un instantané périmé** — il voyait `django@3.2.25`,
`pillow@9.5.0`, `setuptools@40.5.0`, des versions issues d'un ancien `requirements.txt`. Recroisés
avec le manifeste réellement installé par `deploy/Dockerfile`, **12 des 13 étaient déjà traités**.

La leçon consignée dans le fichier est la bonne : conserver la décision pour qu'un audit ultérieur
ne rouvre pas le même dossier. C'est le même motif que le coût GPU, où la conclusion venait du
manifeste et non de la mesure (voir [[infra-gcp-deploiement]]).

### Le risque le plus concret est un bucket, pas une dépendance

L'artefact du pré-filtre CPU du garde-fou est un fichier `joblib`, c'est-à-dire du **pickle**, et
`joblib.load` l'**exécute** au chargement dans le conteneur web. Le commentaire du script de
déploiement le dit sans détour
([`sync_web_assets_to_gcs.sh:58-60`](../../scripts/deploy/gcp/sync_web_assets_to_gcs.sh)) :

> *« ces .joblib sont du pickle, que `joblib.load` EXECUTE au chargement dans le conteneur web.
> L'accès en ECRITURE à ce bucket vaut donc l'exécution de code en production. »*

D'où la contrainte inscrite dans `settings.py` : le chemin de l'artefact vient **exclusivement** du
réglage Django, jamais d'une entrée utilisateur. Et la porte de sortie est nommée
([`settings.py:814-816`](../../backend/api/animetix_project/settings.py)) : si l'artefact devait un
jour venir d'ailleurs — le Hub, un dépôt tiers — le raisonnement tombe et il faudrait un format
sans exécution (ONNX, ou les coefficients en JSON reconstruits localement).

C'est un risque bien documenté et volontairement accepté, pas un oubli. Il mérite d'être connu de
quiconque touche aux droits sur `gs://animetix-deploy-assets`.

### La conformité publicitaire a déjà coûté une fonctionnalité

Récompenser un utilisateur pour le visionnage d'une publicité est interdit par AdSense (aucun
format *rewarded* côté web ; l'incentivé vaut refus). La mécanique de recharge a donc été
reconstruite sans vocabulaire publicitaire et sans lien avec une publicité réelle, et une
architecture agnostique au réseau attend qu'un compte éditeur dédié soit ouvert — ce qui exige
qu'AdSense soit validé **d'abord**. Détail dans
[`docs/REWARDED_ADS.md`](../../docs/REWARDED_ADS.md) et dans [[economie-bx]].

Point de conformité qui a une conséquence opérationnelle immédiate : **ne pas définir
`REWARDED_ADS_PROVIDER` en production** tant que le réseau réel et la vérification de signature ne
sont pas branchés — sinon le backend exige un jeton et renvoie 402, ce qui bloque la recharge.

### Ce que je ne publie pas ici

Les taux de détection mesurés des garde-fous, les identifiants, les montants et l'historique
d'incidents vivent dans `vault/ops/`, hors dépôt. Un lien `[[ops/...]]` non résolu dans ce vault
est donc normal pour qui a cloné le dépôt : voir [[ops/failles-connues]] et
[[ops/acces-et-comptes]].

**Non vérifié :** je n'ai pas exécuté d'audit de dépendances à la date de cette note, ni relu
`LICENSE_REVIEW_NOTES.md` en entier. Ce qui précède décrit les contrôles présents dans le dépôt,
pas un état de sécurité constaté.

## Pièges

**Le dépôt est public — vérifier avant d'écrire.** Toute note, tout commentaire, tout message de
commit est publié. `git status --porcelain vault/ops` doit rester vide (garanti par
`.gitignore:170`, vérifiable par `git check-ignore -v`).

**Un contrôle branché n'est pas un contrôle actif.** Le pré-filtre CPU échoue **ouvert** quand son
artefact manque : aucune panne visible, aucune protection. Voir [[garde-fous-moderation]].

**Ne pas traiter un rapport de scanner comme une mesure du code courant.** Recroiser chaque
signalement avec le manifeste réellement installé par le `Dockerfile` de production — c'est le
manifeste qui décide, pas le fichier le plus visible.

**Les tests de sécurité sont des interdictions, donc ils ne prouvent rien de positif.** Ils
garantissent qu'un motif est absent, pas que le comportement est sûr. Ne pas les citer comme une
couverture de sécurité.

## Voir aussi

- [`docs/SECURITY_AUDIT_NOTES.md`](../../docs/SECURITY_AUDIT_NOTES.md) — les décisions de sécurité
  déjà instruites.
- [`docs/LICENSE_REVIEW_NOTES.md`](../../docs/LICENSE_REVIEW_NOTES.md) — la revue des licences.
- [`docs/REWARDED_ADS.md`](../../docs/REWARDED_ADS.md) — la conformité publicitaire.
- [[garde-fous-moderation]] — le pré-filtre, son artefact, et son mode d'échec ouvert.
- [[economie-bx]] — la recharge et les contraintes AdSense.
- [[tests-qualite]] — comment ces gardes s'exécutent, et ce que la suite ne voit pas.
