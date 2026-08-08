# Les couleurs de nuit hors des classes Tailwind — plan d'implémentation

> **Pour les agents :** SOUS-COMPÉTENCE REQUISE — utiliser
> `superpowers:subagent-driven-development` (recommandé) ou
> `superpowers:executing-plans` pour dérouler ce plan tâche par tâche. Les
> étapes utilisent la syntaxe `- [ ]` pour le suivi.

**But :** rendre réactives au thème les 94 couleurs de l'édition de nuit codées
en dur hors des classes Tailwind, sans toucher aux encres délibérément
invariantes, et fermer la porte aux suivantes par un test de garde.

**Architecture :** deux chemins. Les sites consommés uniquement par CSS passent
en `rgb(var(--color-X))` — zéro JS, réactivité gratuite. Les sites qui exigent
une valeur **résolue** (canvas 2D, Plotly, Recharts, `animate` framer-motion)
passent par un hook `useThemeInk(ref)` qui lit `getComputedStyle` sur un élément
du **sous-arbre** et se re-résout au changement de thème.

**Pile :** React 18 + TypeScript, Tailwind v4 (tokens `rgb(var(--x) /
<alpha-value>)`), Vitest + Testing Library, Plotly (`react-plotly.js`), Recharts,
`react-force-graph-2d`.

**Design de référence :** [`2026-08-08-hex-hors-tailwind-design.md`](./2026-08-08-hex-hors-tailwind-design.md)

## Contraintes globales

- Les triplets d'`index.css` sont **séparés par des espaces** (`11 12 16`), jamais
  par des virgules — `<alpha-value>` en dépend. Ne jamais réintroduire de virgule.
- `shu` (`#E8442B`) et `kon` (`#5D7FD3`) sont des encres **invariantes** déclarées
  dans `frontend/tailwind.config.js:54,62`. En fond plein **et** en marque, elles
  ne bougent pas. Seul leur usage en **texte** devient `accent-ink` / `info-ink`.
- `#FDB913` en **marque** (point, nœud, ligne) devient `warning-ink` : l'or mesure
  1.40:1 sur le papier `#E7E7E1` et disparaît.
- Jamais `getComputedStyle(document.documentElement)`. `App.tsx:16` et
  `MaintenancePage.tsx:33` posent un `data-bs-theme="dark"` local ; la résolution
  se fait depuis un élément du sous-arbre rendu.
- L'objet rendu par `useThemeInk` doit avoir une **identité stable** entre deux
  rendus sans changement de thème. Les peintres `force-graph` sont mémoïsés ; un
  objet neuf à chaque rendu ferait repeindre le canvas à chaque frame.
- Les commits passent par le hook pre-commit du dépôt, qui reformate le
  frontend et boucle sur les fins de ligne. **Committer avec
  `git -c core.autocrlf=false commit`**, jamais avec `--no-verify`.
- État de référence de la suite : `npx vitest run --project unit` →
  **1225 / 1227**. `TachideskExplorerPage.sourceIdentity.test.tsx:119` est rouge
  avant toute modification (identité de source Tachidesk, sans rapport) et le
  reste ; `OfflineMangaPage.test.tsx` est un flake de charge qui passe seul.
  Toute autre régression est imputable à ce chantier.
- Toutes les commandes se lancent depuis
  `.claude/worktrees/hex-couleurs-hors-tailwind/frontend`.

## Structure des fichiers

**Créés**

| Fichier | Responsabilité |
| --- | --- |
| `frontend/src/hooks/useThemeInk.ts` | Résoudre un token de couleur en valeur concrète, scopé à un sous-arbre, réactif au thème. Seul endroit du dépôt où les 7 hex de nuit subsistent (table de repli). |
| `frontend/src/hooks/__tests__/useThemeInk.test.ts` | Résolution, re-résolution, repli, stabilité d'identité. |
| `frontend/src/__tests__/nightInks.guard.test.ts` | Interdit toute réintroduction des 7 couleurs, dans leurs deux notations. |

**Modifiés** — 19 fichiers, listés tâche par tâche.

---

## Task 1 — le hook `useThemeInk`

**Fichiers**

- Créer : `frontend/src/hooks/useThemeInk.ts`
- Test : `frontend/src/hooks/__tests__/useThemeInk.test.ts`

**Interfaces**

- Consomme : rien.
- Produit :
  - `type InkToken = 'bg' | 'card' | 'text' | 'muted' | 'accentInk' | 'infoInk' | 'warningInk' | 'onAccent'`
  - `interface ThemeInk { bg: string; card: string; text: string; muted: string; accentInk: string; infoInk: string; warningInk: string; onAccent: string; a(token: InkToken, alpha: number): string }`
  - `function useThemeInk(ref: React.RefObject<Element | null>): ThemeInk`
  - Les huit propriétés rendent `'rgb(11 12 16)'` ; `a()` rend
    `'rgba(11, 12, 16, 0.18)'` (forme classique, la seule que
    `CanvasRenderingContext2D.fillStyle` accepte partout).

- [ ] **Étape 1 : écrire le test qui échoue**

Créer `frontend/src/hooks/__tests__/useThemeInk.test.ts` :

```ts
import { renderHook, act } from '@testing-library/react';
import { describe, it, expect, afterEach } from 'vitest';
import { useThemeInk } from '../useThemeInk';

/** Monte un hôte portant des variables inline : jsdom ne charge pas index.css,
 *  donc les tokens doivent être posés à la main pour tester la résolution. */
function mountHost(vars: Record<string, string>): HTMLDivElement {
  const el = document.createElement('div');
  for (const [k, v] of Object.entries(vars)) el.style.setProperty(k, v);
  document.body.appendChild(el);
  return el;
}

afterEach(() => {
  document.body.innerHTML = '';
  document.documentElement.removeAttribute('data-bs-theme');
});

describe('useThemeInk', () => {
  it('résout un token depuis l’élément référencé, pas depuis <html>', () => {
    // <html> annonce l'édition du matin, le sous-arbre force la nuit.
    document.documentElement.style.setProperty('--color-bg', '231 231 225');
    const host = mountHost({ '--color-bg': '11 12 16' });
    const ref = { current: host };

    const { result } = renderHook(() => useThemeInk(ref));

    expect(result.current.bg).toBe('rgb(11 12 16)');
  });

  it('a() rend la forme rgba classique acceptée par canvas', () => {
    const host = mountHost({ '--color-text': '244 241 232' });
    const { result } = renderHook(() => useThemeInk({ current: host }));

    expect(result.current.a('text', 0.08)).toBe('rgba(244, 241, 232, 0.08)');
  });

  it('retombe sur la table de nuit quand la variable est absente', () => {
    // jsdom sans index.css : getPropertyValue rend ''. Sans repli, les
    // consommateurs canvas/Plotly recevraient une couleur vide.
    const host = mountHost({});
    const { result } = renderHook(() => useThemeInk({ current: host }));

    expect(result.current.warningInk).toBe('rgb(253 185 19)');
    expect(result.current.bg).toBe('rgb(11 12 16)');
  });

  it('se re-résout quand data-bs-theme change sur <html>', () => {
    const host = mountHost({ '--color-text': '244 241 232' });
    const { result } = renderHook(() => useThemeInk({ current: host }));
    expect(result.current.text).toBe('rgb(244 241 232)');

    act(() => {
      host.style.setProperty('--color-text', '22 21 15');
      document.documentElement.setAttribute('data-bs-theme', 'light');
    });

    expect(result.current.text).toBe('rgb(22 21 15)');
  });

  it('garde la même identité d’objet tant que le thème ne change pas', () => {
    const host = mountHost({ '--color-bg': '11 12 16' });
    const { result, rerender } = renderHook(() => useThemeInk({ current: host }));
    const first = result.current;

    rerender();

    // Les peintres force-graph sont mémoïsés sur cet objet : une identité
    // neuve à chaque rendu ferait repeindre le canvas à chaque frame.
    expect(result.current).toBe(first);
  });
});
```

