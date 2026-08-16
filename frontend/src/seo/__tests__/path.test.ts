import { describe, expect, it } from 'vitest';
import { DEFAULT_LANGUAGE, languageFromPath, stripLanguage, swapLanguage } from '../path';

describe('langue dans le chemin', () => {
  it.each([
    ['/fr/explore/', 'fr'],
    ['/en/explore/', 'en'],
    ['/fr', 'fr'],
    ['/static/fr/explore/', 'fr'],
    ['/static/en/', 'en'],
  ])('lit %s comme %s', (pathname, expected) => {
    expect(languageFromPath(pathname)).toBe(expected);
  });

  it.each(['/explore/', '/', '/frozen/tundra/', '/static/frozen/'])(
    'ne trouve aucune langue dans %s',
    (pathname) => {
      // `frozen` commence par `fr` : le motif doit exiger une frontière.
      expect(languageFromPath(pathname)).toBeUndefined();
    },
  );

  it('retire le prefixe pour rendre la forme canonique', () => {
    expect(stripLanguage('/fr/explore/')).toBe('/explore/');
    expect(stripLanguage('/static/en/explore/')).toBe('/explore/');
    expect(stripLanguage('/explore/')).toBe('/explore/');
    expect(stripLanguage('/fr')).toBe('/');
  });

  it('echange le prefixe en preservant le reste du chemin', () => {
    expect(swapLanguage('/fr/media/Anime/21/', 'en')).toBe('/en/media/Anime/21/');
    expect(swapLanguage('/static/fr/explore/', 'en')).toBe('/static/en/explore/');
    expect(swapLanguage('/explore/', 'en')).toBe('/en/explore/');
  });

  it('a le francais pour langue par defaut', () => {
    expect(DEFAULT_LANGUAGE).toBe('fr');
  });
});
