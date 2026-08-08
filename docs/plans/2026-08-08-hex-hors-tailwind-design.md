# Les couleurs de nuit qui vivent hors des classes Tailwind — design

_2026-08-08 · branche `worktree-hex-couleurs-hors-tailwind`_

## Le problème

Trois vagues de tokenisation ont converti ce frontend en balayant les **classes**
Tailwind. Aucune n'a regardé ailleurs. Il reste donc une population de couleurs
codées en dur dans des constantes JS, des props de composants, des `style={{ }}`,
des attributs SVG, des configs Plotly et des appels canvas — invisibles à un
`grep` sur `text-` ou `bg-`.

Le symptôme avéré : `ProfileStatsSection` passe `accent="#FDB913"` à trois
`StatCard`, qui en font `style={{ color: accent }}`. En édition du matin, ce
jaune sur papier mesure **1.73:1**. Le chiffre principal de chaque carte de
statistiques du profil est illisible.

### Décompte réel

Le TODO annonçait « 84 sur 18 fichiers », mesuré sur les sept hex de nuit. Le
balayage de ce chantier trouve **94 sites actifs sur 19 fichiers** :

| Forme | Sites | Note |
| --- | --- | --- |
| Littéraux hex (`#FDB913`…) | 80 | dont 4 en commentaire → 76 actifs |
| `rgba()` décimal (`rgba(253, 185, 19, 0.25)`) | 18 | **manqué par le TODO** — même couleur, autre notation |
| **Total actif** | **94** | |

Les ~10 `rgba()` restants sont dans des chaînes `className`
(`shadow-[…]`, `drop-shadow-[…]`) : ils appartiennent au chantier des classes
arbitraires, pas à celui-ci.

### Hors périmètre

Les **277 occurrences** de classes Tailwind arbitraires `-[#hex]` réparties sur
122 fichiers. C'est un chantier distinct ; les mêler rendrait la revue
illisible. Il sera réinscrit au TODO à la sortie de celui-ci.

## Ce qui rend la conversion non mécanisable

Deux raisons, dont la seconde n'était pas connue en ouvrant le chantier.

### 1. Le même hex est juste en fond et faux en texte

`tailwind.config.js:54,62` déclare `shu: '#E8442B'` et `kon: '#5D7FD3'` comme
des encres **invariantes destinées aux fonds** — un seul rouge ne peut pas tenir
4.5:1 à la fois en texte sur fond sombre et en fond sous texte crème. D'où
`accent-ink` / `info-ink` en regard, qui eux basculent avec le thème.

Conséquence : `ctx.fillStyle = '#E8442B'` pour remplir un nœud de graphe est
**correct** et ne doit pas bouger ; `style={{ color: '#E8442B' }}` pour un
chiffre est **faux à 3.97** et doit devenir `accent-ink`. Le tri se fait rôle par
rôle, jamais hex par hex.

### 2. Le thème n'est pas seulement sur `<html>`

`App.tsx:16` et `MaintenancePage.tsx:33` posent un `data-bs-theme="dark"` local
sur un sous-arbre. Une résolution via `getComputedStyle(document.documentElement)`
— ce que proposait le TODO — rendrait donc la **valeur du thème global** à des
composants qui vivent dans un sous-arbre forcé sombre. Il faut lire depuis un
élément du sous-arbre.

## Table de correspondance

Trois rôles, pas deux. La distinction entre les deux premiers est mesurée, pas
esthétique : un **fond plein** n'a qu'à porter lisiblement le texte posé dessus,
tandis qu'une **marque** (point de légende, nœud de graphe, ligne de courbe)
doit tenir 3:1 contre le fond de page. Sur le papier `#E7E7E1` de l'édition du
matin :

- `#FDB913` → **1.40:1**. Un nœud or serait invisible. L'or ne peut pas être une
  marque ; il lui faut `--color-warning-ink`.
- `#E8442B` → 3.19:1 et `#5D7FD3` → 3.10:1. Ces deux-là passent le seuil des
  éléments non-textuels et restent utilisables tels quels en marque.

