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