- [ ] **Étape 2 : lancer le test et vérifier qu'il échoue**

```bash
npx vitest run --project unit src/hooks/__tests__/useThemeInk.test.ts
```

Attendu : ÉCHEC — `Failed to resolve import "../useThemeInk"`.

- [ ] **Étape 3 : écrire l'implémentation**

Créer `frontend/src/hooks/useThemeInk.ts` :

```ts
import React from 'react';

/**
 * Rend la valeur RÉSOLUE d'un token de couleur, pour les consommateurs qui ne
 * peuvent pas lire `var()` : canvas 2D, Plotly, Recharts, `animate`
 * framer-motion. Partout ailleurs, préférer `rgb(var(--color-X))` en CSS —
 * c'est gratuit et ça suit aussi les presets de thème.
 *
 * La valeur est lue sur l'ÉLÉMENT RÉFÉRENCÉ, jamais sur `document
 * .documentElement` : `App.tsx` et `MaintenancePage.tsx` posent un
 * `data-bs-theme="dark"` local, et une lecture racine rendrait la couleur du
 * thème global à des composants vivant dans un sous-arbre forcé sombre.
 */

const VARS = {
  bg: '--color-bg',
  card: '--color-card',
  text: '--color-text',
  muted: '--color-muted',
  accentInk: '--color-accent-ink',
  infoInk: '--color-info-ink',
  warningInk: '--color-warning-ink',
  onAccent: '--color-on-accent',
} as const;

export type InkToken = keyof typeof VARS;

/**
 * Repli de l'édition de nuit. jsdom ne charge pas `index.css`, donc
 * `getPropertyValue` y rend `''` et sans ces valeurs chaque test touchant un
 * canvas ou un graphe recevrait une couleur vide.
 *
 * C'EST LE SEUL ENDROIT DU DÉPÔT OÙ CES SEPT COULEURS ONT ENCORE LE DROIT
 * D'EXISTER — cf. `src/__tests__/nightInks.guard.test.ts`.
 */
const FALLBACK: Record<InkToken, string> = {
  bg: '11 12 16',
  card: '15 16 22',
  text: '244 241 232',
  muted: '143 148 165',
  accentInk: '255 106 77',
  infoInk: '93 127 211',
  warningInk: '253 185 19',
  onAccent: '11 12 16',
};

export interface ThemeInk extends Record<InkToken, string> {
  /** `a('text', 0.08)` -> `'rgba(244, 241, 232, 0.08)'` — forme classique, la
   *  seule que `CanvasRenderingContext2D.fillStyle` accepte partout. */
  a(token: InkToken, alpha: number): string;
}

const TOKENS = Object.keys(VARS) as InkToken[];

function readTriplets(el: Element | null): Record<InkToken, string> {
  const style = el ? getComputedStyle(el) : null;
  const out = {} as Record<InkToken, string>;
  for (const token of TOKENS) {
    const raw = style?.getPropertyValue(VARS[token]).trim();
    out[token] = raw || FALLBACK[token];
  }
  return out;
}

function build(triplets: Record<InkToken, string>): ThemeInk {
  const ink = {
    a(token: InkToken, alpha: number) {
      const [r, g, b] = triplets[token].split(/\s+/);
      return `rgba(${r}, ${g}, ${b}, ${alpha})`;
    },
  } as ThemeInk;
  for (const token of TOKENS) ink[token] = `rgb(${triplets[token]})`;
  return Object.freeze(ink);
}

/** Clé de comparaison : deux lectures identiques doivent rendre le MÊME objet,
 *  sinon les peintres canvas mémoïsés se réinvalident à chaque rendu. */
const keyOf = (t: Record<InkToken, string>) => TOKENS.map((k) => t[k]).join('|');

export function useThemeInk(ref: React.RefObject<Element | null>): ThemeInk {
  const [triplets, setTriplets] = React.useState(() => readTriplets(null));

  const resolve = React.useCallback(() => {
    const next = readTriplets(ref.current);
    setTriplets((prev) => (keyOf(prev) === keyOf(next) ? prev : next));
  }, [ref]);

  React.useLayoutEffect(() => {
    resolve();

    // Un seul observateur couvre les trois écrivains du thème : `uiStore`
    // (classe + attribut), `useThemeSync` / `CustomConfigPage` (classes de
    // preset) et `personalizationStore` (`--color-accent-drift` inline).
    const observer = new MutationObserver(resolve);
    observer.observe(document.documentElement, {
      attributes: true,
      attributeFilter: ['class', 'data-bs-theme', 'style'],
    });
    return () => observer.disconnect();
  }, [resolve]);

  return React.useMemo(() => build(triplets), [triplets]);
}
```

- [ ] **Étape 4 : lancer le test et vérifier qu'il passe**

```bash
npx vitest run --project unit src/hooks/__tests__/useThemeInk.test.ts
```

Attendu : PASS, 5 tests.

- [ ] **Étape 5 : vérifier les types**

```bash
npx tsc --noEmit
```

Attendu : aucune erreur.

- [ ] **Étape 6 : commit**

```bash
git add src/hooks/useThemeInk.ts src/hooks/__tests__/useThemeInk.test.ts
git -c core.autocrlf=false commit -m "feat(theme): un hook qui resout un token depuis le sous-arbre, pas la racine"
```

---

## Task 2 — tier CSS — le bug à 1.73 et ses voisins

**Fichiers**

- Modifier : `frontend/src/pages/social/components/ProfileStatsSection.tsx:56,63,70`
- Modifier : `frontend/src/pages/social/SocialDashboard.tsx:100,107,114,121,128`
- Modifier : `frontend/src/pages/labs/components/ToTSidebarPanel.tsx:18-21`
- Test : `frontend/src/pages/social/components/__tests__/ProfileStatsSection.test.tsx`

**Interfaces**

- Consomme : rien de la tâche 1 — ce tier est purement CSS.
- Produit : rien que les tâches suivantes consomment.

Ces trois fichiers passent une couleur en prop, et le consommateur la pose dans
un `style`. Une chaîne `rgb(var(--color-X))` y fonctionne telle quelle.

