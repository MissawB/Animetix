import { readFileSync } from 'node:fs';
import { describe, it, expect } from 'vitest';
import { SRC, walk, stripComments, DECLARE } from './darkSurfaces.guard.test';

/**
 * Revue de complétude de la Finding 2 (revue finale du chantier
 * « surfaces sombres ») — TROISIÈME BALAYAGE.
 *
 * Contexte : la revue avait nommé deux sites dans `MangaReader.tsx`
 * (`bg-anime-accent text-surface-text` sur le sélecteur de mode et le
 * bouton réglages) où l'ambre `--color-accent` — jamais redéfini en
 * édition de nuit — se retrouvait sous un sous-arbre déclaré
 * `data-bs-theme="dark"` : l'encre forcée à la nuit (crème) s'écrasait sur
 * ce fond resté clair. Mesuré : 10.56:1 (jour, correct) -> 1.53:1 (nuit
 * forcée) -> 11.29:1 avec `text-on-accent`, le jeton pensé pour une
 * surface accent pleine (`--color-on-accent`, near-black dans les DEUX
 * éditions, jamais théma-réactif au sens où il casserait ici).
 *
 * Traiter ces deux sites comme LA TOTALITÉ du défaut, au lieu d'un
 * ÉCHANTILLON à généraliser, aurait répété l'erreur qui avait laissé
 * passer `TraditionalMode.tsx` plus tôt sur ce même chantier — la revue de
 * complétude a donc balayé tout `MangaReader.tsx`, puis tout `src`. Résultat :
 * CINQ sites de plus dans `MangaReader.tsx` (lignes 179, 189, 216, 226, 270
 * après correction — mêmes jetons CSS, donc rigoureusement la même mesure),
 * zéro ailleurs (confirmé par un script Node isolé avant d'écrire ce test,
 * puis par le balayage `scanAccentClash` ci-dessous, tenu à jour).
 *
 * MÊME FAMILLE que `--color-accent` : tous les jetons `bg-brand-*`
 * (primary/secondary/danger/success/accent/warning, alias de
 * `--color-primary` etc.) et `bg-shu`/`bg-shu-bright`/`bg-kon` — aucun
 * n'est redéfini dans le bloc `[data-bs-theme='dark']` d'`index.css`
 * (seuls `bg`, `text`, `card`, `muted`, `*-ink`, `on-accent`,
 * `card-border`, `shadow-card` le sont). Le composant `<Button>` partagé
 * pose justement `text-surface-text` sur `bg-brand-primary/secondary/
 * danger/success` par défaut (`components/ui/Button.tsx`) — le MÊME
 * mécanisme, à un niveau d'indirection : n'importe quel `<Button>` sans
 * variante `outline`/`ghost` ni `className` propre, rendu dans un
 * sous-arbre déclaré, hérite du risque. Vérifié à la main pour cette revue
 * (6 consommateurs de `Modal` utilisant `<Button>`, tous variante `outline`
 * — inoffensif, le panneau du Modal est déjà sombre — ou `primary` sur
 * `bg-brand-primary`, un bleu dont la mesure va dans le même sens favorable
 * que `GraphDebuggerPage` : 3.54:1 -> 4.58:1, pas une régression). Calculé
 * aussi pour `danger` (rouge, `239 68 68`) et `success` (vert, `34 197 94`)
 * par prudence — ces deux-là REGRESSERAIENT si jamais utilisés sous un
 * sous-arbre déclaré (danger 4.86:1 -> 3.33:1 ; success 8.02:1 -> 2.02:1),
 * mais aucun usage de ces variantes n'existe aujourd'hui dans un sous-arbre
 * déclaré — noté ici pour la prochaine revue, pas corrigé faute de site.
 *
 * CE BALAYAGE EST-IL FIABLE ? PARTIELLEMENT — à dire sans ambiguïté :
 *
 *  - Cas MÊME FICHIER (la déclaration et le fond accent vivent dans le même
 *    `.tsx`, comme `MangaReader.tsx`) : oui, testable par un balayage
 *    textuel — même ligne (`bg-{famille accent} … text-surface-{text|muted}`)
 *    dans un fichier qui `DECLARE` quelque part. C'est ce que fait
 *    `scanAccentClash` ci-dessous, vérifié par mutation (voir le rapport
 *    final). Même limite structurelle que le balayage principal de
 *    `darkSurfaces.guard.test.ts` : un signal FICHIER, pas une preuve
 *    d'imbrication JSX réelle — une ligne signalée hors du sous-arbre
 *    déclaré serait un faux positif à excepter, pas un bug.
 *
 *  - Cas COMPOSITION INTER-FICHIERS (le sous-arbre déclaré d'un composant
 *    COMPOSE des enfants venus d'AUTRES fichiers — `Modal.tsx` porte sa
 *    propre déclaration, mais son contenu vient de 13 fichiers consommateurs
 *    qui ne contiennent eux-mêmes AUCUN `data-bs-theme="dark"` littéral) :
 *    NON, pas testable par un balayage textuel, à AUCUN degré. Aucune regex
 *    ne peut savoir que le JSX de `CategoryPicker.tsx` finit, à l'exécution,
 *    par rendre À L'INTÉRIEUR de l'élément déclaré dans `Modal.tsx` — ça
 *    demanderait de suivre le graphe de composition des composants, pas de
 *    lire des chaînes de classes fichier par fichier. C'est un point aveugle
 *    PERMANENT de ce garde-fou, pas un oubli à corriger plus tard : la
 *    lecture à chaque déclaration, ou à chaque nouveau composant rendu dans
 *    `Modal`, reste le seul filet — honnêtement, pas un test qui y ressemble.
 */
