/** Les trous d'une série de chapitres, calculés à part pour être testables.
 *
 *  Une source de scantrad ne publie presque jamais une suite continue. La
 *  mesure du 2026-08-26 sur Chainsaw Man en français : les chapitres 1, 2, 3,
 *  puis 93, 94, 95. Rendue à plat, cette falaise est INVISIBLE — on choisit la
 *  source, on lit trois chapitres, on tombe dessus. C'est pourtant le seul fait
 *  qui décide entre deux sources.
 */

export interface ChapterRunItem<T> {
  chapter: T;
  /** Nombre de chapitres manquants JUSTE AVANT celui-ci. 0 = suite continue. */
  gapBefore: number;
}

/** Tolérance de comparaison : les numéros sont des flottants (chapitres .5). */
const EPSILON = 0.01;

/**
 * Annote chaque chapitre du nombre de numéros absents qui le précèdent.
 *
 * Les écarts fractionnaires ne comptent PAS : entre 10 et 10.5 il ne manque
 * rien, c'est un bonus intercalaire. Seul un écart entier ≥ 2 est un trou.
 */
export function withGaps<T>(chapters: T[], numberOf: (chapter: T) => number): ChapterRunItem<T>[] {
  return chapters.map((chapter, index) => {
    if (index === 0) return { chapter, gapBefore: 0 };

    const ecart = Math.abs(numberOf(chapter) - numberOf(chapters[index - 1]));
    const estEntier = Number.isFinite(ecart) && Math.abs(ecart - Math.round(ecart)) < EPSILON;
    const manquants = Math.round(ecart) - 1;

    return { chapter, gapBefore: estEntier && manquants >= 1 ? manquants : 0 };
  });
}