- [ ] **Étape 1 : écrire le test qui échoue**

Créer `frontend/src/pages/social/components/__tests__/ProfileStatsSection.test.tsx` :

```tsx
import { render, screen } from '@testing-library/react';
import { describe, it, expect, vi } from 'vitest';
import { ProfileStatsSection } from '../ProfileStatsSection';

vi.mock('react-i18next', () => ({
  useTranslation: () => ({ t: (_k: string, d?: string) => d ?? _k }),
}));

describe('ProfileStatsSection', () => {
  it('peint les chiffres avec un token de thème, jamais un hex figé', () => {
    // Le jaune de nuit mesure 1.73:1 sur le papier de l'édition du matin :
    // un hex ici rend le chiffre principal illisible en clair.
    render(<ProfileStatsSection xp={42} achievementsCount={7} collectionCount={3} />);

    const value = screen.getByText('42');
    expect(value.getAttribute('style')).toContain('var(--color-warning-ink)');
    expect(value.getAttribute('style')).not.toMatch(/#[0-9a-f]{6}/i);
  });
});
```

- [ ] **Étape 2 : lancer le test et vérifier qu'il échoue**

```bash
npx vitest run --project unit src/pages/social/components/__tests__/ProfileStatsSection.test.tsx
```

Attendu : ÉCHEC — le `style` contient `rgb(253, 185, 19)` (jsdom normalise le
hex) et pas `var(--color-warning-ink)`.

- [ ] **Étape 3 : convertir les trois fichiers**

Dans `ProfileStatsSection.tsx`, les trois `accent` sont posés en
`style={{ color }}` — rôle **texte**, donc les tokens `-ink` :

```tsx
        accent="rgb(var(--color-warning-ink))"
```
```tsx
        accent="rgb(var(--color-accent-ink))"
```
```tsx
        accent="rgb(var(--color-info-ink))"
```

Dans `SocialDashboard.tsx`, la prop `ink` arrive en `style={{ color: ink }}`
(`NexusLinkCard:32`) — rôle **texte** aussi :

```tsx
            ink="rgb(var(--color-info-ink))"      {/* Archetype Nexus */}
```
```tsx
            ink="rgb(var(--color-accent-ink))"    {/* AI Debate Arena */}
```
```tsx
            ink="rgb(var(--color-warning-ink))"   {/* Ma Collection */}
```
```tsx
            ink="rgb(var(--color-text))"          {/* Clubs */}
```
```tsx
            ink="rgb(var(--color-warning-ink))"   {/* Neuro-Memory */}
```

Dans `ToTSidebarPanel.tsx`, `LEGEND` alimente
`style={{ backgroundColor: item.color }}` — rôle **marque**. Elle décrit les
nœuds peints par `TreeOfThoughtsPage.getNodeColor` (tâche 5) : les deux doivent
lire le même token, sinon la légende ment.

```tsx
const LEGEND = [
  { color: 'rgb(var(--color-text))', label: "Point d'origine" },
  // L'or mesure 1.40:1 sur papier : en marque il devient warning-ink.
  { color: 'rgb(var(--color-warning-ink))', label: 'Chemin sélectionné' },
  { color: 'rgb(var(--color-muted))', label: 'Branche élaguée' },
  // shu tient 3.19:1 sur papier — encre invariante, inchangée.
  { color: '#E8442B', label: 'Conclusion finale' },
] as const;
```

`#E8442B` reste : c'est `shu`, invariant, et il passe le seuil 3:1. Il sera mis
en liste blanche par la tâche 7.

- [ ] **Étape 4 : lancer le test et vérifier qu'il passe**

```bash
npx vitest run --project unit src/pages/social/components/__tests__/ProfileStatsSection.test.tsx
```

Attendu : PASS.

- [ ] **Étape 5 : commit**

```bash
git add src/pages/social/components/ProfileStatsSection.tsx src/pages/social/SocialDashboard.tsx src/pages/labs/components/ToTSidebarPanel.tsx src/pages/social/components/__tests__/ProfileStatsSection.test.tsx
git -c core.autocrlf=false commit -m "fix(a11y): le chiffre des cartes de profil etait a 1.73 sur papier"
```

---

## Task 3 — tier CSS — le reste, trois constantes mortes et deux vivantes

> **Corrigé en cours d'exécution (2026-08-08).** Ce plan affirmait que cinq
> constantes de `LabKit` étaient mortes. C'est faux : `AIDebateArenaPage`
> importe `SHU` et `GOLD`. La vérification à la rédaction n'avait regardé que
> les **chemins** d'import, et un import multi-ligne les avait cachés. Seules
> `INK`, `PANEL` et `PAPER` sont mortes. Les deux autres se convertissent.

**Fichiers**

- Modifier : `frontend/src/pages/labs/components/shared/LabKit.tsx:6-7,11-26`
- Modifier : `frontend/src/pages/labs/CognitionHubPage.tsx:15-17,24`
- Modifier : `frontend/src/components/forge/CyberSlider.tsx:20,39`
- Modifier : `frontend/src/pages/search/UniversalSearchHubPage.tsx:122`
- Modifier : `frontend/src/pages/social/OpenDataPage.tsx:10`
- Modifier : `frontend/src/pages/social/AIDebateArenaPage.tsx:30-31,62`
- Modifier : `frontend/src/pages/social/TransparencyPage.tsx` (import de `AI_INDIGO`)

**Interfaces**

- Consomme : rien.
- Produit : `LabKit` conserve `SEAL_INKS`, `AI_INDIGO`, `SHU` et `GOLD` parmi les
  constantes de couleur, toutes converties en tokens. `INK`, `PANEL` et `PAPER`
  disparaissent — aucun fichier ne les importe.

- [ ] **Étape 1 : établir quelles constantes sont mortes**

```bash
grep -rn "\bINK\b\|\bPANEL\b\|\bPAPER\b\|\bSHU\b\|\bGOLD\b" src --include=*.ts --include=*.tsx | grep -v "LabKit.tsx" | grep -v "CharacterGraph.tsx"
```

Attendu : des lignes pour `SHU` et `GOLD` dans
`src/pages/social/AIDebateArenaPage.tsx:17,18,30,31` — ce sont les deux
survivantes. Toutes les autres correspondances (`PANEL`, `SHU_CTA`, `GOLDEN`,
`GOLD DATASET`…) sont des constantes locales ou des mots sans rapport, qui
n'importent rien de `LabKit`. `CharacterGraph.tsx` a ses propres constantes
locales de même nom, traitées en tâche 5. Si `INK`, `PANEL` ou `PAPER`
apparaissent en import depuis `LabKit`, s'arrêter et signaler.

- [ ] **Étape 2 : supprimer les trois mortes, convertir les autres**

Dans `LabKit.tsx`, remplacer le bloc `11-26` par :