| hex de nuit | **fond plein** (porte du texte) | **marque** (sur le fond de page, ≥ 3:1) | **texte / tick** (≥ 4.5:1) |
| --- | --- | --- | --- |
| `#E8442B` | `shu` — invariant, **inchangé** | `shu` — 3.19, **inchangé** | `--color-accent-ink` |
| `#5D7FD3` | `kon` — invariant, **inchangé** | `kon` — 3.10, **inchangé** | `--color-info-ink` |
| `#FDB913` | `--color-accent` (invariant) | `--color-warning-ink` — l'or échoue à 1.40 | `--color-warning-ink` |
| `#8F94A5` | — | `--color-muted` | `--color-muted` |
| `#F4F1E8` | `--color-card` | `--color-text` | `--color-text` |
| `#0F1016` | `--color-card` | `--color-card` | — |
| `#0B0C10` | `--color-bg` | `--color-bg` | `--color-text` |

**Cohérence légende / canvas.** `ToTSidebarPanel.LEGEND` décrit les couleurs des
nœuds peints par `TreeOfThoughtsPage.getNodeColor`. Les deux doivent lire le
même token, sinon la légende ment. Ce sont des marques : l'or y devient
`warning-ink` des deux côtés.

Les triplets d'`index.css` sont séparés par des **espaces** (`11 12 16`), parce
que `<alpha-value>` en dépend. Toute nouvelle valeur doit respecter cette forme.

## Architecture

### `src/hooks/useThemeInk.ts`

Un seul module, une seule responsabilité : rendre la valeur **résolue** d'un
token de couleur pour les consommateurs qui ne peuvent pas lire `var()`.

```ts
const ink = useThemeInk(containerRef);
ink.bg              // 'rgb(11 12 16)'         — canvas, Plotly, framer-motion
ink.a('text', 0.08) // 'rgba(244, 241, 232, 0.08)'
```

**Contrat :**

- **Entrée** : une `RefObject<Element | null>` désignant un élément du sous-arbre
  rendu. La valeur vient de `getComputedStyle(ref.current)`, jamais de
  `document.documentElement` — voir « raison 2 » ci-dessus.
- **Sortie** : un objet gelé exposant un getter par token (`bg`, `card`, `text`,
  `muted`, `accentInk`, `infoInk`, `warningInk`, `onAccent`) au format
  `rgb(r g b)`, plus `a(token, alpha)` au format `rgba(r, g, b, a)` — forme
  classique, la seule que `CanvasRenderingContext2D.fillStyle` accepte partout.
- **Identité stable** : l'objet est mémoïsé et ne change d'identité qu'au
  changement de thème. C'est une exigence, pas un confort : les peintres
  `force-graph` sont mémoïsés et un objet neuf à chaque rendu ferait repeindre
  le canvas à chaque frame.
- **Réactivité** : un `MutationObserver` sur `document.documentElement`
  (`class`, `data-bs-theme`, `style`). Il couvre d'un coup les trois écrivains
  du thème — `uiStore` (classe + attribut), `useThemeSync` / `CustomConfigPage`
  (classes de preset), `personalizationStore` (`--color-accent-drift` en style
  inline) — sans coupler le hook à un store.
- **Repli** : jsdom ne charge pas `index.css`, donc `getPropertyValue` rend `''`.
  Sans repli, chaque test touchant un canvas ou Plotly recevrait une couleur
  vide. Le hook retombe sur la table de nuit codée en dur. **C'est le seul
  endroit du dépôt où ces sept hex ont encore le droit d'exister.**

### Le garde-fou : `src/__tests__/night-inks.guard.test.ts`

Le TODO note que « toute la tokenisation les a ratés » parce que chaque
balayage était fondé sur les classes. Sans garde-fou, la 20ᵉ page réintroduira
le problème et personne ne le verra.

Le test balaie `src/` pour les sept couleurs **dans leurs deux notations**
(hex et `rgba()` décimal) et échoue sur toute occurrence hors liste blanche :

- `src/index.css` — la définition des tokens ;
- `frontend/tailwind.config.js` — `shu`, `kon` et les invariants ;
- `src/hooks/useThemeInk.ts` — la table de repli ;
- les chaînes `className` contenant `-[#…]` — le chantier voisin, tant qu'il est
  ouvert, avec un compteur figé qui interdit toute _nouvelle_ occurrence.

## Découpage

Cinq vagues, chacune vérifiable seule, dans cet ordre. Les effectifs par tier
ci-dessous (22 / 9 / 63) totalisent les 94 sites actifs ; ils seront figés site
par site dans le plan d'implémentation.

### Vague 1 — le hook

