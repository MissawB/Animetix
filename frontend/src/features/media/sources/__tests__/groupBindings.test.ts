import { describe, it, expect } from 'vitest';
import { groupBindingsByExtension } from '../groupBindings';
import type { SourceBinding } from '../sourceBindingsService';

const binding = (over: Partial<SourceBinding>): SourceBinding => ({
  id: 1,
  source_id: '111',
  suwayomi_manga_id: '42',
  source_name: 'MangaDex',
  extension_pkg: 'pkg.mangadex',
  lang: 'en',
  matched_title: 'One Piece',
  chapter_count: 100,
  is_active: false,
  ...over,
});

describe('groupBindingsByExtension', () => {
  it('regroupe les langues sous leur extension', () => {
    const groups = groupBindingsByExtension([
      binding({ id: 1, lang: 'en' }),
      binding({ id: 2, lang: 'fr' }),
      binding({ id: 3, extension_pkg: 'pkg.scanvf', source_name: 'Scan VF', lang: 'fr' }),
    ]);

    expect(groups).toHaveLength(2);
    expect(groups[0].pkg).toBe('pkg.mangadex');
    expect(groups[0].bindings.map((b) => b.lang)).toEqual(['en', 'fr']);
    expect(groups[1].pkg).toBe('pkg.scanvf');
  });

  it('remonte en tête l extension qui porte la source active', () => {
    // La source active décide de ce que la ChapterList affiche : l'enterrer
    // sous dix extensions obligerait à la chercher.
    const groups = groupBindingsByExtension([
      binding({ id: 1, extension_pkg: 'pkg.aaa', source_name: 'AAA' }),
      binding({ id: 2, extension_pkg: 'pkg.zzz', source_name: 'ZZZ', is_active: true }),
    ]);

    expect(groups[0].pkg).toBe('pkg.zzz');
  });

  it('trie les langues par ordre alphabétique dans une extension', () => {
    const groups = groupBindingsByExtension([
      binding({ id: 1, lang: 'fr' }),
      binding({ id: 2, lang: 'de' }),
      binding({ id: 3, lang: 'en' }),
    ]);

    expect(groups[0].bindings.map((b) => b.lang)).toEqual(['de', 'en', 'fr']);
  });

  it('rend un tableau vide sans liaison', () => {
    expect(groupBindingsByExtension([])).toEqual([]);
  });

  it('une liaison sans extension est sa PROPRE extension', () => {
    // Sinon toutes les liaisons sans `extension_pkg` fusionneraient en une
    // seule et l'utilisateur en perdrait — même piège que dans
    // `groupSourcesByExtension`.
    const groups = groupBindingsByExtension([
      binding({ id: 1, extension_pkg: '', source_id: 'a' }),
      binding({ id: 2, extension_pkg: '', source_id: 'b' }),
    ]);

    expect(groups).toHaveLength(2);
  });
});
