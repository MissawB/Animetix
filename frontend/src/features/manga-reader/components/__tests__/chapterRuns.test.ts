import { describe, expect, it } from 'vitest';
import { withGaps } from '../chapterRuns';

const numeros = (ns: number[]) => withGaps(ns, (n) => n).map((item) => item.gapBefore);

describe('withGaps', () => {
  it('ne signale rien sur une suite continue', () => {
    expect(numeros([1, 2, 3, 4])).toEqual([0, 0, 0, 0]);
  });

  it('compte les chapitres absents entre deux numéros', () => {
    // Le cas mesuré sur Chainsaw Man en français : 89 chapitres manquent.
    expect(numeros([1, 2, 3, 93, 94, 95])).toEqual([0, 0, 0, 89, 0, 0]);
  });

  it('ne compte JAMAIS un trou avant le premier chapitre', () => {
    // Une source qui commence au 93 n'a pas « 92 chapitres manquants » : elle
    // n'a simplement pas de début. Le dire serait un faux.
    expect(numeros([93, 94])).toEqual([0, 0]);
  });

  it('ignore les intercalaires fractionnaires', () => {
    // 10.5 est un bonus entre 10 et 11, pas un trou.
    expect(numeros([10, 10.5, 11])).toEqual([0, 0, 0]);
  });

  it('mesure le trou quel que soit le sens de tri', () => {
    // La liste peut être rendue décroissante ; l'absence est la même.
    expect(numeros([95, 94, 93, 3, 2, 1])).toEqual([0, 0, 0, 89, 0, 0]);
  });

  it('rend les chapitres eux-mêmes intacts et dans l ordre', () => {
    const chapitres = [{ n: 1 }, { n: 5 }];
    expect(withGaps(chapitres, (c) => c.n)).toEqual([
      { chapter: { n: 1 }, gapBefore: 0 },
      { chapter: { n: 5 }, gapBefore: 3 },
    ]);
  });
});
