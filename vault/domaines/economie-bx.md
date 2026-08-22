---
domaine: economie-bx
statut: partiel
maj: 2026-08-13
---

# Économie des Berrix (Bx)

## En une phrase

Une monnaie interne qui ne s'achète pas : l'utilisateur la gagne en jouant ou en regardant une pub,
et la dépense à chaque fonctionnalité qui coûte du GPU — le but n'étant pas de gagner de l'argent,
mais d'empêcher qu'une poignée d'utilisateurs vide la carte bancaire du propriétaire.

## Pourquoi c'est comme ça

**Les Berrix ne s'achètent pas, et c'est une décision datée.** Toute la pile Stripe (checkout,
facturation à l'usage, webhooks) a été supprimée le 2026-07-07
([ROADMAP.md:55](../../docs/ROADMAP.md), [le plan de suppression](../../docs/plans/2026-07-07-remove-stripe-plan.md)).
Le `tier` free/premium/pro ne sert plus qu'à borner l'API développeur.

**Chaque prix est dérivé d'un coût réel, pas choisi à la main.**
[`berrix_economy.py`](../../backend/core/domain/services/berrix_economy.py) pose quatre ancres —
`BX_PRICE_USD_NET` (0,00043 $/Bx), `TARGET_MARGIN` (0,10), `AD_REVENUE_USD` (0,02 $/pub),
`MINING_REWARD_BX` (10) — puis calcule un plancher :
`bx_cost_for_usd(usd) = max(1, ceil(usd / (BX_PRICE_USD_NET × (1 − TARGET_MARGIN))))`
([`:36-39`](../../backend/core/domain/services/berrix_economy.py)). Le module est du Python pur, sans
Django, pour rester un service de domaine.

**Deux compteurs indépendants, qu'on confond tout le temps.** Les **Bx** sont un solde
(`Profile.wallet_balance`) débité par fonctionnalité. Le **quota** est un plafond de jetons et de
requêtes par jour et par `tier`, tenu par
[`UsagePort`](../../backend/core/ports/usage_port.py) / `DjangoUsageAdapter` et chiffré en dollars par
[`pricing_service.py`](../../backend/core/domain/services/pricing_service.py). Une vue GPU passe
souvent les deux : d'abord `check_quota`, ensuite `deduct_berrix`.

**Le contrat de débit est : vérifier avant, débiter après.** `ensure_berrix` refuse tout de suite une
demande impayable **sans rien écrire** ; `deduct_berrix` écrit, sous `transaction.atomic()` +
`select_for_update()`, une fois le travail produit. Le docstring dit la raison : *« pour qu'une panne
d'infrastructure ne soit jamais facturée »*
([`api/billing.py:24-37`](../../backend/api/animetix/api/billing.py)). Un solde insuffisant lève
`PaymentRequired`, **HTTP 402** ([`:16-21`](../../backend/api/animetix/api/billing.py)), que le
frontend intercepte pour rediriger vers la Power Station.

**Une pub AdSense n'est jamais le déclencheur d'une récompense.** C'est une règle de politique
AdSense, pas un choix esthétique : la récompense Bx doit venir d'un réseau *rewarded* dédié qui émet
un jeton signé, vérifié côté serveur. Tout est écrit dans
[REWARDED_ADS.md](../../docs/REWARDED_ADS.md) et redit dans le docstring du vérificateur
([`rewarded_ad_verifier.py:1-16`](../../backend/core/domain/services/rewarded_ad_verifier.py)).

## Où ça vit

- [`backend/core/domain/services/berrix_economy.py`](../../backend/core/domain/services/berrix_economy.py)
  — les ancres, le plancher de marge et la table des prix. **La source unique.**
- [`backend/api/animetix/api/billing.py`](../../backend/api/animetix/api/billing.py) —
  `ensure_berrix`, `deduct_berrix`, `PaymentRequired`, et les trois vues du portefeuille.
- [`backend/api/animetix/urls/domains/billing_urls.py`](../../backend/api/animetix/urls/domains/billing_urls.py)
  — **7 routes** (`grep -c "    path(" …` → 7).
- [`backend/api/animetix/views/billing.py`](../../backend/api/animetix/views/billing.py) — le webhook
  de dépassement de budget GCP. **Attention à l'homonyme** : ce fichier n'est pas
  `api/billing.py`.
- [`backend/api/animetix/models/social.py`](../../backend/api/animetix/models/social.py) — le solde
  (`Profile.wallet_balance`), et
  [`models/system.py`](../../backend/api/animetix/models/system.py) — le grand livre
  (`WalletTransaction`).
- [`backend/core/domain/services/rewarded_ad_verifier.py`](../../backend/core/domain/services/rewarded_ad_verifier.py)
  — la vérification SSV, aujourd'hui non implémentée et *fail-closed*.
- [`frontend/src/features/billing/`](../../frontend/src/features/billing/) — `AdSlot.tsx`,
  `PassiveAdMiner.tsx`, `rewarded/rewardedAdProvider.ts`, `services/billingService.ts`.
- [`frontend/src/pages/billing/PowerStationPage.tsx`](../../frontend/src/pages/billing/PowerStationPage.tsx)
  — la page où l'on voit son solde et où l'on recharge.
- [`scripts/deploy/cloudflare/animetix-proxy/src/index.js`](../../scripts/deploy/cloudflare/animetix-proxy/src/index.js)
  — c'est le Worker, pas Django, qui sert `ads.txt`.

Cartes : [[frontend-src-features-billing-components]], [[frontend-src-features-billing-rewarded]],
[[frontend-src-features-billing-services]], [[frontend-src-pages-billing]],
[[backend-api-animetix-models]], [[backend-core-domain-services]].

## Ce qui marche vraiment

### Les chiffres réels ne sont pas ceux qu'annonce ARCHITECTURE.md

[ARCHITECTURE.md:137-138](../../docs/ARCHITECTURE.md) écrit : « *Users earn **+20 Bx** every 3
minutes* » et « *watch 30s sponsored videos […] for **+250 Bx*** ». Les deux sont faux. Exécuté le
2026-08-11 :

```bash
PYTHONPATH="backend" python -c "
from core.domain.services.berrix_economy import ad_reward_bx, MINING_REWARD_BX
print('ad_reward_bx =', ad_reward_bx()); print('MINING_REWARD_BX =', MINING_REWARD_BX)"
```

→ `ad_reward_bx = 41`, `MINING_REWARD_BX = 10`. Soit **10 Bx** par cycle de minage (et non 20) et
**41 Bx** par pub *rewarded* (et non 250). Le minage est explicitement décrit comme un
« loss-leader » sans revenu réel, plafonné
([`berrix_economy.py:30-34`](../../backend/core/domain/services/berrix_economy.py)) ; le 41 est
calculé pour que la pub finance les Bx qu'elle crédite en gardant la marge.

### Le plancher de marge tient sur les 31 fonctionnalités

Vérifié en recalculant le plancher pour chaque entrée, plutôt qu'en faisant confiance au test :

```bash
PYTHONPATH="backend" python -c "
from core.domain.services.berrix_economy import bx_cost_for_usd, FEATURE_BX_COSTS, FEATURE_COMPUTE_USD
print(len(FEATURE_BX_COSTS))
print([(k,v) for k,v in FEATURE_BX_COSTS.items() if v < bx_cost_for_usd(FEATURE_COMPUTE_USD[k])])
print(sorted(set(FEATURE_BX_COSTS)-set(FEATURE_COMPUTE_USD)))"
```

→ **31** fonctionnalités, **aucune** sous son plancher, **aucune** sans ancre USD. La table va de 6 Bx
(`agentic_rag`, `companion`, `video_rag`, `vision_clip`, `animinator`, **`emoji_stream`**) à 500 Bx
(`style_transfer`, `cinematic_3d`) — les deux bouts relevés par
`min/max` sur `FEATURE_BX_COSTS`. `emoji_stream` mérite d'être nommé : la route qui le facture
(`stream/emoji/`) n'est référencée nulle part dans `frontend/src`
(`grep -rn "stream/emoji\|stream/paradox" frontend/src` → aucune ligne). Voir [[jeux]].
Un test tient cette propriété
([`tests/core/test_berrix_economy.py`](../../tests/core/test_berrix_economy.py)).

En recalculant le plancher entrée par entrée : **8 fonctionnalités sont exactement au plancher**, et
**23 sont au-dessus** — les marges volontaires les plus larges étant `voice_clone` (100 Bx pour un
plancher de 13), `vn_script` et `multiverse_synth` (100 pour 52), `singularity_mid` (50 pour 21).

**Attention à deux commentaires périmés du dépôt.** `berrix_economy.py:110` annonce
« *creative_fusion bumped to 78 (brand premium above floor 50)* » et `archetypist.py:47` parle de
« *50 Bx pour marge minimale* ». Sous les ancres d'aujourd'hui, **il n'y a aucune prime** :
`FEATURE_COMPUTE_USD["creative_fusion"] = 0.03`
([`berrix_economy.py:64`](../../backend/core/domain/services/berrix_economy.py)), donc
`ceil(0,03 / (0,00043 × 0,9)) = ceil(77,52) = 78`. Le plancher **est** 78, et 78 est facturé.
Le « 50 » décrit un jeu d'ancres antérieur. Détail méthodologique qui explique pourquoi le script
ci-dessus ne le voit pas : il ne teste que `v < plancher`, donc une valeur **égale** au plancher mais
décrite comme au-dessus passe en silence.

### Le robinet `refill_quota` — refermé le 2026-08-13

C'est le fait le plus important du domaine. Il n'était écrit nulle part ailleurs dans le dépôt
jusqu'à ce que la rédaction de cette note le mette au jour.

**L'état d'aujourd'hui.** `refill_quota` n'accorde plus qu'**un crédit par 24 h**, et refuse les
suivants en `429` avec la date du prochain crédit
([`api/social/profile_wallet.py:35`](../../backend/api/animetix/api/social/profile_wallet.py)). Le verrou lit la date du dernier
`daily_grant` **en base** — délibérément pas un throttle, qui vit dans le cache et rouvrirait le
robinet à chaque vidage. Le type de transaction portait déjà ce nom depuis l'origine ; il dit enfin
la vérité. Durée réglable par `BERRIX_DAILY_GRANT_COOLDOWN_HOURS`
([`berrix_economy.py`](../../backend/core/domain/services/berrix_economy.py)).

**Ce que c'était avant**, parce que le motif est instructif : l'action supprimait les lignes
`AITokenUsage` du jour **et créditait 1000 Bx** — plus de vingt fois une pub *rewarded* — à chaque
`POST`, en `IsAuthenticated`, **sans aucun cooldown** :

```python
amount = 1000
profile = request.user.profile
profile.wallet_balance += amount
profile.save()
```

Ce n'est ni un vestige ni un chemin d'administration : elle est appelée par une page publique
([`PricingPage.tsx:23`](../../frontend/src/pages/billing/PricingPage.tsx), route
`/api/v1/profiles/refill_quota/`) et déclarée dans le contrat OpenAPI
([`schema.yaml`](../../schema.yaml), et le type généré `api.d.ts`). Le décorateur `@action` ne pose
que `permission_classes` : les seules bornes sont donc les plafonds DRF par défaut,
`user 1000/day` et `user_burst 120/min`
([`settings.py:308-314`](../../backend/api/animetix_project/settings.py)).

Comparé au reste : le minage a un verrou de 175 s par utilisateur
([`api/billing.py:80-91`, `:110-112`](../../backend/api/animetix/api/billing.py)) et rapporte 10 Bx ;
la pub rapporte 41 Bx. `refill_quota` rapportait **1000 Bx sans verrou**, et réinitialisait en prime
le quota de jetons : toute la discipline de plancher de marge décrite plus haut était contournable
par cet unique appel — **120 000 Bx/minute** en rafale, **1 000 000 Bx/jour**, bornes qui ne
venaient que des plafonds DRF génériques. Elle est aujourd'hui de 1000 Bx/jour.

**Non vérifié :** que quiconque en ait abusé — la production ne répond pas et je n'ai aucune donnée
de trafic. C'est d'ailleurs la seule raison pour laquelle le trou n'a rien coûté : la coupure de
facturation, pas une protection.

**Ce que ça dit de la méthode.** Aucun test ne couvrait « appeler deux fois de suite ». Le défaut
n'a pas été trouvé par la suite, ni par une revue de code, mais en **rédigeant cette note** — en
cherchant à écrire d'où vient la monnaie. C'est l'argument le plus concret pour ce vault.

### Les pubs *rewarded* : la plomberie existe, le réseau n'existe pas

- Côté frontend, `getRewardedAdProvider()` ne rend **jamais** autre chose que le stub : la branche
  `case 'gam':` est en commentaire et le `default:` rend le stub
  ([`rewardedAdProvider.ts:83-91`](../../frontend/src/features/billing/rewarded/rewardedAdProvider.ts)).
  Le stub est un minuteur d'engagement de 15 s, sans aucune pub, qui résout `rewardToken: null`.
- Côté backend, `verify_rewarded_ad(None, stub_autorise=...)` rend `True` en mode stub **uniquement
  si l'appelant déclare être en développement** ; la vue lui passe `settings.DEBUG`
  ([`rewarded_ad_verifier.py`](../../backend/core/domain/services/rewarded_ad_verifier.py),
  [`api/billing.py`](../../backend/api/animetix/api/billing.py)). Dès qu'un réseau est configuré,
  c'est `False` — **même avec un jeton**, parce que la vérification de signature n'est pas écrite et
  que le choix est de refuser plutôt que de créditer à l'aveugle.

Conséquence pratique, et c'est la seule qui compte : **poser `REWARDED_ADS_PROVIDER` en production
casserait la recharge** (402 systématique) au lieu de l'activer.

**Le second robinet est fermé depuis le 2026-08-13.** Tant que la variable n'était pas posée — donc
en production, où c'est l'état voulu jusqu'à la validation AdSense —
`POST /api/v1/billing/wallet/watch-ad/` créditait 41 Bx **sans preuve d'aucune pub** et **sans
cooldown**. Deux verrous depuis : le mode stub ne crédite plus hors développement, et la vue porte
un throttle dédié aux endpoints créditeurs (`bx_credit`, `10/hour`,
[`api/throttles.py`](../../backend/api/animetix/api/throttles.py)) — distinct des plafonds DRF
génériques, qui sont partagés entre toutes les vues et n'ont jamais été une limite économique.

Le défaut de `verify_rewarded_ad` est `stub_autorise=False` : un appelant qui oublie l'argument
échoue fermé plutôt que de créditer.

### Il n'y a aucun moyen de payer, et le code le confirme

`grep -rniI "stripe" --include=*.py --include=*.ts --include=*.tsx --include=*.json --include=*.txt
--include=*.yml --include=*.yaml --exclude-dir=node_modules --exclude-dir=.venv --exclude-dir=data .`
rend **9 lignes**, et pas une n'est une intégration de paiement : un docstring
(`api/developer.py:145`, « *plus de facturation Stripe* »), le nom de la migration écrasée
(`0050_siteconfiguration.py:9`, `…remove_profile_stripe_customer_id…`), deux motifs de **masquage de
secrets** (`core/utils/scrubbing.py:12`, `tests/backend/test_env_example.py:69`), trois copies du
docstring dans le schéma OpenAPI et le type TS généré, et deux assertions de test qui vérifient
l'**absence** de `stripe_customer_id`. J'ai exclu `data/` de cette recherche : elle y ramène des
centaines de « striped » dans les synopsis du catalogue.

Cohérent avec le modèle : les types `purchase` et `welcome_bonus` de `WalletTransaction`
([`models/system.py:42`, `:45`](../../backend/api/animetix/models/system.py)) n'ont **aucun
producteur** — `grep -rn '"purchase"\|"welcome_bonus"' backend/ --include=*.py` ne rend que la
déclaration du modèle et sa migration. Ce sont des valeurs d'énumération mortes.

Le solde de départ, lui, est bien réel : `wallet_balance = models.IntegerField(default=1000)`
([`models/social.py:23`](../../backend/api/animetix/models/social.py)). Tout nouveau compte naît avec
1000 Bx.

### Le coupe-circuit budgétaire fait exactement une chose

`billing_alert_webhook` reçoit une alerte Pub/Sub de budget GCP, vérifie un jeton OIDC **en
production seulement** ([`views/billing.py:23-41`](../../backend/api/animetix/views/billing.py)), et
si `budget_amount > 0 and cost_amount >= budget_amount`
([`:67`](../../backend/api/animetix/views/billing.py)) appelle `shutdown_brain_service()`. Celle-ci
fait un `PATCH` de l'API Cloud Run v2 avec `updateMask=template.scaling.maxInstanceCount` et
`{"maxInstanceCount": 0}` sur `animetix-brain`, `europe-west1`
([`services/__init__.py:61-101`](../../backend/api/animetix/services/__init__.py)).

**Il ne touche jamais la facturation elle-même.** Il éteint le GPU, rien d'autre — ce qui écarte
définitivement l'hypothèse qu'il soit responsable de la coupure de facturation du 2026-08-03 (voir
[[infra-gcp-deploiement]]). L'opération inverse existe, `restore_brain_service(max_instances=3)`.

### AdSense

Le fichier `ads.txt` est servi **à l'edge par le Worker Cloudflare**, en dur, et le commentaire
explique pourquoi : la base Vite est `/static/`, donc un fichier `public/` atterrirait sur
`/static/ads.txt`, alors qu'AdSense l'exige exactement à `/ads.txt`
([`animetix-proxy/src/index.js:26-29`](../../scripts/deploy/cloudflare/animetix-proxy/src/index.js)).
Un déploiement web n'y change donc rien : il faut redéployer le Worker.

### Un tableau de bord admin qui ne peut pas marcher

`billingService.getFinancialSummary` appelle `/api/v1/billing/admin/financial-summary/`
([`billingService.ts:21`](../../frontend/src/features/billing/services/billingService.ts)). La route
enregistrée est `/api/v1/admin/financials/`
([`billing_urls.py:27-31`](../../backend/api/animetix/urls/domains/billing_urls.py)). Recherche sur
tout le dépôt (`grep -rn "financial-summary\|financial_summary" backend/ frontend/src`) : **2 lignes,
toutes deux côté frontend** — l'appel lui-même et une `queryKey` React Query dans
[`FinancialDashboardPage.tsx`](../../frontend/src/pages/admin/FinancialDashboardPage.tsx). Aucune
route backend ne porte ce chemin. Le préfixe `api/` étant exclu du catch-all SPA, l'appel tombe en
404. **Non vérifié :** le 404 lui-même, faute de production qui réponde — mais aucune route ne peut
le servir.

## Pièges

**Il y a deux modules `billing`, et ils ne font pas la même chose.**
[`animetix/api/billing.py`](../../backend/api/animetix/api/billing.py) est le portefeuille ;
[`animetix/views/billing.py`](../../backend/api/animetix/views/billing.py) est le webhook GCP. Les
deux sont importés côte à côte dans le même fichier d'URLs
([`billing_urls.py:4-5`](../../backend/api/animetix/urls/domains/billing_urls.py)).

**Ne pose pas `REWARDED_ADS_PROVIDER` en production tant que la SSV n'est pas écrite.** Le
comportement *fail-closed* est volontaire, mais il transforme la recharge en 402 permanent.
[TODO.md:37](../../TODO.md) porte l'interdiction, dans une liste « **Ne jamais** » : « *définir
`REWARDED_ADS_PROVIDER` en prod tant que le vrai réseau + la vérif SSV ne sont pas branchés* ».
Ni cette variable ni `VITE_REWARDED_PROVIDER` ne figurent dans
[`.env.example`](../../.env.example) (`grep -n "REWARDED" .env.example` ne rend rien).

**Débiter avant de travailler, c'est facturer les pannes.** Le contrat officiel est l'inverse
(`ensure_berrix` avant, `deduct_berrix` après), et il est appliqué aux endroits qui comptent — la
recherche par image débite **après** l'encodage et la recherche
([`api/core/media.py:242-246`](../../backend/api/animetix/api/core/media.py)), la traduction manga a
quatre tests dédiés
([`tests/api/test_manga_translate_billing.py`](../../tests/api/test_manga_translate_billing.py)).
Mais il n'est pas universel : Vision Quest débite **avant** le `try`
([`api/games/vision.py:141-145`](../../backend/api/animetix/api/games/vision.py)) — c'est le cas
ouvert que je connaisse.

Les deux vues du labo audio que le commit `acc4c68a` signalait au même titre sont, elles,
**corrigées**, et c'est vérifiable dans le fichier plutôt que dans le suivi :
[`labs/audio.py`](../../backend/api/animetix/api/labs/audio.py) porte `ensure_berrix` en `:227`
(`SpeechToSpeechLabView`) et `:298` (`VoiceCloningLabView`), et les `deduct_berrix` correspondants
en `:247` et `:314`. Le déplacement vient du commit `3245ae73`, dont le message généralise le motif :
« *Schema de `SoundscapeGenerationView` applique partout : `ensure_berrix` avant, `deduct_berrix`
apres.* »

**Ne cherche pas cette correction dans `TODO.md` : le même commit y a supprimé l'entrée qui la
suivait.** `git show 3245ae73 -- TODO.md` montre la disparition de la ligne « *Les Berrix du labo
audio sont débités avant le travail* », qui nommait `VoiceCloningLabView` (100 Bx) et
`SpeechToSpeechLabView` (10 Bx). Un `grep` sur `TODO.md` aujourd'hui ne rend donc rien — non parce
que le problème n'a jamais existé, mais parce qu'il a été soldé.

Vérifier le contrat vue par vue, avant de supposer — dans les deux sens.

**Une recherche impossible ne doit rien coûter.** C'est la même règle vue d'ailleurs :
`get_collection_count() > 0` avant tout débit, sinon 503. Voir [[recherche-rag]].

**`pricing_service.py` ne parle pas de Bx.** Il chiffre le compute en dollars pour le quota. Chercher
un prix de fonctionnalité dedans est une demi-journée perdue : la table est dans
`berrix_economy.py`. Détail à connaître : `calculate_cost` rend **0,0 en silence** pour un moteur
inconnu ([`pricing_service.py:80-82`](../../backend/core/domain/services/pricing_service.py)) — un
nouveau modèle non déclaré ne consomme donc aucun quota.

**COST_AUDIT.md décrit une économie qui n'existe plus.** Sa ligne 61 facture encore
« *Stripe — 2.9% + $0.30 / trans. — Processing Berrix purchases* », et ses lignes 87-88 détaillent
un « *Initiate Pack
(10 000 Bx for €4.99)* » avec ses frais Stripe. Il n'y a ni pack, ni catalogue, ni paiement. Ce
document contient par ailleurs des affirmations fausses sur le coût GPU — voir
[[infra-gcp-deploiement]].

## Voir aussi

- [REWARDED_ADS.md](../../docs/REWARDED_ADS.md) — l'architecture des pubs *rewarded*, la règle
  AdSense qui l'impose, et les cinq étapes qui restent à faire. **À lire avant de toucher à la
  recharge.**
- [Plan : suppression des features Stripe](../../docs/plans/2026-07-07-remove-stripe-plan.md)
- [Design : consentement RGPD (CMP) + désactivation des pubs](../../docs/specs/2026-07-04-ads-rgpd-consent-and-toggle-design.md)
  et [son plan](../../docs/plans/2026-07-04-ads-rgpd-consent-and-toggle.md).
- [COST_AUDIT.md](../../docs/COST_AUDIT.md) — **à lire avec « Pièges » ci-dessus.** Son §4 sur le
  modèle Berrix garde une valeur pédagogique ; ses chiffres de paiement sont périmés.
- [ARCHITECTURE.md](../../docs/ARCHITECTURE.md) — §8, dont les deux montants sont faux.
- [[jeux]] — les six modes de jeu qui débitent des Bx, et leur prix.
- [[inference]] — ce que le GPU coûte réellement, en face de ce que les Bx facturent.
- [[infra-gcp-deploiement]] — le coupe-circuit, la coupure de facturation, et pourquoi ce ne sont pas
  la même chose.
