# Par quoi reprendre

> Ce parcours **n'introduit aucun fait**. Il ordonne ce que les notes de domaine et le
> [TODO](../../TODO.md) établissent déjà. L'ordre est celui de **ce qui débloque le plus le
> reste**, pas celui des priorités déclarées.

## 0. Avant tout — sauvegarder

La base de production est suspendue, ses sauvegardes automatiques sont désactivées, et il n'existe
aucune sauvegarde. Une instance suspendue **ne peut pas être exportée** : rétablir la facturation
est le seul chemin pour sécuriser les données, et une horloge tourne — un projet non facturé finit
par voir ses ressources supprimées.

L'ordre est imposé par le [runbook](../../docs/RUNBOOK_BILLING_RESTORE.md) : rouvrir le compte,
**sauvegarder immédiatement**, vérifier, et seulement ensuite le reste. Contexte :
[[infra-gcp-deploiement]].

Rien d'autre dans cette liste ne se compare à cette étape.

## 1. Fermer les deux robinets à Berrix — avant la remise en ligne

Deux endpoints créditent de la monnaie sans cooldown ni limitation propre. Tant que la production
est éteinte, ils sont inoffensifs ; ils partiront en production au premier déploiement.

C'est le seul élément de cette liste qui devient **plus** dangereux quand le reste avance. D'où sa
place ici, avant tout redéploiement. Détail dans [[economie-bx]], entrée d'action en tête du
[TODO](../../TODO.md).

## 2. Déployer ce qui est déjà corrigé

Un lot entier de correctifs attend un déploiement, et chacun d'eux a un effet mesurable :

- les trois causes de réveil du GPU ([[infra-gcp-deploiement]]) ;
- la déplanification du travail nocturne qui ne produisait rien, et la carte du monde passée en
  première étape ([[pipeline-de-donnees]]) ;
- le câblage réparé de plusieurs services de laboratoire ([[ghost-labs]]).

Rappel qui conditionne toute cette étape : **le déploiement n'est jamais déclenché par un `push`**,
et le service GPU se déploie séparément du web.

## 3. Vérifier que le pré-filtre du garde-fou a bien son modèle

Il démarre armé mais sans artefact, et **échoue ouvert** : aucune panne visible, aucune protection.
C'est le genre de défaut qui ne se signale jamais tout seul. À vérifier explicitement après le
déploiement — voir [[garde-fous-moderation]].

## 4. Donner une destination persistante au travail d'ingestion

Il est déplanifié, et il ne doit **pas** être rebranché tel quel : le chemin est faux d'un niveau
et le disque d'un job est éphémère. Il lui faut d'abord un stockage de destination
([[pipeline-de-donnees]]).

C'est le préalable à tout enrichissement du catalogue, donc à ce qui suit.

## 5. Remplir ce qui est vide

Deux magasins sont vides ou pauvres par construction, et plusieurs fonctionnalités s'appuient
dessus en le supposant faux :

- le magasin de vecteurs, dont l'unique chemin d'écriture est un talon ([[recherche-rag]]) ;
- le graphe, dont la génération de carte n'a jamais tourné en production
  ([[graphe-de-connaissances]]).

À noter avant de s'y lancer : un remplissage seul ne rend pas forcément une fonctionnalité visible.
Les notes concernées disent lesquelles en bénéficieraient réellement, et lesquelles resteraient
sans effet perceptible.

## 6. Décider du sort de l'étage de modération sur petit modèle

Il est mergé, il attend une reconstruction manuelle de l'image du service GPU — et la mesure faite
quand il a été essayé conclut qu'il ne doit **pas** être mis en production en l'état. La décision à
prendre n'est donc pas « le déployer » mais « le corriger ou l'abandonner » ([[inference]],
[[garde-fous-moderation]]).

## 7. Le reste, par ordre décroissant de blocage

- **L'OOM du travail nocturne** ne bloque plus rien d'utile depuis que l'ordre des étapes a changé,
  mais le job échoue toujours chaque nuit ([[pipeline-de-donnees]]).
- **Vision Quest** est routé et cassé au câblage, et corriger le provider ne suffirait pas
  ([[jeux]]).
- **Le réentraînement du fine-tune** attend un GPU disponible ([[inference]]).
- **La validation AdSense** est bloquée par la production hors service, et conditionne à son tour
  la monétisation ([[securite-conformite]], [[economie-bx]]).

## Deux réflexes à garder pendant tout ça

**Lire les logs, pas le `describe`.** La production affichait « Ready: True » pendant qu'elle
renvoyait des 503 ; la cause n'apparaissait que dans les journaux.

**Une CI verte ne prouve pas un déploiement, et une suite verte ne prouve pas que ça marche.** Ce
dépôt a connu trois pannes prolongées avec une suite entièrement verte — le motif commun est un
mock qui fabriquait la réalité qu'il aurait dû constater ([[tests-qualite]]).

État complet, domaine par domaine : [[ce-qui-tourne-vraiment-en-prod]].
