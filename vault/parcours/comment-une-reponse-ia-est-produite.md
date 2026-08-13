# Comment une réponse IA est produite

> Ce parcours **n'introduit aucun fait**. Il enchaîne les notes de domaine en racontant une
> traversée. Chaque affirmation est démontrée dans la note liée.

Prends un message envoyé au Companion. Entre la frappe et la réponse affichée, il y a trois étages
qui peuvent chacun décider qu'il n'y aura pas de réponse — et c'est ce que ce parcours raconte,
autant que le chemin nominal.

## 1. Le garde-fou d'entrée — le premier endroit où ça peut s'arrêter

Avant tout appel de modèle, le message passe par `validate_input`. S'il est jugé non sûr, la
requête s'arrête en `400` et **rien n'est facturé** : sur le Companion, le garde-fou précède
délibérément le débit ([[companion]]).

Trois étages composent ce filtre, et leur état réel est le sujet de [[garde-fous-moderation]] :

- une **expression régulière** livrée de longue date, dont un banc d'essai a mesuré qu'elle est au
  niveau du hasard — elle ne dérange jamais un utilisateur normal, et n'attrape pas non plus les
  attaques ;
- un **classifieur CPU** nettement performant, câblé, mais dont l'artefact n'est pas dans le dépôt
  et arrive par une synchronisation de bucket. Sans lui, l'étage **échoue ouvert** : aucune panne
  visible, aucune protection ;
- un **modérateur LLM**, seul étage qui travaille réellement aujourd'hui.

## 2. Le paiement

Le débit de Berrix a lieu ici, **avant** la génération. Toute panne postérieure est donc payée par
l'utilisateur — c'est un contrat assumé sur ce chemin, et l'inverse existe ailleurs dans le dépôt.
Prix, contrats de débit et pièges : [[economie-bx]] et [[companion]].

## 3. Le contexte — d'où viennent les faits

Selon la fonctionnalité, le prompt est enrichi par une recherche sémantique
([[recherche-rag]]), par une traversée du graphe de connaissances
([[graphe-de-connaissances]]), ou par l'historique de conversation, qui vit dans la session et dont
les tours les plus anciens sont compressés en mémoire à long terme ([[companion]]).

Ce que ces deux premières sources rendent réellement en production est documenté dans leurs notes,
et la réponse courte n'est pas flatteuse : le magasin de vecteurs est vide par construction, et le
graphe est plus pauvre que le code ne le suppose. La cause commune est dans
[[pipeline-de-donnees]].

## 4. Le routage d'inférence — la cascade

Le service appelle `inference_engine`, qui n'est pas un modèle mais une **façade de repli** : une
liste ordonnée d'adaptateurs, le premier qui répond gagne. Le point décisif est que **l'ordre
dépend de la machine** ([[inference]]) :

- en développement, la chaîne commence par Ollama en local ;
- en production, elle est réduite à deux maillons — le service GPU maison, puis Gemini.

La raison est écrite dans le code : le conteneur web est limité à 4 Gio, les adaptateurs qui
chargent des poids **dans le processus** s'y faisaient tuer par l'OOM killer, et comme ils étaient
placés **devant** le service qui fonctionne, le processus mourait avant de l'atteindre.

## 5. Les cas où il n'y a pas de réponse

C'est la partie que le chemin nominal masque, et elle est plus fréquente qu'on ne croit.

- **Le tag de modèle demandé n'est pas cuit dans l'image.** Ollama renvoie alors 404, et en aval
  cela se lit « le service est hors ligne ». C'est exactement comme ça que la production a cassé une
  fois ([[inference]]).
- **Tous les moteurs échouent.** Onze méthodes lèvent désormais une erreur explicite au lieu de
  rendre un vide silencieux. C'est l'effet recherché — cesser de déguiser une panne en réponse —
  mais un point d'entrée change de comportement observable, et une tâche de fond peut entrer en
  boucle de reprise ([[inference]], [[ghost-labs]]).
- **Le garde-fou a bloqué** (étape 1), ou **le solde de Berrix est insuffisant** (étape 2).
- **La production ne répond pas du tout**, ce qui est le cas aujourd'hui
  ([[infra-gcp-deploiement]]).

## 6. Le garde-fou de sortie, puis le retour

La réponse repasse par `validate_output` avant d'être rendue. Puis elle remonte au navigateur — en
flux (SSE) sur certains chemins, dont deux qui facturent et n'ont **aucun appelant frontend**
([[jeux]]).

## Ce qu'il faut retenir

Une réponse IA sur ce projet traverse trois décideurs indépendants — le garde-fou, le portefeuille,
la cascade d'inférence — et chacun peut s'arrêter sans que l'utilisateur comprenne pourquoi. Le
diagnostic passe donc toujours par la question : **lequel des trois a dit non ?**

Le chemin d'une requête sans IA : [[comment-une-requete-de-jeu-traverse-le-systeme]]. L'état réel
de chaque étage : [[ce-qui-tourne-vraiment-en-prod]].
