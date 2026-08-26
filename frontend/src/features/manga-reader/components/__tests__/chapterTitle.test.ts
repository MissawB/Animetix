import { describe, expect, it } from 'vitest';
import { decouperTitre } from '../chapterTitle';

describe('decouperTitre', () => {
  it('sépare le tome et retire le numéro répété', () => {
    // Le cas réel, mesuré sur MangaDex fr.
    expect(decouperTitre('Vol.11 Ch.93 - Films pourris et toi', 93)).toEqual({
      volume: 'T.11',
      titre: 'Films pourris et toi',
    });
  });

  it('retire le préfixe même sans tome', () => {
    expect(decouperTitre('Ch.2 - Où se trouve Pochita', 2)).toEqual({
      volume: null,
      titre: 'Où se trouve Pochita',
    });
  });

  it('laisse le titre INTACT si le numéro annoncé ne correspond pas', () => {
    // Une source qui numérote autrement : on ne masque rien sur un doute.
    expect(decouperTitre('Vol.1 Ch.7 - Un autre titre', 93)).toEqual({
      volume: null,
      titre: 'Vol.1 Ch.7 - Un autre titre',
    });
  });

  it('laisse intact un titre sans préfixe', () => {
    expect(decouperTitre('Romance Dawn', 1)).toEqual({ volume: null, titre: 'Romance Dawn' });
  });

  it('ne rend jamais un titre vide', () => {
    // « Vol.1 Ch.1 - » n'a rien après le tiret : le retirer laisserait la
    // ligne muette. On garde l'original.
    expect(decouperTitre('Vol.1 Ch.1 -   ', 1)).toEqual({
      volume: null,
      titre: 'Vol.1 Ch.1 -   ',
    });
  });

  it('accepte les chapitres fractionnaires', () => {
    expect(decouperTitre('Vol.2 Ch.10.5 - Bonus', 10.5)).toEqual({
      volume: 'T.2',
      titre: 'Bonus',
    });
  });

  it('supporte un titre absent', () => {
    expect(decouperTitre('', 1)).toEqual({ volume: null, titre: '' });
  });
});
