# Commence ici

Ce dépôt est aussi un vault Obsidian. Ce que tu lis ici n'est pas une documentation de plus :
c'est l'index qui relie ce qui existait déjà — le [README](../README.md), les 109 specs et plans
de [docs/](../docs/), le [TODO](../TODO.md) — au code réel et à ce qui tourne vraiment.

## Les couches

| Dossier | Écrit par | À quoi ça sert |
| --- | --- | --- |
| `parcours/` | à la main | Des traversées à lire d'un bout à l'autre. Commence par là. |
| `domaines/` | à la main | Une note de référence par domaine. Se consulte, ne se lit pas. |
| `carte/` | un script | La structure du code, régénérée. Jetable. |
| `ops/` | à la main | Local, non publié. Absent de ce clone si tu n'es pas sur la machine d'origine. |

## Par où commencer

Les parcours sont les portes d'entrée. Ils n'ajoutent aucun fait : ils enchaînent les domaines
en racontant une traversée.

- Comprendre le système : [[comment-une-requete-de-jeu-traverse-le-systeme]]
- Comprendre l'IA : [[comment-une-reponse-ia-est-produite]]
- Comprendre l'écart entre la promesse et la réalité : [[ce-qui-tourne-vraiment-en-prod]]
- Comprendre la facture : [[ou-part-l-argent]]
- Reprendre le travail : [[par-quoi-reprendre]]

Pour la structure brute du code : [[index]].

## Comment lire une note de domaine

Chaque note de `domaines/` suit le même ordre. La section qui compte le plus est
**« Ce qui marche vraiment »** : c'est le seul endroit du dépôt où l'écart entre ce que le README
annonce et ce que la production sert est écrit noir sur blanc.

Le frontmatter porte un champ `statut` (`vivant`, `partiel`, `dormant`, `cassé`) et un champ `maj`
donnant la date de dernière vérification. Une note non datée est une note à ne pas croire.

## Écrire une note de domaine

Le squelette est dans [[_modele]] : mêmes titres, même ordre, et un frontmatter complet. La
section qui demande le plus de discipline est « Ce qui marche vraiment » — toute affirmation y est
adossée à une vérification, et ce qui n'a pas été constaté est préfixé par « **Non vérifié :** »
plutôt que lissé.

## Pour présenter le projet

[ANIMETIX_SUBMISSION.md](../docs/ANIMETIX_SUBMISSION.md) est la présentation d'ensemble, écrite
pour un lecteur extérieur. C'est le document à donner à quelqu'un qui découvre le projet — ce
vault, lui, s'adresse à qui doit y travailler.

## Ce que ce vault ne fait pas

Il ne remplace pas le code, et il n'a pas autorité sur lui. Quand une note et le code se
contredisent, le code a raison et la note est un bug — signale-le en corrigeant la note.

## Entretenir le vault

Régénérer la carte après un renommage ou un déplacement de module :

```bash
python -m scripts.vault.generate_map
```

Vérifier qu'aucun lien n'est mort (tourne aussi dans la suite pytest) :

```bash
python -m pytest tests/scripts/test_vault_links.py
```

### Rendre le graphe lisible

Les réglages du graphe ne sont **pas** versionnés — Obsidian y écrit aussi le zoom et l'état du
panneau, ce qui rendrait le fichier perpétuellement modifié. Sur une machine neuve, le graphe
s'ouvre donc avec ses réglages par défaut : environ 300 nœuds, sans couleurs, orphelins compris.
Trois réglages suffisent à le rendre lisible, tous dans le panneau latéral de la vue graphe :

1. **Filtre** → mettre `-path:vault/carte` dans le champ de recherche. La carte générée (178
   notes, une par répertoire de code) sort de la vue ; elle reste atteignable en cliquant un
   wikilien depuis une note de domaine. On passe d'environ 300 nœuds à 85.
2. **Affichage** → décocher *Afficher les nœuds orphelins*.
3. **Groupes de couleurs** → un groupe par couche, ce qui fait apparaître la structure du vault :

   | Requête | Couleur | Ce que c'est |
   | --- | --- | --- |
   | `path:vault/parcours` | orange | les portes d'entrée |
   | `path:vault/domaines` | bleu | les 17 notes de référence |
   | `path:docs` | vert | specs, plans, analyses |
   | `path:vault/ops` | rouge | le local non publié |
   | `path:vault/carte` | gris | la carte, si tu retires le filtre |

Si le graphe affiche des milliers de nœuds, ce sont les exclusions d'indexation qui ne s'appliquent
pas : elles vivent dans `.obsidian/app.json`, lui **bien versionné**, et se règlent dans
*Paramètres → Fichiers et liens → Filtres de fichiers exclus*.
