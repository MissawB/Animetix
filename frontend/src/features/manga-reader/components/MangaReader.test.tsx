import { render, screen } from '@testing-library/react';
import { MangaReader } from './MangaReader';
import { describe, it, expect, vi } from 'vitest';

const mockStoreState = {
  mode: 'webtoon',
  pages: [],
  currentPageIndex: 0,
  readingDirection: 'rtl',
  pageLayout: 'single',
  splitWidePages: true,
  imageWidth: 'scale-xl',
  gapSize: 'none',
  brightness: 100,
  setMode: vi.fn(),
  setPages: vi.fn(),
  setCurrentPageIndex: vi.fn(),
  setReadingDirection: vi.fn(),
  setPageLayout: vi.fn(),
  setSplitWidePages: vi.fn(),
  setImageWidth: vi.fn(),
  setGapSize: vi.fn(),
  setBrightness: vi.fn(),
  goToNextPage: vi.fn(),
  goToPrevPage: vi.fn(),
};

vi.mock('../stores/useReaderStore', () => {
  return {
    useReaderStore: Object.assign(() => mockStoreState, {
      getState: () => mockStoreState,
    }),
  };
});

describe('MangaReader', () => {
  // Les trois modes s'affichaient tels quels — `webtoon`, `traditional`,
  // `translate` — parce que le selecteur rendait la valeur brute `{m}` au lieu
  // de passer par `t()`. Ce test l'assertait litteralement, et figeait donc le
  // defaut : il faisait partie du probleme.
  it('traduit les libelles des trois modes de lecture', () => {
    render(<MangaReader />);
    expect(screen.getByText('Webtoon')).toBeDefined();
    expect(screen.getByText('Traditionnel')).toBeDefined();
    expect(screen.getByText('Traduction')).toBeDefined();
  });

  it("n'affiche plus jamais l'identifiant technique d'un mode", () => {
    render(<MangaReader />);
    // Garde de direction : sans lui, on satisferait le test ci-dessus en
    // ajoutant les libelles A COTE des chaines brutes.
    expect(screen.queryByText('webtoon')).toBeNull();
    expect(screen.queryByText('traditional')).toBeNull();
    expect(screen.queryByText('translate')).toBeNull();
  });
});

// --- Le panneau ne doit montrer QUE des reglages qui agissent ---------------
//
// Carte des reglages effectivement honores, mesuree le 2026-09-09 en lisant
// les trois modes :
//
//   reglage           traditional  webtoon  translate
//   readingDirection      oui        non       non
//   pageLayout            oui        non       non
//   splitWidePages        oui        non       non
//   imageWidth            oui        oui       non
//   gapSize               non        oui       non
//   brightness       applique globalement par MangaReader, donc partout
//
// En mode traduction, CINQ reglages sur six etaient donc affiches et inertes
// -- l'item du TODO n'en nommait que deux. Un reglage qui ne fait rien est
// pire qu'un reglage absent : l'utilisateur croit avoir agi.

import { fireEvent } from '@testing-library/react';

const ouvrirLesReglages = () => {
  fireEvent.click(screen.getByTitle('Paramètres du lecteur'));
};

describe('MangaReader — le panneau de réglages suit le mode', () => {
  const reglages = () => ({
    sens: document.getElementById('reader-reading-direction'),
    affichage: document.getElementById('reader-page-layout'),
    largeur: document.getElementById('reader-image-width'),
    espacement: document.getElementById('reader-gap-size'),
    luminosite: screen.queryByText('Luminosité'),
  });

  it('en mode TRADUCTION, n’expose que la luminosité', () => {
    mockStoreState.mode = 'translate';
    render(<MangaReader />);
    ouvrirLesReglages();

    const r = reglages();
    expect(r.sens).toBeNull();
    expect(r.affichage).toBeNull();
    expect(r.largeur).toBeNull();
    expect(r.espacement).toBeNull();
    expect(r.luminosite).not.toBeNull();
  });

  it('en mode TRADITIONNEL, expose sens, affichage et largeur', () => {
    mockStoreState.mode = 'traditional';
    render(<MangaReader />);
    ouvrirLesReglages();

    const r = reglages();
    expect(r.sens).not.toBeNull();
    expect(r.affichage).not.toBeNull();
    expect(r.largeur).not.toBeNull();
    expect(r.espacement).toBeNull();
  });

  it('en mode WEBTOON, expose espacement et largeur, mais pas le sens', () => {
    mockStoreState.mode = 'webtoon';
    render(<MangaReader />);
    ouvrirLesReglages();

    const r = reglages();
    expect(r.espacement).not.toBeNull();
    expect(r.largeur).not.toBeNull();
    expect(r.sens).toBeNull();
    expect(r.affichage).toBeNull();
  });
});