```ts
/** Encres de marque INVARIANTES, converties en tokens pour leur usage en
 *  TEXTE (bordure + couleur de sceau dans `AIDebateArenaPage`). */
export const SHU = 'rgb(var(--color-accent-ink))';
export const GOLD = 'rgb(var(--color-warning-ink))';

/** Les trois encres de sceau : shu (protocoles), kin (forge), ai (cognition).
 *  Consommées par `SingularityLabCard` en `style={{ borderColor, color }}` —
 *  rôle TEXTE, donc les tokens qui basculent avec le thème. */
export type SealInk = 'shu' | 'kin' | 'ai';
export const SEAL_INKS: Record<SealInk, string> = {
  shu: SHU,
  kin: GOLD,
  ai: 'rgb(var(--color-info-ink))',
};

/** Quatrième encre d'imprimeur (ai/gunjō, l'indigo des estampes) — réservée
 *  aux familles de labs, jamais aux actions. */
export const AI_INDIGO = 'rgb(var(--color-info-ink))';
```

- [ ] **Étape 2 bis : le suffixe alpha concaténé d'`AIDebateArenaPage`**

`AIDebateArenaPage.tsx:62` fait `` style={{ borderColor: `${ink}40` }} `` — il
colle un suffixe alpha **hexadécimal** à la couleur. Avec un hex c'était valide ;
avec `rgb(var(--x))` cela produit `rgb(var(--x))40`, du CSS invalide que le
navigateur jette en silence. La bordure disparaîtrait sans qu'aucun test ne le
voie.

Les triplets étant séparés par des espaces, la syntaxe alpha à barre oblique
fonctionne. Ajouter un champ `inkSoft` à `AGENTS` et une prop du même nom à
`ArgumentPanel` (`0x40` = 64/255 ≈ 0.25) :

```ts
const AGENTS = {
  pro: { seal: '賛', ink: GOLD, inkSoft: 'rgb(var(--color-warning-ink) / 0.25)' },
  anti: { seal: '否', ink: SHU, inkSoft: 'rgb(var(--color-accent-ink) / 0.25)' },
  judge: { seal: '裁', ink: AI_INDIGO, inkSoft: 'rgb(var(--color-info-ink) / 0.25)' },
};
```

et à la ligne 62 : `style={{ borderColor: inkSoft }}`.

Vérifier qu'aucun **autre** site du dépôt ne concatène un suffixe alpha sur une
couleur convertie :

```bash
grep -rn '\${[A-Za-z_.]*ink[A-Za-z_.]*}[0-9a-fA-F]\{2\}\|\${[A-Za-z_.]*INK[A-Za-z_.]*}[0-9a-fA-F]\{2\}' src --include=*.tsx --include=*.ts
```

Et son en-tête `6-7`, qui cite des hex, devient :

```ts
 * de l'édition de nuit). Fond `surface-bg`, texte `surface-text`, deux encres
 * d'accent : shu (`accent-ink`, voix éditoriale) et or (`warning-ink`, voix
 * données). Toute page lab se compose de : LabPage > LabHeader + panneaux +
 * LabGuide en pied de page.
```

- [ ] **Étape 3 : convertir les quatre autres fichiers**

`CognitionHubPage.tsx` — `META[].hex` finit en couleur de nœud et de cartouche
(rôle **marque**), et `AI_INDIGO` est le repli :

```ts
  archetype: { hex: 'rgb(var(--color-info-ink))', sub: 'Votre profil de goûts' },
  memory: { hex: 'rgb(var(--color-warning-ink))', sub: 'Votre mémoire IA' },
  simulator: { hex: 'rgb(var(--color-accent-ink))', sub: 'Futurs alternatifs' },
```
```ts
const AI_INDIGO = 'rgb(var(--color-info-ink))';
```

Les quatre autres entrées de `META` (`#8B5CF6`, `#F43F5E`, `#34D399`, `#38BDF8`)
sont hors palette de nuit : **ne pas y toucher**, elles relèvent d'un autre
chantier.

`CyberSlider.tsx:20` — `accentColor` est le remplissage du curseur, rôle
**marque** ; l'or y devient `warning-ink` :

```ts
  const ink =
    color === 'magenta' ? 'rgb(var(--color-accent-ink))' : 'rgb(var(--color-warning-ink))';
```

et le `background` du pouce, ligne 39, dans le bloc `<style>` — du CSS brut, où
`var()` fonctionne tel quel :

```css
          background: rgb(var(--color-text));
```

`UniversalSearchHubPage.tsx:122` — rôle **texte** :

```ts
  const accentInk =
    mode === 'visual' ? 'rgb(var(--color-warning-ink))' : 'rgb(var(--color-accent-ink))';
```

`OpenDataPage.tsx:10` — rôle **texte** :

```ts
const DATA_INK = 'rgb(var(--color-warning-ink))';
```

- [ ] **Étape 4 : vérifier types et suite**

```bash
npx tsc --noEmit
npx vitest run --project unit src/pages/labs src/pages/social src/components/forge
```

Attendu : `tsc` muet ; aucune régression dans ces répertoires.

- [ ] **Étape 5 : commit**

```bash
git add src/pages/labs/components/shared/LabKit.tsx src/pages/labs/CognitionHubPage.tsx src/components/forge/CyberSlider.tsx src/pages/search/UniversalSearchHubPage.tsx src/pages/social/OpenDataPage.tsx
git -c core.autocrlf=false commit -m "refactor(labs): les encres LabKit passent aux tokens, cinq constantes mortes partent"
```

---

## Task 4 — tier SVG — `LoreWorldMapPage`

**Fichiers**

- Modifier : `frontend/src/pages/graph/LoreWorldMapPage.tsx:165,166,169,170,208,228,258,272`

**Interfaces**

- Consomme : rien.
- Produit : rien.

Les attributs de présentation SVG (`fill=`, `stroke=`, `stopColor=`) n'acceptent
pas `var()` **en tant qu'attributs**. Mais `fill`, `stroke` et `stop-color` sont
de vraies propriétés CSS : posés dans un `style`, ils résolvent `var()`
normalement. C'est la conversion la plus simple du chantier — aucun JS.

Ces huit sites sont tous de l'or en **marque** (dégradés de halo, contour et
remplissage de plots sur la carte) : ils deviennent `warning-ink`.

- [ ] **Étape 1 : convertir les deux dégradés (`165-170`)**

```tsx
                      <stop offset="0%" style={{ stopColor: 'rgb(var(--color-warning-ink))' }} stopOpacity="0.30" />
                      <stop offset="100%" style={{ stopColor: 'rgb(var(--color-warning-ink))' }} stopOpacity="0.07" />
```
```tsx
                      <stop offset="0%" style={{ stopColor: 'rgb(var(--color-warning-ink))' }} stopOpacity="0.55" />
                      <stop offset="100%" style={{ stopColor: 'rgb(var(--color-warning-ink))' }} stopOpacity="0.18" />
```

- [ ] **Étape 2 : convertir les quatre traits et remplissages (`208, 228, 258, 272`)**

Remplacer `stroke="#fdb913"` par `style={{ stroke: 'rgb(var(--color-warning-ink))' }}`
aux lignes 208 et 272, et `fill="#fdb913"` par
`style={{ fill: 'rgb(var(--color-warning-ink))' }}` aux lignes 228 et 258.

