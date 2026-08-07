import { describe, it, expect, beforeEach, vi } from 'vitest';
import { readPreferences, writePreference } from './readerPreferences';
import { useReaderStore } from './useReaderStore';

describe('readerPreferences', () => {
  beforeEach(() => localStorage.clear());

  it('rend les défauts quand rien n’est stocké', () => {
    expect(readPreferences()).toEqual({
      mode: 'traditional',
      readingDirection: 'rtl',
      pageLayout: 'single',
      splitWidePages: true,
      imageWidth: 'scale-xl',
      gapSize: 'none',
      brightness: 100,
    });
  });

  it('relit ce qui a été écrit', () => {
    writePreference('readingDirection', 'ltr');
    writePreference('brightness', 40);
    expect(readPreferences().readingDirection).toBe('ltr');
    expect(readPreferences().brightness).toBe(40);
  });

  it('rejette une valeur inconnue au lieu de l’appliquer', () => {
    // C’est ce qui protège `renderMode()` d’un `switch` sans branche : un mode
    // inconnu — version antérieure (`interactive`), clé bricolée, valeur
    // tronquée — rendrait du vide sans que rien ne l’explique.
    localStorage.setItem('manga_reader_prefs', JSON.stringify({ mode: 'interactive' }));
    expect(readPreferences().mode).toBe('traditional');
  });

  it('remplace une luminosité hors bornes par le défaut dur, sans reproduire le clamp du store', () => {
    // Pas la même règle que `setBrightness` (le store), qui ramène 5 à la
    // borne la plus proche (20) : ici, une valeur stockée invalide retombe
    // sur le défaut FIXE (100), cohérent avec le reste du module — l'invalide
    // devient l'absent, pas une valeur inventée à la volée.
    localStorage.setItem('manga_reader_prefs', JSON.stringify({ brightness: 5 }));
    expect(readPreferences().brightness).toBe(100);
  });

  it('ne casse pas quand localStorage jette', () => {
    // Navigation privée : `getItem` peut lever. Ce n’est pas une raison pour
    // empêcher le lecteur de se monter.
    const spy = vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => {
      throw new Error('denied');
    });
    expect(readPreferences().mode).toBe('traditional');
    spy.mockRestore();
  });

  it('n’empêche pas un réglage quand l’écriture jette', () => {
    const spy = vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
      throw new Error('quota');
    });
    expect(() => writePreference('gapSize', 'small')).not.toThrow();
    spy.mockRestore();
  });

  it('ne stocke JAMAIS l’état de lecture', () => {
    // On passe par le VRAI store, pas par un appel direct à `writePreference` :
    // la régression que ce test doit attraper vivrait dans un setter du store
    // (`setPages`, `setCurrentPageIndex`, ...) qui écrirait dans `localStorage`
    // sans passer par `writePreference` — un appel direct à `writePreference`
    // ne toucherait jamais ce fichier-là et ne la verrait donc jamais.
    const { setPages, setCurrentPageIndex } = useReaderStore.getState();
    setPages([
      { url: 'p1.jpg', index: 0 },
      { url: 'p2.jpg', index: 1 },
    ]);
    setCurrentPageIndex(1);

    const stored = localStorage.getItem('manga_reader_prefs');
    const raw = stored ? JSON.parse(stored) : {};
    for (const forbidden of ['pages', 'currentPageIndex', 'pageDimensions', 'panningStep']) {
      expect(raw).not.toHaveProperty(forbidden);
    }
  });
});
