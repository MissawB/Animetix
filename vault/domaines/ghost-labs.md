---
domaine: ghost-labs
statut: partiel
maj: 2026-08-13
---

# Ghost Labs

## En une phrase

Une collection de laboratoires expérimentaux — voix, manga, vidéo, spatial, cognition — dont
plusieurs étaient injoignables depuis le navigateur, et dont le câblage a été réparé au dépôt mais
jamais déployé.

## Pourquoi c'est comme ça

**Les labs sont le terrain d'expérimentation du projet**, séparés des jeux : ils exposent des
capacités du moteur d'inférence (segmentation d'image, estimation de profondeur, clonage de voix,
reconstruction 3D) plutôt qu'une mécanique ludique. Ils coûtent tous des Bx et exigent tous un
compte, par application de la règle « GPU ⇒ login + Bx » posée dans
[la spec de sécurisation des endpoints IA](../../docs/plans/2026-07-05-secure-ai-endpoints-design.md).

**Le découpage backend est par modalité**, pas par lab :
`ls backend/api/animetix/api/labs/*.py | grep -v __init__ | wc -l` rend **6** —
[`audio.py`](../../backend/api/animetix/api/labs/audio.py),
[`dashboards.py`](../../backend/api/animetix/api/labs/dashboards.py),
[`manga.py`](../../backend/api/animetix/api/labs/manga.py),
[`singularity.py`](../../backend/api/animetix/api/labs/singularity.py),
[`spatial.py`](../../backend/api/animetix/api/labs/spatial.py),
[`video.py`](../../backend/api/animetix/api/labs/video.py). Un « lab » de l'interface peut donc
traverser deux fichiers, et un fichier sert plusieurs labs.

## Où ça vit

- [`backend/api/animetix/api/labs/`](../../backend/api/animetix/api/labs/) — les six modules de
  vues.
- [`backend/api/animetix/api/cognition.py`](../../backend/api/animetix/api/cognition.py) — 388
  lignes, **6** classes (`grep -c "^class " …`), le versant cognition/raisonnement.
- [`backend/api/animetix/containers/core_services.py`](../../backend/api/animetix/containers/core_services.py)
  — le câblage des services de lab, qui est le cœur du sujet de cette note.
- [`backend/api/animetix/routing.py`](../../backend/api/animetix/routing.py) — la route
  `ws/labs/s2s/live/`, seul lab en temps réel (voir [[social-temps-reel]]).
- [`frontend/src/features/labs/`](../../frontend/src/features/labs/) et
  [`frontend/src/pages/labs/`](../../frontend/src/pages/labs/).

Cartes : [[backend-api-animetix-api-labs]], [[frontend-src-features-labs-components]],
[[frontend-src-pages-labs]], [[cablage-di]].

## Ce qui marche vraiment

### Le README liste sept labs cassés — et cette liste est partiellement périmée

[README.md:264-272](../../README.md) ouvre une section « *Not currently functional in the browser*
— these labs have backend implementations but broken request paths (URL or payload mismatches,
unresolved dependency wiring), and will error if invoked », suivie de sept entrées : Voice Lab,
Manga Voice Lab, Manga Lab, Video Lab, Spatial Lab, Cinematic Volumetric Reconstruction,
Self-Evolving Compiler, plus Vision Quest (qui est un jeu, traité dans [[jeux]]).

Or **le motif « unresolved dependency wiring » a été corrigé pour au moins trois de ces services**,
par deux commits successifs :

| Commit | Ce qui était cassé | Correctif |
| --- | --- | --- |
| `acc4c68a` | `voice_cloning_service` pointait sur l'homonyme de `spatial_audio_service`, qui n'expose que `generate_character_voice` — alors que ses deux consommateurs appellent `.clone(...)`. `AttributeError` garanti. | Le conteneur sert désormais `core/domain/services/voice_cloning_service.py`. |
| `acc4c68a` | `SpeechToSpeechLabView` passait `persona=` à une méthode dont l'argument s'appelle `persona_prompt`. `TypeError` garanti. | Signature alignée. |
| `3245ae73` | `spatial_computing_service` recevait `inference_engine=vision_service`, soit `AdvancedVisionService`, qui n'a ni `estimate_depth` ni `generate_3d_scene` ni `__getattr__`. | Reçoit `inference.inference_engine`. |
| `3245ae73` | `cinematic_volumetric_reconstruction_service` — même défaut, masqué plus longtemps par un constructeur permissif (`inference_engine or vision_service`), qui ne lève pas à la construction. | Reçoit `inference.inference_engine`. |

