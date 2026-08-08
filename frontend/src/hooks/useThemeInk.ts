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