Si l'élément porte déjà un `style`, fusionner les clés au lieu d'ajouter un
second attribut.

- [ ] **Étape 3 : vérifier qu'il ne reste rien**

```bash
grep -n "#fdb913\|#FDB913" src/pages/graph/LoreWorldMapPage.tsx
```

Attendu : aucune ligne.

- [ ] **Étape 4 : vérifier types et suite**

```bash
npx tsc --noEmit
npx vitest run --project unit src/pages/graph
```

Attendu : `tsc` muet ; aucune régression.

- [ ] **Étape 5 : commit**

```bash
git add src/pages/graph/LoreWorldMapPage.tsx
git -c core.autocrlf=false commit -m "refactor(graph): les attributs SVG de la carte passent en style pour lire var()"
```

---

## Task 5 — tier résolu — canvas et force-graph

**Fichiers**

- Modifier : `frontend/src/pages/labs/TreeOfThoughtsPage.tsx:20-33,212,217,226,227`
- Modifier : `frontend/src/pages/media/components/CharacterGraph.tsx:14-17,141,144,148,158,164,180,182`

**Interfaces**

- Consomme : `useThemeInk`, `ThemeInk`, `InkToken` de la tâche 1.
- Produit : rien.

Un `ctx.fillStyle = 'rgb(var(--x))'` ne peint rien — le canvas 2D ne connaît pas
les variables CSS. Ces deux fichiers ont besoin de la valeur résolue.

**Attention performance.** Les peintres sont passés en props à `ForceGraph2D` et
mémoïsés. Ajouter `ink` à leurs dépendances est correct **parce que** l'objet a
une identité stable (tâche 1) : il ne change qu'au basculement de thème, donc le
peintre ne se réinvalide pas à chaque frame.

- [ ] **Étape 1 : brancher `TreeOfThoughtsPage`**

`getNodeColor` est une fonction de module ; elle prend l'encre en paramètre :

```ts
import { useThemeInk, type ThemeInk } from '../../hooks/useThemeInk';

/** Les mêmes tokens que `ToTSidebarPanel.LEGEND` — si les deux divergent, la
 *  légende ment. Rôle MARQUE : l'or mesure 1.40:1 sur papier, d'où warningInk. */
const getNodeColor = (type: string, ink: ThemeInk) => {
  switch (type) {
    case 'root':
      return ink.text; // Papier
    case 'selected':
      return ink.warningInk; // Or
    case 'pruned':
      return ink.muted; // Graphite
    case 'final':
      return '#E8442B'; // Vermillon — shu, encre invariante (3.19 sur papier)
    default:
      return ink.muted;
  }
};
```

Dans le composant, poser un hôte et lire l'encre. Le conteneur du graphe sert de
référence ; s'il n'y en a pas déjà un, ajouter un `ref` sur le `div` qui
enveloppe `<ForceGraph2D>` :

```tsx
  const graphHostRef = React.useRef<HTMLDivElement>(null);
  const ink = useThemeInk(graphHostRef);
```

Puis, aux sites de peinture :

- ligne 183, la prop `nodeColor` appelle elle aussi `getNodeColor` : lui passer
  `ink` comme au peintre.
- ligne 212, l'étiquette posée **sur** le nœud. **Attention, un seul token ne
  suffit pas ici** — le plan d'origine disait `ink.onAccent` pour les deux, et
  c'était faux. L'étiquette n'est peinte que sur deux types de nœuds, dont les
  fonds divergent en mode clair :

  | nœud | étiquette | fond du nœud | couleur d'étiquette |
  | --- | --- | --- | --- |
  | `root` | `START` | `ink.text` (quasi-noir en matin) | `ink.bg` |
  | `final` | `END` | `#E8442B` shu invariant | `ink.onAccent` |

  Avec `onAccent` partout, `START` serait de l'encre sombre sur de l'encre
  sombre en édition du matin — illisible. `ink.bg` est le complément de
  `ink.text` par construction, et rend exactement le `#0B0C10` d'origine en
  édition de nuit. `END` repose sur le shu invariant, dont `on-accent` est
  précisément le partenaire mesuré (4.86 en nuit, 4.61 en matin).

  ```ts
  ctx.fillStyle = node.type === 'root' ? ink.bg : ink.onAccent;
  ```
- ligne 217 : `linkColor={() => ink.a('text', 0.08)}`
- lignes 226-227 :
  ```tsx
                      ? ink.warningInk
                      : ink.a('text', 0.12);
  ```
- l'appel à `getNodeColor(node.type)` devient `getNodeColor(node.type, ink)`, et
  `ink` rejoint le tableau de dépendances du `useCallback` du peintre.

- [ ] **Étape 2 : brancher `CharacterGraph`**

Ce fichier a déjà un `containerRef` (`:31`) — le réutiliser tel quel. Supprimer
les quatre constantes de module `14-17` et lire l'encre dans le composant :

```ts
import { useThemeInk } from '../../../hooks/useThemeInk';
```
```ts
  const ink = useThemeInk(containerRef);
```

Correspondances, rôle par rôle :

| Ligne | Avant | Après | Rôle |
| --- | --- | --- | --- |
| 141 | `` `rgba(11, 12, 16, ${0.18 * (1 - h)})` `` | `ink.a('bg', 0.18 * (1 - h))` | voile |
| 144 | `'#0F1016'` | `ink.card` | fond du médaillon |
| 148 | `GOLD` | `ink.warningInk` | initiale sur le médaillon |
| 158 | `GOLD` | `ink.warningInk` | anneau — marque |
| 164 | `SHU` | `'#E8442B'` — shu invariant, **inchangé** | anneau de survol |
| 180 | `'rgba(11, 12, 16, 0.9)'` | `ink.a('bg', 0.9)` | liseré du nom |
| 182 | `GOLD` / `PAPER` | `ink.warningInk` / `ink.a('text', 0.9)` | nom |

`ink` rejoint les dépendances du `useCallback` du peintre, aux côtés de
`lerpFactor`.

- [ ] **Étape 3 : vérifier qu'il ne reste que le shu**

```bash
grep -n "#FDB913\|#8F94A5\|#F4F1E8\|#0F1016\|#0B0C10\|#5D7FD3\|rgba(11, 12, 16\|rgba(244, 241, 232" src/pages/labs/TreeOfThoughtsPage.tsx src/pages/media/components/CharacterGraph.tsx
```

Attendu : aucune ligne. Seuls les deux `#E8442B` subsistent, volontairement.

- [ ] **Étape 4 : vérifier types et suite**

```bash
npx tsc --noEmit
npx vitest run --project unit src/pages/labs src/pages/media
```

Attendu : `tsc` muet ; aucune régression.

- [ ] **Étape 5 : commit**

```bash
git add src/pages/labs/TreeOfThoughtsPage.tsx src/pages/media/components/CharacterGraph.tsx
git -c core.autocrlf=false commit -m "refactor(canvas): les peintres force-graph lisent l'encre resolue du theme"
```

---

## Task 6 — tier résolu — Plotly, Recharts, framer-motion