L'état du conteneur aujourd'hui confirme les correctifs :
`spatial_computing_service` ([`core_services.py:302`](../../backend/api/animetix/containers/core_services.py)),
`cinematic_volumetric_reconstruction_service` ([`:313`](../../backend/api/animetix/containers/core_services.py))
et `voice_cloning_service` ([`:338`](../../backend/api/animetix/containers/core_services.py))
reçoivent tous `inference.inference_engine`, et le dernier pointe bien sur
`core.domain.services.voice_cloning_service`.

**Ce que je n'affirme pas :** que ces labs *fonctionnent* aujourd'hui de bout en bout. Le README
cite deux causes de panne — « URL or payload mismatches » **et** « unresolved dependency wiring ».
Seule la seconde est démontrée corrigée. **Non vérifié :** je n'ai exécuté aucune requête vers ces
labs, et je n'ai pas audité les chemins d'URL ni les charges utiles. La conclusion honnête est que
la liste du README est **au moins partiellement périmée**, pas qu'elle est fausse.

### La suite de tests était verte pendant que quatre services levaient à chaque appel

C'est le fait le plus instructif du domaine. Le message de `3245ae73` le dit sans détour : « *quatre
services dont TOUTES les requêtes levaient, avec une suite verte de bout en bout* ».

La cause est une pratique de test, pas un défaut de code : les tests remplaçaient le service
**entier** par un `MagicMock`, lequel accepte n'importe quel nom de méthode et n'importe quel
argument nommé. Un service branché sur une classe qui n'a pas les méthodes appelées passe donc tous
les tests. La parade adoptée est `MagicMock(spec=LePort)`, qui refuse tout nom absent du port.

Le second enseignement est dans le cas `cinematic_volumetric_reconstruction_service` : son
constructeur résolvait `inference_engine or vision_service`. Ce `or` permissif **ne lève pas à la
construction** — la panne n'apparaissait qu'au premier appel, au fond du décodage vidéo. Un
constructeur tolérant retarde la détection au lieu de l'éviter.

