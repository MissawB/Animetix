import React from 'react';
import { renderHook, act, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { useTachideskExplorer } from '../useTachideskExplorer';
import { apiClient } from '../../../../../utils/apiClient';

// Filtres de source (Task 5-9) : ce fichier couvre spécifiquement la
// propagation de la sélection dans les requêtes du catalogue et le
// garde-fou de la barre alphabétique. Séparé de `useTachideskExplorer.test.ts`
// pour rester sous le plafond de 500 lignes du repo (voir `eslint.config.js`).
const wrapper = ({ children }: { children: React.ReactNode }) => {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return React.createElement(QueryClientProvider, { client }, children);
};

vi.mock('react-router-dom', () => ({
  useNavigate: () => vi.fn(),
}));

vi.mock('../../../../../utils/apiClient', () => ({
  apiClient: vi.fn(),
}));

vi.mock('../../../../../store/authStore', () => {
  const state = () => ({ isAuthenticated: true });
  const useAuthStore = Object.assign(
    (selector: (s: { isAuthenticated: boolean }) => unknown) => selector(state()),
    { getState: state },
  );
  return { useAuthStore };
});

const mockApiClient = vi.mocked(apiClient);

const mockSources = [
  {
    id: 'src-1',
    name: 'Source 1',
    lang: 'fr',
    iconUrl: '',
    supportsLatest: true,
    isConfigured: true,
  },
  {
    id: 'src-2',
    name: 'Source 2',
    lang: 'en',
    iconUrl: '',
    supportsLatest: true,
    isConfigured: true,
  },
];

const mockMangas = [
  {
    id: 'manga-1',
    title: 'One Piece',
    thumbnailUrl: '',
    url: '',
    status: 'ongoing',
    artist: '',
    author: '',
    description: '',
    genre: [],
    inLibrary: false,
  },
];

beforeEach(() => {
  mockApiClient.mockReset();
  mockApiClient.mockImplementation(async (url) => {
    if (url.includes('/sources/')) return mockSources;
    // Arbre de filtres : aucun filtre déclaré par défaut.
    if (url.includes('/filters/')) return [];
    if (url.includes('/extensions/')) return [];
    if (url.includes('/search/')) return { mangas: mockMangas, hasNextPage: false };
    if (url.includes('/favorite/')) return { is_favorite: false, status: null };
    return [];
  });
});

const catalogUrls = () =>
  mockApiClient.mock.calls
    .map(([url]) => String(url))
    .filter(
      (url) =>
        url.includes('/suwayomi/search/') ||
        url.includes('/suwayomi/last-page/') ||
        url.includes('/suwayomi/seek-letter/'),
    );

describe('source filters', () => {
  it('sends no filters parameter when nothing is selected', async () => {
    // La requête doit rester exactement celle d'aujourd'hui : un paramètre
    // `filters=` vide changerait la clé de cache côté serveur pour rien.
    const { result } = renderHook(() => useTachideskExplorer(), { wrapper });
    await waitFor(() => expect(result.current.selectedSource).toBe('src-1'));
    await waitFor(() => expect(catalogUrls().length).toBeGreaterThan(0));

    expect(catalogUrls().some((url) => url.includes('filters='))).toBe(false);
  });

  it('carries the applied selection on every catalogue call', async () => {
    const { result } = renderHook(() => useTachideskExplorer(), { wrapper });
    await waitFor(() => expect(result.current.selectedSource).toBe('src-1'));

    act(() => result.current.filterSelection.setDraft([{ position: 1, checkBoxState: true }]));
    act(() => result.current.filterSelection.apply());

    mockApiClient.mockClear();
    await waitFor(() => expect(catalogUrls().length).toBeGreaterThan(0));

    const encoded = encodeURIComponent('[{"position":1,"checkBoxState":true}]');
    expect(catalogUrls().every((url) => url.includes(`filters=${encoded}`))).toBe(true);
  });

  it('goes back to page 1 when a selection is applied', async () => {
    const { result } = renderHook(() => useTachideskExplorer(), { wrapper });
    await waitFor(() => expect(result.current.selectedSource).toBe('src-1'));

    act(() => result.current.goToPage(5));
    await waitFor(() => expect(result.current.page).toBe(5));

    act(() => result.current.onFiltersApplied());
    expect(result.current.page).toBe(1);
  });

  it('drops the selection when the source changes', async () => {
    // Les positions sont propres à chaque source : les réutiliser filtrerait
    // sur d'autres nœuds que ceux affichés.
    const { result } = renderHook(() => useTachideskExplorer(), { wrapper });
    await waitFor(() => expect(result.current.selectedSource).toBe('src-1'));

    act(() => result.current.filterSelection.setDraft([{ position: 1, checkBoxState: true }]));
    act(() => result.current.filterSelection.apply());
    expect(result.current.activeFilterCount).toBe(1);

    act(() => result.current.setSelectedSource('src-2'));
    expect(result.current.activeFilterCount).toBe(0);
  });
});

describe('alphabet guard', () => {
  // Échouer OUVERT serait le pire choix ici : `seek-letter` suppose un ordre
  // alphabétique, donc tant que l'arbre n'est pas connu (en cours de
  // chargement, ou définitivement inconnu après une erreur), la barre A→Z ne
  // doit JAMAIS être annoncée comme utilisable.
  it('does not announce the alphabet bar before the filter tree has arrived', async () => {
    let resolveFilters: (nodes: unknown[]) => void = () => {};
    const filtersPromise = new Promise<unknown[]>((resolve) => {
      resolveFilters = resolve;
    });

    mockApiClient.mockImplementation(async (url) => {
      if (url.includes('/sources/')) return mockSources;
      if (url.includes('/filters/')) return filtersPromise;
      if (url.includes('/search/')) return { mangas: mockMangas, hasNextPage: false };
      return [];
    });

    const { result } = renderHook(() => useTachideskExplorer(), { wrapper });
    await waitFor(() => expect(result.current.selectedSource).toBe('src-1'));

    // La source est choisie, mais l'arbre de filtres n'est pas encore arrivé :
    // pas de barre alphabétique tant qu'on ne sait pas si la source trie
    // autrement qu'alphabétiquement.
    expect(result.current.showAlphabet).toBe(false);

    await act(async () => {
      resolveFilters([]);
      await filtersPromise;
    });

    await waitFor(() => expect(result.current.showAlphabet).toBe(true));
  });

  it('does not announce the alphabet bar when /filters/ fails', async () => {
    mockApiClient.mockImplementation(async (url) => {
      if (url.includes('/sources/')) return mockSources;
      if (url.includes('/filters/')) throw new Error('suwayomi_unreachable');
      if (url.includes('/search/')) return { mangas: mockMangas, hasNextPage: false };
      return [];
    });

    const { result } = renderHook(() => useTachideskExplorer(), { wrapper });
    await waitFor(() => expect(result.current.selectedSource).toBe('src-1'));

    await waitFor(() => expect(result.current.filtersUnavailable).toBe(true));
    expect(result.current.showAlphabet).toBe(false);
  });
});
