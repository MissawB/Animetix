import { describe, it, expect } from 'vitest';
import { suggestTitles, resolveTyped, type TitleItem } from '../suggestTitles';

const ITEMS: TitleItem[] = [
  { title: 'Sousou no Frieren', title_english: "Frieren: Beyond Journey's End", image: 'f.jpg' },
  { title: 'Shingeki no Kyojin', title_english: 'Attack on Titan', image: 'aot.jpg' },
  { title: 'Fullmetal Alchemist', title_english: 'Fullmetal Alchemist', image: 'fma.jpg' },
  { title: 'Naruto', title_english: null, image: null },
  {
    title: 'Hagane no Renkinjutsushi',
    title_english: 'Fullmetal Alchemist: Brotherhood',
    image: 'b.jpg',
  },
];

const titles = (r: TitleItem[]) => r.map((i) => i.title);

describe('suggestTitles', () => {
  it('propose dès la première lettre', () => {
    expect(titles(suggestTitles(ITEMS, 'n', []))).toEqual([
      'Naruto',
      'Sousou no Frieren',
      'Shingeki no Kyojin',
      'Hagane no Renkinjutsushi',
    ]);
  });

  it('cherche aussi dans le titre anglais', () => {
    expect(titles(suggestTitles(ITEMS, 'attack', []))).toEqual(['Shingeki no Kyojin']);
    expect(titles(suggestTitles(ITEMS, 'beyond', []))).toEqual(['Sousou no Frieren']);
  });

  it('met en tête ce qui commence par la saisie, dans une langue ou l’autre', () => {
    // « Fullmetal… » commence par f ; Frieren aussi (anglais) ; Hagane contient f.
    const r = titles(suggestTitles(ITEMS, 'f', []));
    expect(r.slice(0, 3).sort()).toEqual(
      ['Fullmetal Alchemist', 'Hagane no Renkinjutsushi', 'Sousou no Frieren'].sort(),
    );
  });

  it('ignore accents et casse', () => {
    expect(
      titles(
        suggestTitles(
          [{ title: 'Kōkaku Kidōtai', title_english: null, image: null }],
          'KOKAKU',
          [],
        ),
      ),
    ).toEqual(['Kōkaku Kidōtai']);
  });

  it('écarte les œuvres déjà proposées', () => {
    expect(titles(suggestTitles(ITEMS, 'n', ['Naruto', 'Sousou no Frieren']))).toEqual([
      'Shingeki no Kyojin',
      'Hagane no Renkinjutsushi',
    ]);
  });

  it('ne propose rien pour une saisie vide et plafonne le nombre', () => {
    expect(suggestTitles(ITEMS, '   ', [])).toEqual([]);
    expect(suggestTitles(ITEMS, 'a', [], 2)).toHaveLength(2);
  });
});

describe('resolveTyped', () => {
  it('rend le titre du catalogue pour un titre anglais tapé en entier', () => {
    expect(resolveTyped(ITEMS, 'attack on titan')).toBe('Shingeki no Kyojin');
  });
  it('laisse passer le reste tel quel', () => {
    expect(resolveTyped(ITEMS, 'Naruto')).toBe('Naruto');
    expect(resolveTyped(ITEMS, 'Inconnu')).toBe('Inconnu');
  });
});
