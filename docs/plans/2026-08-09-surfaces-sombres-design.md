# Les surfaces sombres non déclarées — design

_2026-08-09 · sous-projet 1 du chantier des classes Tailwind arbitraires_

## Le problème

L'application a deux éditions : une **nuit** (fond `#0B0C10`) et une **matin**
(fond papier `#E7E7E1`). Les tokens `--color-*` basculent entre les deux, et
`darkMode: ['class', '[data-bs-theme="dark"]']` fait que l'attribut
`data-bs-theme` commande **à la fois** les variables CSS et les variantes `dark:`
de Tailwind.

Mais une population de conteneurs a un fond **sombre codé en dur** —
`bg-navy-900`, `bg-[#0a0a14]`, `bg-anime-dark-card` — sans porter cet attribut.
Ils restent donc sombres dans les deux éditions, tout en annonçant à leurs
descendants que le thème courant est celui du document. Un enfant qui écrit
`text-surface-text`, en toute bonne foi, reçoit alors de l'encre **claire**
(#16150F) posée sur un fond **sombre**.

### Ce n'est pas théorique

Mesuré sur le fond de `Modal` (`bg-navy-900/95`, soit `#1a1a2e`) :

| | `text-surface-text` | `text-surface-muted` |
| --- | --- | --- |
| **matin, aujourd'hui** | **1.07:1** | **2.72:1** |
| après marquage | 15.10:1 | 5.64:1 |
| nuit (inchangé) | 15.10:1 | 5.64:1 |

1.07:1 n'est pas « peu lisible », c'est **invisible**. Et ce n'est pas un cas de
bord : `CategoryManagerModal` (champs de saisie et noms de catégories),
`MoePrincipleModal`, `TrackerSyncPanel` et neuf autres composants rendent
entièrement dans `Modal`.

**24 fichiers** hébergent un conteneur au fond sombre fixe et utilisent des
tokens de texte. Ils sont énumérés plus bas.

### Comment on l'a trouvé

En corrigeant trois sites « illisibles » désignés par la revue du chantier
précédent. La mesure en a infirmé un : `MigrationDialog` rend dans `Modal`, où
l'or littéral mesure 9.85:1 — il était correct, et le tokeniser l'aurait fait
tomber à 2.49. C'est en cherchant pourquoi que la surface est apparue comme la
vraie variable.

**La leçon qui gouverne ce design** : la justesse d'une couleur ne dépend pas de
son rôle mais de **la surface qui la porte**. Une classe identique est juste ici
et fausse trois lignes plus loin.

## Décomposition du chantier

Trois sous-projets, de risques très différents. Celui-ci est le premier, et les
deux autres en dépendent.

| # | Sujet | Volume | Nature |
| --- | --- | --- | --- |
| **1** | **Déclarer les surfaces sombres** | 24 fichiers | **ce spec** |
| 2 | Convertir les classes `-[#hex]` sur surface tokenisée | 264 occurrences / 99 fichiers | mécanique une fois la carte établie |
| 3 | Trier les fichiers mixtes | 47 occurrences / 20 fichiers | jugement, site par site |

Le total est de **314 occurrences réparties sur 274 lignes dans 121 fichiers**,
hors fichiers de test. Le TODO annonçait « 277 » : ce chiffre comptait des
**lignes**, pas des occurrences, et une même ligne en porte parfois deux
(`from-[#FDB913] to-[#E8442B]`). Compter des lignes pour estimer un volume de
conversion sous-évalue le travail de 15 %.

Faire 2 avant 1 refait l'erreur que la mesure vient de rattraper : convertir une
couleur sans savoir sur quoi elle repose.

## Architecture

### Le geste

Poser `data-bs-theme="dark"` sur le conteneur sombre lui-même — jamais sur le
voile de fond, qui ne porte aucun contenu.

```tsx
// Modal.tsx : le panneau, pas le `fixed inset-0 bg-black/80` qui l'entoure.
<div data-bs-theme="dark" className="relative w-full … bg-navy-900/95 …">
```

Un seul attribut suffit parce que la configuration Tailwind le reconnaît comme
sélecteur de mode sombre **et** qu'`index.css` y attache les triplets de la nuit.
`App.tsx:16` et `MaintenancePage.tsx:33` emploient déjà exactement ce mécanisme
en production : ce design le généralise, il ne l'invente pas.

### Ce que le marquage produit

- Les descendants qui utilisent des tokens reçoivent les valeurs de nuit —
  la correction du bug.
- Les littéraux de nuit déjà présents dans ces sous-arbres deviennent
  **légitimes et justifiables**, au lieu d'être tolérés faute de mieux dans le
  `FROZEN` de `nightInks.guard.test.ts`.
- `useThemeInk` résout correctement à l'intérieur : il lit depuis l'élément
  référencé, pas depuis `document.documentElement`, précisément pour ça.
- **Rien ne change en édition de nuit.** C'est le critère de vérification le
  plus simple du chantier : toute différence en sombre est une régression.

### Le critère de tri

Marquer un conteneur si, et seulement si, **il a un fond sombre fixe ET porte du
contenu**. Un `fixed inset-0 bg-black/80` est un voile : il ne porte rien, on le
laisse.

Le balayage automatique ne suffit pas à décider. Il repère qu'un fichier
contient un conteneur sombre et des tokens de texte, mais **pas** que les
seconds sont à l'intérieur du premier. Chacun des 24 fichiers demande donc une
lecture — c'est le travail, pas un préalable au travail.

### Les 24 fichiers

Ordre décroissant du nombre de tokens de texte, avec les lignes des fonds
sombres repérés :

| Fichier | tokens | lignes |
| --- | --- | --- |
| `features/manga-reader/components/MangaReader.tsx` | 31 | 83, 106, 116, 202 |
| `components/XaiReportDisplay.tsx` | 16 | 60 |
| `pages/explore/MarketWikiPage.tsx` | 16 | 138 |
| `pages/explore/tachidesk/components/MangaDetailDrawer.tsx` | 15 | 43, 153 |
| `components/video/Inspector.tsx` | 12 | 145 |
| `pages/admin/GraphDebuggerPage.tsx` | 10 | 210, 234 |
| `pages/admin/AISafetyAuditPage.tsx` | 9 | 92, 204, 311 |
| `pages/dev/DeveloperPortalPage.tsx` | 8 | 124, 223, 273 |
| `pages/media/StaffDetailPage.tsx` | 8 | 106, 119 |
| `components/labs/SynapticConfigPanel.tsx` | 7 | 65, 131 |
| `pages/labs/CognitionHubPage.tsx` | 7 | 109, 239 |
| `features/manga-reader/components/modes/TraditionalMode.tsx` | 4 | 286 |
| `features/social/components/ClubChat.tsx` | 4 | 141, 143, 185, 186, 198, 207 |
| `pages/dev/ObservabilityConsolePage.tsx` | 4 | 78, 176, 262 |
| `pages/explore/SeichijunreiMapPage.tsx` | 4 | 73 |
| **`components/ui/Modal.tsx`** | **3** | **143** |
| `pages/dev/MLOpsConsolePage.tsx` | 3 | 50, 106, 129 |
| `pages/media/CharacterDetailPage.tsx` | 3 | 110 |
| `components/labs/SynapticWeightMatrix.tsx` | 2 | 27 |
| `pages/admin/EconomicAuditPage.tsx` | 2 | 113, 197, 314 |
| `components/labs/SynapticSimulationPanel.tsx` | 1 | 23 |
| `components/Layout.tsx` | 1 | 84 |
| `features/social/components/GameHistoryPanel.tsx` | 1 | 40 |
| `pages/media/MangaReaderPage.tsx` | 1 | 151 |

`Modal.tsx` n'affiche que 3 tokens parce que son contenu vient de ses enfants :
**12 composants** rendent dedans, dont `ClubDashboard` (54 tokens),
`ClubDiscoveryPage` (48) et `MangaDetailModal` (46). C'est de loin le plus
rentable, et il se traite en premier.

## Ordre de travail

1. **`Modal`** seul, avec son test. Il corrige 12 composants d'un coup et sert
   de patron aux suivants.
2. **Les 23 autres**, par ordre décroissant de tokens, chacun vérifié à la
   lecture — le conteneur sombre contient-il vraiment le texte tokenisé ?
3. **Le garde-fou et l'inventaire.**

Un fichier dont la lecture montre que les tokens sont **hors** du conteneur
sombre ne se marque pas : il sort de la liste, avec la raison consignée.

## Tests

- **Par composant** : un rendu qui exige que le conteneur sombre porte
  `data-bs-theme="dark"`. jsdom ne calcule pas le CSS, donc un contraste n'y est
  pas mesurable — l'invariant testable est le marquage, et le commentaire dira
  pourquoi c'est celui-là.
- **`Modal`** : rendre un enfant utilisant `text-surface-text` et vérifier que
  l'ancêtre marqué existe. Vérifier par mutation que retirer l'attribut fait
  rougir le test.
- **Garde-fou** : un test qui reprend le balayage ci-dessus — un conteneur au
  fond sombre fixe portant du texte tokenisé doit être marqué — avec une liste
  d'exceptions justifiées, sur le modèle de `nightInks.guard.test.ts`.
- **Non-régression** : la suite doit rester à 1242/1242.

## Ce que ce sous-projet ne fait pas

- Il ne convertit **aucune** classe `-[#hex]` : c'est le sous-projet 2.
- Il ne rend **aucune** surface claire. Les consoles admin, le lecteur manga et
  les modales restent nocturnes ; on déclare ce qu'elles sont déjà.
- Il ne touche pas aux `text-white/NN` présents dans ces sous-arbres : ils sont
  corrects sur un fond sombre déclaré, et les convertir serait du bruit.
