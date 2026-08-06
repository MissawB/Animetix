import { describe, it, expect } from 'vitest';
import { parseArxivDate } from '../arxiv';
import { researchPapers } from '../papers';

describe('parseArxivDate', () => {
  it('lit l’année et le mois encodés dans les quatre premiers chiffres', () => {
    expect(parseArxivDate('arXiv:2501.12948')).toMatchObject({ year: 2025, month: 1 });
    expect(parseArxivDate('arXiv:2012.03755')).toMatchObject({ year: 2020, month: 12 });
    expect(parseArxivDate('arXiv:2106.13898')).toMatchObject({ year: 2021, month: 6 });
  });

  it('ordonne les publications dans le temps via son index', () => {
    const older = parseArxivDate('arXiv:2012.03755');
    const newer = parseArxivDate('arXiv:2606.16140');
    expect(older?.index).toBeLessThan(newer!.index);
  });

  it('renvoie null sur un identifiant non conforme plutôt que d’inventer une date', () => {
    expect(parseArxivDate('arXiv:0001')).toBeNull();
    expect(parseArxivDate('2501.12948')).toBeNull();
    expect(parseArxivDate('')).toBeNull();
  });

  it('rejette un mois hors bornes', () => {
    expect(parseArxivDate('arXiv:2513.00001')).toBeNull();
    expect(parseArxivDate('arXiv:2500.00001')).toBeNull();
  });

  // Le registre classe et regroupe par date : une source non parsable tomberait
  // dans le groupe « — » et sortirait de la bande de corpus.
  it('couvre la totalité du corpus publié', () => {
    const unparsed = researchPapers.filter((paper) => parseArxivDate(paper.source) === null);
    expect(unparsed.map((paper) => paper.id)).toEqual([]);
  });
});