const ACCENT_CLASH_BG =
  /bg-(anime-accent(-dark)?|brand-(primary|secondary|danger|success|accent|warning)|shu(-bright)?|kon)(?![\w/])/;

/** Motif volontairement plus étroit que `TOKEN_TEXT` du balayage principal :
 *  seuls `text-surface-text`/`text-surface-muted` sont en cause ici — ce sont
 *  eux, précisément, que ce fix wave a mesurés et corrigés (10.56 -> 1.53 ->
 *  11.29). Les jetons d'encre (`*-ink`) sont conçus pour reposer sur des
 *  teintes fixes (voir `tailwind.config.js` : « associer à un texte ink »),
 *  et n'apparaissent dans aucun des sept sites confirmés. */
const SURFACE_TEXT_ONLY = /text-surface-(text|muted)/;

/** Aucune entrée aujourd'hui : rejoué sur tout `src` après la correction de
 *  `MangaReader.tsx`, ce balayage ne trouve plus rien (0 occurrence, vérifié
 *  en isolation avant d'écrire ce test). Prêt à recevoir une raison si un
 *  futur faux positif apparaît, sur le modèle des `EXCEPTIONS` du fichier
 *  principal. */
const ACCENT_CLASH_EXCEPTIONS: Record<string, string> = {};

function scanAccentClash(exceptions: Record<string, string> = ACCENT_CLASH_EXCEPTIONS) {
  const coupables: string[] = [];
  for (const rel of walk(SRC)) {
    if (rel.includes('__tests__') || rel.includes('.test.')) continue;
    if (rel in exceptions) continue;
    const texte = stripComments(readFileSync(SRC + '/' + rel, 'utf8'));
    if (!DECLARE.test(texte)) continue;
    const lignes = texte
      .split('\n')
      .map((l, i) => [i + 1, l] as const)
      .filter(([, l]) => ACCENT_CLASH_BG.test(l) && SURFACE_TEXT_ONLY.test(l));
    if (!lignes.length) continue;
    coupables.push(
      `${rel} — fond accent opaque fixe associé à du texte de surface ligne(s) ` +
        `${lignes.map(([i]) => i).join(', ')}\n` +
        `  Ce fond (bg-anime-accent/bg-brand-*/bg-shu/bg-kon) ne change pas entre les\n` +
        `  éditions, mais text-surface-text/muted suit le thème du document : si ce\n` +
        `  fichier déclare data-bs-theme="dark" ailleurs et que cette ligne est SOUS\n` +
        `  cet élément déclaré, l'encre de nuit forcée s'écrase sur un fond clair fixe\n` +
        `  (mesuré 10.56:1 -> 1.53:1 sur ce motif exact). Remplacer par text-on-accent,\n` +
        `  ou, si la ligne n'est pas sous l'élément déclaré, l'inscrire dans\n` +
        `  ACCENT_CLASH_EXCEPTIONS avec la raison.`,
    );
  }
  return coupables;
}

describe('surfaces accent opaques associées à du texte de surface (revue de complétude, Finding 2)', () => {
  it('aucun fond accent fixe déclaré ne porte text-surface-text/muted (cas même fichier)', () => {
    expect(scanAccentClash().join('\n\n')).toBe('');
  });

  it('chaque exception est nécessaire : sans elle, le balayage la signale à nouveau', () => {
    const inutiles = Object.keys(ACCENT_CLASH_EXCEPTIONS).filter((rel) => {
      const { [rel]: _omise, ...reste } = ACCENT_CLASH_EXCEPTIONS;
      return !scanAccentClash(reste).some((msg) => msg.startsWith(`${rel} —`));
    });
    expect(inutiles).toEqual([]);
  });
});