**Fichiers**

- Modifier : `frontend/src/pages/social/ArchetypeNexusPage.tsx:20,124,125,280,285,286,287,293,294,298,299`
- Modifier : `frontend/src/pages/labs/StrategyLabPage.tsx:242,247,248,249,254,260,291,292,293,298,303`
- Modifier : `frontend/src/pages/social/components/TransparencyEvolutionChart.tsx:32,33,43,44,49,50,55`
- Modifier : `frontend/src/pages/auth/AIUsagePage.tsx:32,35,36,39,224,225,231,233,253,254,260`
- Modifier : `frontend/src/components/forge/CyberButton.tsx:19-21`

**Interfaces**

- Consomme : `useThemeInk` de la tâche 1.
- Produit : rien.

Plotly sérialise sa configuration vers du SVG et du WebGL sans passer par la
cascade CSS ; Recharts pose plusieurs de ses couleurs en attributs SVG ; et le
`animate` de framer-motion **interpole numériquement** ses valeurs, donc ne peut
contenir aucun `var()`. Les trois exigent des valeurs résolues.

Dans chacun de ces fichiers, poser un `ref` sur le conteneur du graphique et
appeler `useThemeInk`. Les constantes au **niveau module** deviennent des
valeurs calculées **dans** le composant — c'est le point le plus facile à rater.

- [ ] **Étape 1 : les trois graphiques Plotly**

Correspondances communes aux trois fichiers :

| Clé Plotly | Rôle | Valeur |
| --- | --- | --- |
| `font.color`, `hoverlabel.font.color` | texte | `ink.text` |
| `tickfont.color`, `legend.font.color` | texte | `ink.muted` |
| `hoverlabel.bgcolor` | fond plein | `ink.card` |
| `hoverlabel.bordercolor` | marque | `ink.a('text', 0.15)` |
| `gridcolor` | marque | `ink.a('text', 0.05)` |
| `line.color`, `marker.color` (or) | marque | `ink.warningInk` |
| `fillcolor` (or) | marque | `ink.a('warningInk', 0.15)` |

Exemple sur `TransparencyEvolutionChart.tsx`, qui est le plus court des trois —
les deux autres suivent la même mécanique :

```tsx
  const chartRef = React.useRef<HTMLDivElement>(null);
  const ink = useThemeInk(chartRef);
```
```tsx
      <div className="h-[420px]" ref={chartRef}>
```
```tsx
                line: { color: ink.warningInk, width: 4, shape: 'spline' },
                fillcolor: ink.a('warningInk', 0.15),
```
```tsx
              xaxis: {
                gridcolor: ink.a('text', 0.05),
                tickfont: { color: ink.muted, size: 10 },
```
```tsx
              font: { family: 'Montserrat', color: ink.text },
```

Dans `ArchetypeNexusPage.tsx`, `NEXUS_INK` (`:20`) est une constante de module
consommée en CSS : elle passe en `'rgb(var(--color-info-ink))'`, sans hook.
Seules les clés Plotly (`124, 125, 280, 285-287, 293, 294, 298, 299`) passent
par `ink`.

**Mais deux sites y concatènent un suffixe alpha hexadécimal** — le même piège
qu'`AIDebateArenaPage` en tâche 3, découvert par la grep de sa tâche :

```
:167  style={{ borderColor: `${NEXUS_INK}66`, color: NEXUS_INK }}
:352  style={{ backgroundColor: `${NEXUS_INK}1a`, color: NEXUS_INK }}
```

Convertir `NEXUS_INK` **sans** traiter ces deux lignes produit
`rgb(var(--color-info-ink))66`, du CSS invalide que le navigateur jette en
silence : la bordure du médaillon et le fond des pastilles numérotées
disparaissent, sans qu'aucun test ne le voie. Ajouter deux constantes en
syntaxe alpha à barre oblique (`0x66` = 102/255 ≈ 0.4 ; `0x1a` = 26/255 ≈ 0.1) :

```ts
const NEXUS_INK = 'rgb(var(--color-info-ink))';
const NEXUS_INK_SOFT = 'rgb(var(--color-info-ink) / 0.4)';
const NEXUS_INK_FAINT = 'rgb(var(--color-info-ink) / 0.1)';
```

et les employer aux lignes 167 et 352 à la place des concaténations.

**Avant de committer**, relancer la grep générale — celle du plan d'origine ne
matchait que les identifiants contenant `ink` et a laissé passer un
`${node.hex}66` :

```bash
grep -rnE '\$\{[A-Za-z_][A-Za-z0-9_.]*\}[0-9a-fA-F]{2}\b' src --include=*.tsx --include=*.ts
```

Attendu après cette tâche : aucune ligne.

- [ ] **Étape 2 : Recharts dans `AIUsagePage`**

`AXIS_TICK` (`:32`) et `TOOLTIP_STYLE` (`:34-40`) sont des constantes de module :
elles deviennent des `useMemo` dans le composant.

```tsx
  const chartRef = React.useRef<HTMLDivElement>(null);
  const ink = useThemeInk(chartRef);

  const axisTick = React.useMemo(() => ({ fill: ink.muted, fontSize: 10 }), [ink]);
  const tooltipStyle = React.useMemo(
    () => ({
      background: ink.bg,
      border: `1px solid ${ink.a('text', 0.15)}`,
      borderRadius: 8,
      fontSize: 12,
      color: ink.text,
    }),
    [ink],
  );
```

Puis remplacer les usages : `AXIS_TICK` → `axisTick`, `TOOLTIP_STYLE` →
`tooltipStyle`, `labelStyle={{ color: '#8F94A5' }}` (`224`, `253`) →
`labelStyle={{ color: ink.muted }}`, `cursor={{ stroke: '#FDB913',
strokeOpacity: 0.25 }}` (`225`) → `cursor={{ stroke: ink.warningInk,
strokeOpacity: 0.25 }}`, `cursor={{ fill: 'rgba(143,148,165,0.1)' }}` (`254`) →
`cursor={{ fill: ink.a('muted', 0.1) }}`, et les `stroke`/`fill` de l'`Area`
(`231`, `233`) et de la `Bar` (`260`) → `ink.warningInk` et `ink.muted`.

Le `ref` va sur le conteneur qui enveloppe les `<ResponsiveContainer>`.

- [ ] **Étape 3 : `CyberButton`**

Le halo respirant est une animation framer-motion : elle interpole les trois
`boxShadow` numériquement, donc aucun `var()` n'y est possible.

```tsx
  const hostRef = React.useRef<HTMLButtonElement>(null);
  const ink = useThemeInk(hostRef);
```
```tsx
      animate={{
        boxShadow: [
          `0 0 18px ${ink.a('warningInk', 0.25)}`,
          `0 0 34px ${ink.a('accentInk', 0.4)}`,
          `0 0 18px ${ink.a('warningInk', 0.25)}`,
        ],
      }}
```

Poser `ref={hostRef}` sur le `motion.button`. Sa classe contient aussi
`from-[#FDB913] to-[#E8442B]` : c'est une classe Tailwind arbitraire, **hors
périmètre**, on n'y touche pas.

