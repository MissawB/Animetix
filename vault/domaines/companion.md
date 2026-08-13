---
domaine: companion
statut: partiel
maj: 2026-08-13
---

# Companion

## En une phrase

Un personnage-mentor avec qui l'utilisateur discute, qui garde le fil de la conversation dans la
session et compresse les tours les plus anciens en mémoire à long terme.

## Pourquoi c'est comme ça

**La conversation vit dans la session Django, pas en base.** L'historique est lu et réécrit dans
`request.session["companion_history"]`
([`companion.py:70`](../../backend/api/animetix/api/companion.py) et
[`:112`](../../backend/api/animetix/api/companion.py)). C'est ce qui rend le companion utilisable
sans modèle de données dédié pour le fil courant.

**La fenêtre est courte, et ce qui en sort n'est pas jeté.** Le commentaire de
[`companion.py:105`](../../backend/api/animetix/api/companion.py) décrit le mécanisme : « *Persist
turns evicted from the 5-turn window into long-term memory* ». Les tours expulsés de la fenêtre
glissante partent vers un compresseur de mémoire épisodique, `EpisodicMemoryCompressor`, déclaré
au conteneur ([`core_services.py:372-375`](../../backend/api/animetix/containers/core_services.py)).
La conception est décrite dans
[la spec de mémoire long terme](../../docs/specs/2026-06-23-companion-longterm-memory-design.md).

**L'ordre des étapes de la vue est significatif** et se lit en une fois
([`companion.py:50-80`](../../backend/api/animetix/api/companion.py)) :

1. garde-fou d'entrée — `guardrail_service.validate_input(user_message)`, qui rend `400` si le
   message est jugé non sûr ([`:51-56`](../../backend/api/animetix/api/companion.py)) ;
2. **débit des Bx** ([`:63`](../../backend/api/animetix/api/companion.py)) ;
3. lecture de l'historique, puis génération dans un `try`
   ([`:70`](../../backend/api/animetix/api/companion.py), [`:74`](../../backend/api/animetix/api/companion.py)).

Le garde-fou passe donc **avant** la facturation — un message refusé ne coûte rien. Mais la
facturation passe **avant** le travail : voir « Pièges ».

## Où ça vit

- [`backend/api/animetix/api/companion.py`](../../backend/api/animetix/api/companion.py) — 131
  lignes, une seule classe de vue, `CompanionInteractView`
  ([`:13`](../../backend/api/animetix/api/companion.py)).
- Les trois dépendances injectées, toutes à la même signature
  ([`:24-26`](../../backend/api/animetix/api/companion.py)) : `Container.core.companion_service`,
  `Container.core.guardrail_service`, `Container.infrastructure.usage_port`.
- [`backend/core/domain/services/companion_service.py`](../../backend/core/domain/services/companion_service.py)
  — la logique de personnage et la génération.
- [`backend/core/domain/services/episodic_memory_compressor.py`](../../backend/core/domain/services/episodic_memory_compressor.py)
  — la compression des tours expulsés.
- [`frontend/src/features/companion/`](../../frontend/src/features/companion/) et
  [`frontend/src/pages/companion/`](../../frontend/src/pages/companion/).

Cartes : [[frontend-src-features-companion]], [[frontend-src-pages-companion]],
[[backend-core-domain-services]], [[cablage-di]].

## Ce qui marche vraiment

### Le commentaire du prix est périmé : c'est 6 Bx, pas 5

[`companion.py:58`](../../backend/api/animetix/api/companion.py) annonce « *Déduction des Bx
(5 Bx pour une interaction Chat)* ». La constante réellement débitée est
`FEATURE_BX_COSTS["companion"]`, qui vaut **6**
([`berrix_economy.py:98`](../../backend/core/domain/services/berrix_economy.py)).

L'écart est documenté à la ligne juste au-dessus de la constante
([`:96`](../../backend/core/domain/services/berrix_economy.py)) : « *floor is 5 Bx; bumped to 6 to
stay above floor at all envs* ». Le commentaire de la vue décrit donc l'ancienne valeur, avant
qu'elle soit relevée. C'est la **même famille de défaut** que le « plancher de 50 » de
`creative_fusion` relevé dans [[economie-bx]] : un commentaire du dépôt cité comme s'il était le
prix.

**Règle qui en découle** : le prix d'une fonctionnalité se lit dans `FEATURE_BX_COSTS`, jamais
dans le commentaire du site de débit.

### La mémoire à long terme est câblée, son effet n'est pas vérifié ici

`EpisodicMemoryCompressor` est bien déclaré au conteneur
([`core_services.py:372`](../../backend/api/animetix/containers/core_services.py)) et le chemin
d'appel est nommé dans la vue ([`companion.py:105`](../../backend/api/animetix/api/companion.py)).
**Non vérifié :** je n'ai pas lu `episodic_memory_compressor.py` ni exécuté une conversation de
plus de cinq tours, donc je ne peux pas affirmer que le contenu compressé est effectivement
relu lors des tours suivants. Ce qui est établi, c'est que le mécanisme existe et est branché —
pas qu'il produit un effet observable.

### Le garde-fou d'entrée coûte cher en latence

`validate_input` déclenche un ou deux appels de modèle. Sur les chemins de recherche, ce coût a
déjà été mesuré comme rédhibitoire et remplacé par une validation légère (voir
[[garde-fous-moderation]] pour le détail). Sur le companion, l'appel est conservé : c'est un chat,
donc la latence d'un tour absorbe mieux la vérification que celle d'une frappe au clavier.

### En production

Rien, à la date de cette note : la facturation GCP est coupée depuis le 2026-08-03 et toute
requête s'arrête avant l'application (voir [[infra-gcp-deploiement]]). Le companion dépend en
outre du moteur d'inférence, donc du service `animetix-brain` — voir [[inference]].

## Pièges

**Le débit précède le travail.** `deduct_berrix` est appelé à la ligne
[`:63`](../../backend/api/animetix/api/companion.py), avant le `try` qui entoure la génération
([`:74`](../../backend/api/animetix/api/companion.py)). Toute panne postérieure — moteur
d'inférence indisponible, dépassement de délai — est donc payée par l'utilisateur. Le contrat
inverse existe ailleurs dans le dépôt et y est testé
([`tests/api/test_manga_translate_billing.py`](../../tests/api/test_manga_translate_billing.py)).
Même piège que Vision Quest, décrit dans [[jeux]].

**L'historique est dans la session, donc lié au cookie.** Changer de navigateur, vider les
cookies ou passer par un autre appareil repart d'une conversation vide, même connecté. Ce n'est
pas un bug de la mémoire à long terme : ce sont deux étages différents.

**Le nom `usage_port` n'est pas décoratif.** La vue injecte un port de comptabilisation d'usage en
plus du débit de Bx. Confondre les deux — croire que débiter des Bx suffit à tracer la
consommation — mène à des tableaux de bord faux. Voir [[economie-bx]].

## Voir aussi

- [Design : mémoire long terme du companion](../../docs/specs/2026-06-23-companion-longterm-memory-design.md)
  — la conception du compresseur épisodique, et
  [le plan qui l'a branchée](../../docs/plans/2026-06-23-companion-longterm-memory.md).
- [[economie-bx]] — d'où vient le prix de 6 Bx, et pourquoi un commentaire ne fait pas foi.
- [[garde-fous-moderation]] — ce que fait `validate_input`, et ce qu'il coûte.
- [[inference]] — le moteur qui produit la réponse, et les cas où il n'en produit pas.
