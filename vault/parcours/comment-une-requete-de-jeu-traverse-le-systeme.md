# Comment une requête de jeu traverse le système

> Ce parcours **n'introduit aucun fait**. Il enchaîne les notes de domaine en racontant une
> traversée. Chaque affirmation est démontrée dans la note liée.

Prends une partie d'Akinetix : l'utilisateur pense à un personnage, le moteur pose des questions.
Voici ce que traverse chaque clic.

## 1. Le clic — et la première bifurcation

La page vit dans [`frontend/src/pages/games/`](../../frontend/src/pages/games/), routée depuis
[`frontend/src/features/games/routes/`](../../frontend/src/features/games/routes/). Le style vient
des jetons de couleur décrits dans [[frontend-design-system]] — et si la carte du mode s'affiche
sans son dégradé, la cause est presque toujours une classe fournie par l'API qui manque à la liste
blanche de Tailwind.

**La bifurcation qui gouverne tout le reste se joue ici** : ce mode est-il CPU ou GPU ? La réponse
décide de l'authentification, du prix et du transport. Voir [[jeux]].

## 2. Le transport — HTTP ou WebSocket, jamais les deux

Un mode solo passe par l'API REST. Un mode en salon (Undercover, CodeManga, le duel Quiz Who,
Duel Arena) passe par un consumer Channels et **n'a aucune route HTTP** : le chercher dans les
URLs donne une fausse absence. Détail des sept routes temps réel dans [[social-temps-reel]] — où se
trouve aussi le piège de la barre oblique finale, qui n'est pas une convention mais une condition.

Akinetix classique est un mode solo : il continue en HTTP.

## 3. L'URLconf, puis la vue

Les routes de jeu sont regroupées dans
[`games_urls.py`](../../backend/api/animetix/urls/domains/games_urls.py). Attention : la frontière
fichier n'est pas la frontière URL — trois vues montées là vivent ailleurs, et deux vues du paquet
des jeux sont montées dans un autre fichier ([[jeux]]).

La vue hérite — ou non — de `CpuGameAPIView`. Si oui, elle est publique et limitée à 60 requêtes
par minute. Si c'est un mode GPU, elle déclare son propre `IsAuthenticated`, et **ne doit
surtout pas** hériter de la base CPU : elle deviendrait anonyme. Akinetix classique est CPU, donc
jouable sans compte.

## 4. L'injection — et ce que la garde ne voit pas

La vue reçoit son service par annotation `Provide[Container.core...]`. Le conteneur
`dependency_injector` est décrit dans [[architecture-hexagonale-di]] ; la table complète des
services déclarés et de leurs sites d'injection est dans la carte générée, note `cablage-di`.

C'est le point le plus fragile de la traversée, et il mérite une pause. La garde statique de
câblage vérifie que chaque provider est branché sur une classe qui a bien les méthodes appelées —
mais elle inspecte les appels **à l'intérieur des classes de service**. Un appel fait depuis une
**vue**, sur un paramètre résolu par `Provide[...]`, lui échappe. C'est exactement par là que
Vision Quest est cassé : sa vue reçoit le mauvais service, et la première requête lève
([[jeux]], [[tests-qualite]]).

## 5. Le service de domaine — et le paiement, s'il y en a un

Le service vit sous [`backend/core/domain/services/`](../../backend/core/domain/services/) et ne
connaît ni Django ni HTTP : il parle à des **ports**. C'est la promesse de l'architecture
hexagonale, tenue ici ([[architecture-hexagonale-di]] est le seul domaine `vivant` du cœur).

Si le mode est payant, le débit de Berrix a lieu à ce moment — et **l'ordre compte** : certains
chemins débitent avant le travail, donc facturent les pannes, d'autres après le succès. Les deux
contrats coexistent dans le dépôt. Prix par mode et sites de débit : [[economie-bx]] et [[jeux]].

Akinetix classique ne coûte rien : c'est du calcul d'entropie sur les attributs du catalogue, pas
un appel de modèle.

## 6. La persistance

L'état de partie passe par un port dédié, l'adaptateur relationnel écrit en base. Si le mode
consultait des vecteurs ou le graphe, il traverserait [[recherche-rag]] ou
[[graphe-de-connaissances]] — deux domaines dont les magasins sont vides ou pauvres en production,
pour des raisons documentées dans [[pipeline-de-donnees]].

## 7. Le retour — et l'étage où tout s'arrête aujourd'hui

La réponse remonte la même pile jusqu'au navigateur, où le cache de React Query la persiste 24 h.
Ce détail a une conséquence contre-intuitive au remontage du composant, décrite dans
[[frontend-design-system]].

**En production, rien de cette traversée n'a lieu** : la requête s'arrête au tout premier étage,
sur un `503` de facturation. Voir [[ce-qui-tourne-vraiment-en-prod]] et
[[infra-gcp-deploiement]].

## Si le mode avait appelé un modèle

La traversée aurait bifurqué à l'étape 5 vers le garde-fou puis le moteur d'inférence. C'est
l'objet de l'autre parcours : [[comment-une-reponse-ia-est-produite]].