- [ ] **Étape 4 : vérifier types et suite**

```bash
npx tsc --noEmit
npx vitest run --project unit src/pages/social src/pages/labs src/pages/auth src/components/forge
```

Attendu : `tsc` muet ; aucune régression.

- [ ] **Étape 5 : commit**

```bash
git add src/pages/social/ArchetypeNexusPage.tsx src/pages/labs/StrategyLabPage.tsx src/pages/social/components/TransparencyEvolutionChart.tsx src/pages/auth/AIUsagePage.tsx src/components/forge/CyberButton.tsx
git -c core.autocrlf=false commit -m "refactor(charts): Plotly, Recharts et le halo de la forge lisent l'encre resolue"
```

---

## Task 7 — le garde-fou

**Fichiers**

- Créer : `frontend/src/__tests__/nightInks.guard.test.ts`
- Modifier : `frontend/src/pages/games/BlindtestPage.tsx:130` (commentaire)
- Modifier : `frontend/src/pages/games/components/CovertestSessionSummary.tsx:56` (commentaire)
- Modifier : `frontend/src/pages/explore/tachidesk/filters/SourceFiltersModal.tsx:14` (commentaire)

**Interfaces**

- Consomme : rien.
- Produit : rien.

Le TODO note que « toute la tokenisation les a ratés » parce que chaque balayage
était fondé sur les classes. Sans ce test, la 20ᵉ page réintroduira le problème
et personne ne le verra.

- [ ] **Étape 1 : écrire le test**

Créer `frontend/src/__tests__/nightInks.guard.test.ts` :

