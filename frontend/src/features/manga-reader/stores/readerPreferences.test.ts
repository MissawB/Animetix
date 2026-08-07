import { describe, it, expect, beforeEach, vi } from 'vitest';
import { readPreferences, writePreference } from './readerPreferences';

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

  it('borne la luminosité comme le store le fait', () => {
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
    writePreference('mode', 'webtoon');
    const raw = JSON.parse(localStorage.getItem('manga_reader_prefs')!);
    for (const forbidden of ['pages', 'currentPageIndex', 'pageDimensions', 'panningStep']) {
      expect(raw).not.toHaveProperty(forbidden);
    }
  });
});