`useThemeInk.ts` et son test. Aucun site consommateur ne bouge. Critère de
sortie : le test du hook passe, la suite unit reste à son état de référence.

### Vague 2 — tier CSS (~22 sites)

Les sites consommés uniquement par CSS passent en `rgb(var(--color-X))`. Aucun
JS ajouté, réactivité gratuite, y compris aux presets de thème.

- `LabKit.SEAL_INKS` → consommé par `SingularityLabCard:53` en
  `style={{ borderColor, color }}` ;
- `ProfileStatsSection` — les trois `accent` (le bug à 1.73) ;
- `SocialDashboard` — les cinq props `ink` ;
- `CognitionHubPage` — `META[].hex` et `AI_INDIGO` ;
- `CyberSlider` — `accentColor` et le `background` du pouce ;
- `UniversalSearchHubPage` — `accentInk` ;
- `ToTSidebarPanel` — les quatre pastilles de légende ;
- `OpenDataPage` — `DATA_INK`.

`LabKit.INK/PANEL/PAPER/SHU/GOLD` n'ont **aucun consommateur** : ces cinq
constantes sont supprimées plutôt que converties. Seuls `SEAL_INKS` et
`AI_INDIGO` (importé par `TransparencyPage`) survivent.

### Vague 3 — tier SVG (9 sites, `LoreWorldMapPage`)

Les attributs de présentation SVG (`fill=`, `stroke=`, `stopColor=`) n'acceptent
pas `var()` en tant qu'attributs, mais `fill`, `stroke` et `stop-color` sont de
vraies propriétés CSS : les neuf sites passent en `style={{ fill: … }}` /
`style={{ stopColor: … }}`.

### Vague 4 — tier résolu (~63 sites)

C'est ici qu'atterrissent les 18 `rgba()` décimaux, en plus des hex.

`useThemeInk` branché là où une valeur résolue est indispensable :

- **Plotly** — `ArchetypeNexusPage`, `StrategyLabPage`,
  `TransparencyEvolutionChart` (`font`, `bgcolor`, `bordercolor`, `gridcolor`,
  `tickfont`, `line`, `marker`, `fillcolor`) ;
- **Recharts** — `AIUsagePage` (`AXIS_TICK`, le style de tooltip, `cursor`,
  `stroke`/`fill` d'`Area` et de `Bar`) ; les constantes au niveau module
  deviennent des valeurs calculées dans le composant ;
- **canvas / force-graph** — `TreeOfThoughtsPage` (peintre de nœud, `linkColor`,
  `linkDirectionalParticleColor`), `CharacterGraph` (`INK`, `PAPER`, `GOLD`,
  `SHU`, les `ctx.fillStyle` et `ctx.strokeStyle`). `CharacterGraph` a déjà un
  `containerRef` utilisable tel quel ;
- **framer-motion** — `CyberButton`, dont le `animate.boxShadow` interpole
  numériquement et ne peut donc pas contenir de `var()`.

### Vague 5 — le garde-fou et les commentaires

Le test de garde, puis la mise à jour des quatre commentaires qui citent un hex
(`LabKit:6-7`, `BlindtestPage:130`, `CovertestSessionSummary:56`,
`SourceFiltersModal:14`) pour qu'ils nomment le token.

## Tests

- **`useThemeInk`** : résolution depuis un conteneur portant des variables
  inline ; re-résolution après bascule de `data-bs-theme` sur `<html>` ;
  repli quand `getComputedStyle` rend `''` ; identité de l'objet stable entre
  deux rendus sans changement de thème.
- **`ProfileStatsSection`** : le chiffre ne porte plus de hex littéral — assertion
  sur la valeur de `style`, pas sur une classe.
- **Garde-fou** : voir plus haut.
- **Non-régression** : la suite unit doit finir à son état de référence.

## État de référence

Mesuré sur le HEAD de `main` (`397b1991`) dans ce worktree, avant toute
modification :

- `npx vitest run --project unit` → **1225 / 1227**.
- `OfflineMangaPage.test.tsx` → flake de charge ; passe seul (15/15).
- `TachideskExplorerPage.sourceIdentity.test.tsx:119` → **échec déterministe
  pré-existant**, sans rapport avec les couleurs (identité de source Tachidesk).
  Il reste rouge ; il sert de témoin. Si à la fin il est le seul rouge, les
  modifications de ce chantier sont propres.