```ts
import { readFileSync, readdirSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { describe, it, expect } from 'vitest';

// Le frontend est en `"type": "module"` : `__dirname` n'existe pas ici.
const SRC = join(dirname(fileURLToPath(import.meta.url)), '..');

/** Parcours maison, en chemins POSIX. Volontairement sans dépendance : les
 *  globbers présents dans node_modules ne sont que des dépendances
 *  TRANSITIVES de Vite et peuvent disparaître à une montée de version. */
function walk(dir: string, prefix = ''): string[] {
  const out: string[] = [];
  for (const entry of readdirSync(dir, { withFileTypes: true })) {
    const rel = prefix ? `${prefix}/${entry.name}` : entry.name;
    if (entry.isDirectory()) out.push(...walk(join(dir, entry.name), rel));
    else if (/\.(ts|tsx|css)$/.test(entry.name)) out.push(rel);
  }
  return out;
}

/** Les sept couleurs de l'édition de nuit, dans leurs DEUX notations. Le TODO
 *  d'origine ne comptait que les hex et a manqué 18 sites en rgba() décimal. */
const NIGHT_INKS: Array<{ name: string; re: RegExp }> = [
  { name: '#FDB913 (or)', re: /#fdb913\b|rgba?\(\s*253\s*,\s*185\s*,\s*19\b/gi },
  { name: '#8F94A5 (graphite)', re: /#8f94a5\b|rgba?\(\s*143\s*,\s*148\s*,\s*165\b/gi },
  { name: '#F4F1E8 (papier)', re: /#f4f1e8\b|rgba?\(\s*244\s*,\s*241\s*,\s*232\b/gi },
  { name: '#0F1016 (panneau)', re: /#0f1016\b|rgba?\(\s*15\s*,\s*16\s*,\s*22\b/gi },
  { name: '#0B0C10 (encre)', re: /#0b0c10\b|rgba?\(\s*11\s*,\s*12\s*,\s*16\b/gi },
  // shu et kon sont des encres INVARIANTES (tailwind.config.js) : elles restent
  // légitimes en fond plein et en marque, mais jamais en texte. On les surveille
  // quand même pour que toute nouvelle occurrence soit un choix conscient.
  { name: '#E8442B (shu)', re: /#e8442b\b|rgba?\(\s*232\s*,\s*68\s*,\s*43\b/gi },
  { name: '#5D7FD3 (kon)', re: /#5d7fd3\b|rgba?\(\s*93\s*,\s*127\s*,\s*211\b/gi },
];

/** Fichiers autorisés à contenir ces valeurs, avec la raison. */
const ALLOWED = new Set([
  'index.css', // la définition des tokens
  'hooks/useThemeInk.ts', // la table de repli
]);

/** Occurrences tolérées ailleurs, gelées à leur compte actuel : ce sont soit
 *  des encres invariantes utilisées à bon escient, soit des classes Tailwind
 *  arbitraires `-[#hex]` qui relèvent du chantier voisin. Le compte est FIGÉ —
 *  toute nouvelle occurrence fait échouer ce test. Baisser un chiffre quand on
 *  en supprime ; ne jamais l'augmenter. */
const FROZEN: Record<string, number> = {
  // rempli à l'étape 2
};

function scan() {
  const counts: Record<string, number> = {};
  for (const key of walk(SRC)) {
    if (ALLOWED.has(key)) continue;
    if (key.includes('__tests__/nightInks.guard')) continue;
    const text = readFileSync(join(SRC, key), 'utf8');
    let n = 0;
    // `lastIndex` persiste sur une regex /g réutilisée : on repart de zéro,
    // sinon un fichier sur deux serait scanné à partir du mauvais décalage.
    for (const { re } of NIGHT_INKS) {
      re.lastIndex = 0;
      n += (text.match(re) ?? []).length;
    }
    if (n > 0) counts[key] = n;
  }
  return counts;
}

describe('couleurs de l’édition de nuit', () => {
  it('n’apparaît dans aucun fichier hors liste blanche et compte figé', () => {
    const found = scan();
    const offenders: string[] = [];

    for (const [file, n] of Object.entries(found)) {
      const allowed = FROZEN[file] ?? 0;
      if (n > allowed) {
        offenders.push(
          `${file} : ${n} occurrence(s), ${allowed} tolérée(s).\n` +
            `  Une couleur de nuit codée en dur ne suit pas le thème et casse\n` +
            `  l'édition du matin. Utiliser une classe Tailwind tokenisée, ou\n` +
            `  rgb(var(--color-X)) en CSS, ou le hook useThemeInk pour un canvas,\n` +
            `  Plotly, Recharts ou une animation framer-motion.\n` +
            `  Voir docs/plans/2026-08-08-hex-hors-tailwind-design.md`,
        );
      }
    }

    expect(offenders.join('\n\n')).toBe('');
  });

  it('le compte figé ne contient pas d’entrée périmée', () => {
    // Si un fichier est nettoyé mais reste listé, l'entrée doit disparaître,
    // sinon le garde-fou se relâche en silence.
    const found = scan();
    const stale = Object.keys(FROZEN).filter((f) => (found[f] ?? 0) < FROZEN[f]);
    expect(stale).toEqual([]);
  });

  it('personne ne colle un suffixe alpha hexadécimal sur une couleur', () => {
    // `${ink}66` était valide tant que `ink` était un hex. Avec un token
    // `rgb(var(--x))`, cela produit `rgb(var(--x))66` — du CSS invalide que le
    // navigateur jette EN SILENCE : la bordure disparaît et aucun test ne le
    // voit. Ce chantier a trouvé trois sites de cette forme, dont un introduit
    // par sa propre conversion. La syntaxe correcte est la barre oblique :
    // `rgb(var(--x) / 0.4)`, que les triplets séparés par espaces permettent.
    const CONCAT = /\$\{[A-Za-z_][A-Za-z0-9_.]*\}[0-9a-fA-F]{2}\b/g;
    const offenders: string[] = [];

    for (const key of walk(SRC)) {
      if (key.includes('__tests__/nightInks.guard')) continue;
      const text = readFileSync(join(SRC, key), 'utf8');
      text.split('\n').forEach((line, i) => {
        CONCAT.lastIndex = 0;
        if (CONCAT.test(line)) offenders.push(`${key}:${i + 1} — ${line.trim()}`);
      });
    }

    expect(offenders.join('\n')).toBe('');
  });
});
```

Ce second test est le vrai legs du chantier. Le premier empêche de réintroduire
une couleur ; celui-ci empêche de casser une couleur déjà convertie — un mode
d'échec sans symptôme, que ni le typage, ni le lint, ni un test de rendu ne
voient passer.

- [ ] **Étape 2 : geler le compte réel**

Lancer le test une première fois : il échoue en listant chaque fichier restant
et son compte. Reporter ces couples dans `FROZEN`, en groupant par raison et en
commentant chaque groupe (encre invariante volontaire / classe Tailwind
arbitraire du chantier voisin).

```bash
npx vitest run --project unit src/__tests__/nightInks.guard.test.ts
```

Ne rien y inscrire qui ne soit l'un de ces deux cas : si une occurrence est un
vrai reliquat, la corriger plutôt que la geler.

- [ ] **Étape 3 : vérifier que le garde-fou mord**

Ajouter temporairement `const x = '#FDB913';` dans n'importe quel composant, puis :

```bash
npx vitest run --project unit src/__tests__/nightInks.guard.test.ts
```

Attendu : ÉCHEC nommant ce fichier. Retirer la ligne, relancer, attendu : PASS.
Sans cette vérification par mutation, un test qui ne balaie rien passerait tout
aussi bien — le dépôt a déjà connu des tests vacuous.

- [ ] **Étape 4 : mettre les trois commentaires à jour**

Ces commentaires expliquent un calcul de contraste en citant un hex. Ils
resteraient justes, mais le garde-fou les compterait. Les reformuler pour nommer
le token :

- `BlindtestPage.tsx:130` et `CovertestSessionSummary.tsx:56` : remplacer
  « le panneau #0F1016 » par « le panneau `surface-card` ».
- `SourceFiltersModal.tsx:14` : remplacer « `#E8442B` est la couleur du bouton
  “Scanner” » par « `shu` est la couleur du bouton “Scanner” ».

- [ ] **Étape 5 : commit**

```bash
git add src/__tests__/nightInks.guard.test.ts src/pages/games/BlindtestPage.tsx src/pages/games/components/CovertestSessionSummary.tsx src/pages/explore/tachidesk/filters/SourceFiltersModal.tsx
git -c core.autocrlf=false commit -m "test(theme): un garde-fou qui refuse toute nouvelle couleur de nuit codee en dur"
```

---

## Task 8 — vérification finale et TODO

**Fichiers**

- Modifier : `TODO.md` (racine du dépôt)

- [ ] **Étape 1 : la suite complète**

```bash
npx vitest run --project unit
```

Attendu : `TachideskExplorerPage.sourceIdentity` seul rouge — l'échec
pré-existant. Tout autre rouge est une régression de ce chantier et doit être
corrigé avant de continuer.

- [ ] **Étape 2 : types et lint**

```bash
npx tsc --noEmit
npx eslint .
```

Attendu : muets tous les deux.

- [ ] **Étape 3 : vérification visuelle dans les deux éditions**

Ce chantier corrige des contrastes ; une suite verte ne le prouve pas. Lancer
l'API simulée et Vite (cf. la note « Frontend visual check via mock API »), puis
basculer le thème et regarder les pages les plus touchées : `/social/dashboard/`
(les cartes Nexus), le profil (les trois chiffres, le bug d'origine),
`/labs/tree-of-thoughts/` (nœuds **et** légende, qui doivent s'accorder),
`/account/ai-usage/` (les deux graphiques Recharts), `/social/archetype-nexus/`
et `/labs/strategy/` (Plotly), et la carte du lore.

Vérifier en particulier qu'aucune marque n'a disparu sur le papier — c'est le
mode d'échec propre à ce chantier.

- [ ] **Étape 4 : fermer la ligne du TODO**

Cocher la ligne des 84 couleurs et la remplacer par ce qu'elle a découvert :

```markdown
- [x] **94 couleurs de nuit vivaient hors des classes Tailwind** — _(fermé 2026-08-08)_
      hook `useThemeInk` scopé au sous-arbre + `rgb(var(--…))` en CSS, garde-fou
      dans `src/__tests__/nightInks.guard.test.ts`. Le décompte du TODO (84) ne
      voyait que les hex : 18 sites de plus vivaient en `rgba()` décimal.
- [ ] **277 classes Tailwind arbitraires `-[#hex]` sur 122 fichiers** —
      _(isolé 2026-08-08 en fermant les littéraux JS)_ même dette, autre forme :
      des couleurs codées en dur dans des `className`. Le garde-fou les tolère
      avec un compte FIGÉ (`FROZEN`), donc leur nombre ne peut plus croître.
      Attention : `shu` et `kon` sont des encres invariantes légitimes, et l'or
      mesure 1.40:1 sur papier — le tri se fait rôle par rôle, jamais hex par hex.
```

- [ ] **Étape 5 : commit**

```bash
git add TODO.md
git -c core.autocrlf=false commit -m "docs(todo): ferme les couleurs hors classes, isole les classes arbitraires"
```

---

## Auto-revue

**Couverture du design.** Les cinq vagues du design sont couvertes : hook
(tâche 1), tier CSS (tâches 2 et 3), tier SVG (tâche 4), tier résolu (tâches 5 et
6), garde-fou et commentaires (tâche 7). La table de correspondance à trois rôles
est appliquée site par site, et le point où le design est le plus facile à
trahir — la cohérence entre `LEGEND` et `getNodeColor` — est nommé des deux côtés
(tâches 2 et 5).

**Types.** `ThemeInk`, `InkToken` et `useThemeInk` sont définis une fois en tâche
1 et repris à l'identique en tâches 5 et 6. `SEAL_INKS` et `SealInk` gardent leur
signature ; seules leurs valeurs changent.

**Ce que le plan ne couvre pas.** Les 277 classes Tailwind arbitraires, gelées
par le garde-fou et réinscrites au TODO. Les quatre couleurs hors palette de
`CognitionHubPage.META` (`#8B5CF6`, `#F43F5E`, `#34D399`, `#38BDF8`), signalées
en tâche 3 et laissées telles quelles.