Voir [[architecture-hexagonale-di]] pour la garde statique qui couvre désormais les providers, et
ses angles morts (elle n'inspecte pas les appels depuis une vue ni depuis un consumer).

### Les labs facturent à 19 endroits

`grep -rc 'FEATURE_BX_COSTS\["' backend/api/animetix/api/labs/` sommé sur les six fichiers rend
**19** sites de débit. Les clés couvrent `voice_ingest`, `soundscape`, `speech_to_speech`,
`voice_clone` ([`audio.py`](../../backend/api/animetix/api/labs/audio.py)), `manga_voice`,
`manga_clean`, `manga_translate` ([`manga.py`](../../backend/api/animetix/api/labs/manga.py)) et
`singularity_basic` ([`singularity.py`](../../backend/api/animetix/api/labs/singularity.py)).

Le point qui compte : **des labs que le README déclare injoignables débitent quand même des Bx sur
leur chemin serveur**. Si un client atteint la route par un autre moyen que l'interface, il paie.
Le cas symétrique — une route facturante sans aucun appelant frontend — est documenté pour les flux
SSE dans [[jeux]].

### Le Cognitive Sandbox : plusieurs agents qui débattent, et un arbitre qui n'arbitre pas

Le README range sous « Ghost Labs → Cognitive Sandbox » un **Swarm Consensus Arena** : plusieurs
agents LLM aux personas distinctes débattent d'une question sur plusieurs tours, puis convergent
vers un consensus sémantique pondéré ([README.md:90](../../README.md)).

Le code correspondant est un paquet dédié,
[`backend/core/domain/services/swarm/`](../../backend/core/domain/services/swarm/), dont les cinq
modules nomment les étapes : `debate.py`, `decider.py`, `revision.py`, `sentinel.py`, `journal.py`
— plus [`swarm_consensus.py`](../../backend/core/domain/services/swarm_consensus.py) à la racine
des services.

**La Minority Sentinel tourne en mode ombre.** Elle réexamine les agents dissidents, mais
« *elle journalise ses verdicts sans altérer le résultat* » ([README.md:90](../../README.md)), ce
que la section des limitations confirme : « *it logs its verdicts but does not overturn a
consensus* » ([README.md:278](../../README.md)). Le module `journal.py` porte ce rôle de
journalisation.

Autrement dit : le mécanisme le plus intéressant du bac à sable — celui qui permettrait à une
minorité compétente de renverser une majorité — est **écrit, branché, et volontairement sans
effet**. C'est un choix de déploiement progressif, pas une panne.

**Non vérifié :** je n'ai pas lu les cinq modules ni exécuté un débat. Ce qui précède croise ce que
le README affirme et ce que l'arborescence du code montre.

### Un changement de comportement récent : la panne ne se déguise plus en succès

Onze méthodes du moteur d'inférence lèvent désormais `InferenceError` au lieu de rendre un vide
silencieux. Un lab audio en particulier change de réponse observable :
`SoundscapeGenerationView` rendait `200` avec `{"status":"success","audio_url":""}` en cas de panne
totale du moteur, et rend maintenant `500`
([`labs/audio.py:158`](../../backend/api/animetix/api/labs/audio.py)). Le débit des 50 Bx a été
déplacé en conséquence, pour qu'une panne d'infrastructure ne soit pas facturée. Détail dans
[[inference]].

### En production

Aucun lab n'est joignable : la facturation GCP est coupée depuis le 2026-08-03
(voir [[infra-gcp-deploiement]]). Et même après remise en route, **les correctifs de câblage
ci-dessus ne seront actifs qu'après un déploiement web**, qui est manuel.

## Pièges

**Un `MagicMock` nu valide n'importe quoi.** C'est le piège central de ce domaine : mocker un
service entier rend le test aveugle au câblage. `MagicMock(spec=LePort)`.

**Un constructeur permissif (`a or b`) déplace la panne, il ne l'empêche pas.** Il fait passer la
construction et fait échouer le premier appel, souvent loin du site de la faute.

**Ne pas lire le README comme un état courant.** Sa section « Known Limitations » est
remarquablement honnête — c'est une qualité rare — mais elle décrit l'état au moment où elle a été
écrite. Croiser systématiquement avec `git log` sur le service concerné.

**Le lab de voix en direct n'est pas une route HTTP.** `ws/labs/s2s/live/` passe par Channels
([`routing.py:20`](../../backend/api/animetix/routing.py)) et exige la barre oblique finale. Voir
[[social-temps-reel]].

## Voir aussi

- [`README.md`, section « Project Status & Known Limitations »](../../README.md) — la liste des
  labs cassés et dormants, à croiser avec `git log`.
- La Minority Sentinel :
  [design](../../docs/specs/2026-08-06-minority-sentinel-design.md) — « renverser le consensus
  quand une minorité compétente tient bon » — et
  [plan](../../docs/plans/2026-08-06-minority-sentinel-plan.md). À lire en sachant que le
  mécanisme est livré en mode ombre.
- [Guide de localisation des ressources audio](../../docs/AUDIO_LOCALIZATION_GUIDE.md) — pour le
  laboratoire voix et les doublages.
- [[architecture-hexagonale-di]] — la garde de câblage, ce qu'elle attrape et ce qu'elle rate.
- [[inference]] — le moteur derrière tous les labs, et le passage du vide silencieux à l'erreur.
- [[economie-bx]] — les 19 sites de débit et le contrat de facturation.
- [[manga-suwayomi]] — le lecteur, distinct du laboratoire manga.
- [`docs/plans/2026-07-05-secure-ai-endpoints-design.md`](../../docs/plans/2026-07-05-secure-ai-endpoints-design.md)
  — la règle « GPU ⇒ login + Bx ».
