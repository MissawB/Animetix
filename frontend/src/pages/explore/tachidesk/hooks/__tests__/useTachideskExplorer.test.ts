import React from 'react';
import { renderHook, act, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { useTachideskExplorer } from '../useTachideskExplorer';
import { apiClient } from '../../../../../utils/apiClient';

// useMangaProgress (Task 9) est un hook React Query : il faut un QueryClient
// dans l'arbre, même pour ce test de hook « nu ».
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

// Contrôle l'état d'authentification consommé par handleExtensionAction (via
// `.getState()`) ET par le hook de progression (via le sélecteur réactif
// `useAuthStore((s) => s.isAuthenticated)`) : le mock doit supporter les deux
// formes d'appel, comme le vrai store zustand.
let mockIsAuthenticated = true;
vi.mock('../../../../../store/authStore', () => {
  const state = () => ({ isAuthenticated: mockIsAuthenticated });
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

const mockChapters = [
  { id: 'chap-1', name: 'Chapter 1', chapterNumber: 1, read: false, scanlator: '', dateUpload: '' },
];

describe('useTachideskExplorer', () => {
  beforeEach(() => {
    mockIsAuthenticated = true;
    mockApiClient.mockReset();
    // Default mock implementation to avoid unhandled promise rejections
    mockApiClient.mockImplementation(async (url) => {
      if (url.includes('/sources/')) return mockSources;
      // Arbre de filtres (Task 9) : aucun filtre déclaré par défaut, aiguillé
      // AVANT `/extensions/`/`/search/` pour ne jamais tomber dans une autre
      // branche et renvoyer `undefined` aux tests existants.
      if (url.includes('/filters/')) return [];
      if (url.includes('/extensions/')) return [];
      // La recherche paginée renvoie { mangas, hasNextPage } (fetchSourceManga).
      if (url.includes('/search/')) return { mangas: mockMangas, hasNextPage: false };
      if (url.includes('/favorite/')) return { is_favorite: false, status: null };
      // Chapitres lus directement depuis Suwayomi via /manga-chapters/.
      if (url.includes('/manga-chapters/')) return mockChapters;
      return [];
    });
  });

  it('initializes with default states', async () => {
    mockApiClient.mockResolvedValue([]);
    const { result } = renderHook(() => useTachideskExplorer(), { wrapper });

    expect(result.current.activeTab).toBe('catalog');
    expect(result.current.sources).toEqual([]);
    expect(result.current.selectedSource).toBe('');
    expect(result.current.searchQuery).toBe('');
    expect(result.current.mangas).toEqual([]);
    expect(result.current.selectedManga).toBeNull();
    expect(result.current.chapters).toEqual([]);
    expect(result.current.extensions).toEqual([]);
    expect(result.current.loadingSources).toBe(false); // Starts as false per implementation
  });

  it('fetches sources on mount and selects the first one', async () => {
    const { result } = renderHook(() => useTachideskExplorer(), { wrapper });

    await waitFor(() => {
      expect(result.current.sources).toEqual(mockSources);
    });

    expect(result.current.selectedSource).toBe('src-1');
    expect(mockApiClient).toHaveBeenCalledWith('/api/v1/explore/suwayomi/sources/', {
      skipToast: true,
    });
  });

  it('handles fetch sources failure', async () => {
    mockApiClient.mockRejectedValue(new Error('Fetch failed'));

    const { result } = renderHook(() => useTachideskExplorer(), { wrapper });

    await waitFor(() => {
      expect(result.current.error).toBe('Impossible de charger les sources Suwayomi');
    });
  });

  it('fetches extensions when switching to extensions tab', async () => {
    const { result } = renderHook(() => useTachideskExplorer(), { wrapper });

    act(() => {
      result.current.setActiveTab('extensions');
    });

    expect(result.current.activeTab).toBe('extensions');

    await waitFor(() => {
      expect(mockApiClient).toHaveBeenCalledWith('/api/v1/explore/suwayomi/extensions/', {
        skipToast: true,
      });
    });
  });

  it('performs catalog search successfully', async () => {
    const { result } = renderHook(() => useTachideskExplorer(), { wrapper });

    await waitFor(() => {
      expect(result.current.sources).toEqual(mockSources);
    });

    act(() => {
      result.current.setSearchQuery('One Piece');
    });

    await act(async () => {
      await result.current.handleSearch();
    });

    expect(result.current.mangas).toEqual(mockMangas);
    expect(mockApiClient).toHaveBeenCalledWith(
      '/api/v1/explore/suwayomi/search/?source_id=src-1&q=One%20Piece&page=1',
      { skipToast: true },
    );
  });

  it('selects a manga and loads details/chapters successfully', async () => {
    const { result } = renderHook(() => useTachideskExplorer(), { wrapper });
    await waitFor(() => expect(result.current.sources).toEqual(mockSources));

    mockApiClient.mockImplementation(async (url) => {
      if (url.includes('/favorite/')) return { is_favorite: true, status: 'reading' };
      if (url.includes('/manga-chapters/')) return mockChapters;
      if (url.includes('/sources/')) return mockSources;
      if (url.includes('/search/')) return { mangas: mockMangas, hasNextPage: false };
      return [];
    });

    await act(async () => {
      await result.current.selectManga(mockMangas[0]);
    });

    expect(result.current.selectedManga).toBe(mockMangas[0]);
    expect(result.current.isFavorited).toBe(true);
    expect(result.current.favoriteStatus).toBe('reading');
    expect(result.current.chapters).toEqual(mockChapters);
  });

  it('exposes reading progress for an authenticated visitor after selecting a manga', async () => {
    const mockProgress = {
      chapters: [{ number: 1, is_read: true, last_page_read: 5, page_count: 10 }],
      resume: { chapter_number: 1, last_page_read: 5 },
      read_count: 1,
      total_count: 1,
    };
    const { result } = renderHook(() => useTachideskExplorer(), { wrapper });
    await waitFor(() => expect(result.current.sources).toEqual(mockSources));

    mockApiClient.mockImplementation(async (url) => {
      if (url.includes('/progress/')) return mockProgress;
      if (url.includes('/favorite/')) return { is_favorite: false, status: null };
      if (url.includes('/manga-chapters/')) return mockChapters;
      if (url.includes('/sources/')) return mockSources;
      if (url.includes('/search/')) return { mangas: mockMangas, hasNextPage: false };
      return [];
    });

    await act(async () => {
      await result.current.selectManga(mockMangas[0]);
    });

    // extId = `suwayomi:${selectedSource}:${manga.id}` -> src-1 est sélectionnée
    // en premier au montage (voir "fetches sources...").
    await waitFor(() => {
      expect(result.current.progressSummary).toEqual(mockProgress);
    });
    expect(mockApiClient).toHaveBeenCalledWith(
      '/api/v1/media/Manga/suwayomi:src-1:manga-1/progress/',
      { skipToast: true },
    );
    expect(result.current.progressByChapter?.get(1)).toEqual(mockProgress.chapters[0]);
    expect(result.current.onToggleChapterRead).toBeInstanceOf(Function);
  });

  it('exposes the composite media id the reader and the offline library use', async () => {
    // L'id BRUT (`manga-1`) rangerait les chapitres mis en file à une clé que
    // le lecteur ne consulte jamais (il route sur le composite) : téléchargés
    // et invisibles. C'est ce composite, calculé une seule fois ici, que
    // MangaDetailModal doit recevoir et transmettre tel quel à la file.
    const { result } = renderHook(() => useTachideskExplorer(), { wrapper });
    await waitFor(() => expect(result.current.selectedSource).toBe('src-1'));

    // Par `selectManga`, la seule porte d'entrée : c'est elle qui retient la
    // source de l'œuvre (celle de sa section en multi-source, celle du
    // sélecteur sinon). `setSelectedManga` ne sert qu'à FERMER la popup.
    await act(async () => {
      await result.current.selectManga(mockMangas[0]);
    });

    await waitFor(() => expect(result.current.progressMediaId).toMatch(/^suwayomi:src-1:/));
    expect(result.current.progressMediaId).toBe('suwayomi:src-1:manga-1');
  });

  it('builds the composite on the source the work was opened from, not the selector', async () => {
    // Multi-source : la carte cliquée vient d'une section dont la source n'est
    // pas celle du sélecteur. Sous `selectedSource`, l'œuvre s'enregistrerait
    // sous une source qui n'est pas la sienne — et se dédoublerait dès qu'on
    // la rouvre en mono-source depuis sa vraie source.
    const { result } = renderHook(() => useTachideskExplorer(), { wrapper });
    await waitFor(() => expect(result.current.selectedSource).toBe('src-1'));

    await act(async () => {
      await result.current.selectManga(mockMangas[0], 'src-2');
    });

    expect(result.current.progressMediaId).toBe('suwayomi:src-2:manga-1');
    expect(result.current.mangaSource).toBe('src-2');
    expect(mockApiClient).toHaveBeenCalledWith(
      '/api/v1/media/Manga/suwayomi:src-2:manga-1/favorite/',
      { skipToast: true },
    );
  });

  it('keeps progress fields undefined and makes no progress network call for an anonymous visitor', async () => {
    mockIsAuthenticated = false;
    const { result } = renderHook(() => useTachideskExplorer(), { wrapper });
    await waitFor(() => expect(result.current.sources).toEqual(mockSources));

    mockApiClient.mockImplementation(async (url) => {
      // Si ce test échoue à cause de cet appel, c'est que le gating anonyme a
      // régressé : un visiteur anonyme ne doit JAMAIS interroger /progress/.
      if (url.includes('/progress/')) throw new Error('should not be called for anon visitor');
      if (url.includes('/favorite/')) return { is_favorite: false, status: null };
      if (url.includes('/manga-chapters/')) return mockChapters;
      if (url.includes('/sources/')) return mockSources;
      if (url.includes('/search/')) return { mangas: mockMangas, hasNextPage: false };
      return [];
    });

    await act(async () => {
      await result.current.selectManga(mockMangas[0]);
    });

    expect(result.current.progressByChapter).toBeUndefined();
    expect(result.current.progressSummary).toBeUndefined();
    expect(result.current.onToggleChapterRead).toBeUndefined();
    expect(mockApiClient).not.toHaveBeenCalledWith(
      expect.stringContaining('/progress/'),
      expect.anything(),
    );
  });

  it('leaves chapters empty when the Suwayomi chapters endpoint fails (no auto-import)', async () => {
    const { result } = renderHook(() => useTachideskExplorer(), { wrapper });
    await waitFor(() => expect(result.current.sources).toEqual(mockSources));

    mockApiClient.mockImplementation(async (url) => {
      if (url.includes('/favorite/')) return { is_favorite: false, status: null };
      if (url.includes('/manga-chapters/')) throw new Error('Suwayomi unreachable');
      if (url.includes('/sources/')) return mockSources;
      if (url.includes('/search/')) return { mangas: mockMangas, hasNextPage: false };
      return [];
    });

    await act(async () => {
      await result.current.selectManga(mockMangas[0]);
    });

    // Les chapitres sont lus directement depuis Suwayomi : un échec les laisse
    // vides et ne déclenche JAMAIS d'import (l'import n'a lieu qu'à l'ouverture
    // d'un chapitre, dans handleReadChapter).
    expect(result.current.chapters).toEqual([]);
    expect(mockApiClient).not.toHaveBeenCalledWith(
      '/api/v1/explore/suwayomi/import/',
      expect.anything(),
    );
  });

  // Le seul test qui mentionnait cette route assertait qu'elle n'est PAS
  // appelée ; le corps d'un import réussi n'était vérifié nulle part. C'est par
  // là qu'un renommage de clés (`07a0ff37`, 2026-07-25) a fait rendre 400 à la
  // route pendant treize jours, sans qu'aucune suite ne bouge. On assert donc
  // les NOMS DE CHAMPS envoyés sur le fil, pas seulement l'URL.
  it('sends the field names the backend actually reads when importing a chapter', async () => {
    const { result } = renderHook(() => useTachideskExplorer(), { wrapper });
    await waitFor(() => expect(result.current.sources).toEqual(mockSources));

    await act(async () => {
      await result.current.selectManga(mockMangas[0]);
    });

    mockApiClient.mockClear();
    mockApiClient.mockResolvedValue({});

    await act(async () => {
      await result.current.handleReadChapter({
        id: 'ch-1',
        name: 'Chapitre 1',
        chapterNumber: 1,
      });
    });

    const importCall = mockApiClient.mock.calls.find(
      ([url]) => url === '/api/v1/explore/suwayomi/import/',
    );
    expect(importCall).toBeDefined();
    expect(JSON.parse(importCall![1]!.body as string)).toEqual({
      source_id: 'src-1',
      suwayomi_manga_id: 'manga-1',
    });
  });

  it('toggles favorite status successfully', async () => {
    const { result } = renderHook(() => useTachideskExplorer(), { wrapper });
    await waitFor(() => expect(result.current.sources).toEqual(mockSources));

    await act(async () => {
      await result.current.selectManga(mockMangas[0]);
    });

    mockApiClient.mockImplementation(async (url) => {
      if (url.includes('/favorite/')) {
        return { is_favorite: true, status: 'reading' };
      }
      if (url.includes('/sources/')) return mockSources;
      if (url.includes('/search/')) return mockMangas;
      return [];
    });

    await act(async () => {
      await result.current.toggleFavorite();
    });

    expect(result.current.isFavorited).toBe(true);
    expect(result.current.favoriteStatus).toBe('reading');
  });

  it('updates favorite status with specific value successfully', async () => {
    const { result } = renderHook(() => useTachideskExplorer(), { wrapper });
    await waitFor(() => expect(result.current.sources).toEqual(mockSources));

    await act(async () => {
      await result.current.selectManga(mockMangas[0]);
    });

    mockApiClient.mockImplementation(async (url) => {
      if (url.includes('/favorite/')) {
        return { is_favorite: true, status: 'completed' };
      }
      if (url.includes('/sources/')) return mockSources;
      if (url.includes('/search/')) return mockMangas;
      return [];
    });

    await act(async () => {
      await result.current.updateFavoriteStatus('completed');
    });

    expect(result.current.isFavorited).toBe(true);
    expect(result.current.favoriteStatus).toBe('completed');
  });

  it('triggers extension actions and refreshes extension/source list', async () => {
    const { result } = renderHook(() => useTachideskExplorer(), { wrapper });
    await waitFor(() => expect(result.current.sources).toEqual(mockSources));

    mockApiClient.mockImplementation(async (url) => {
      if (url.includes('/extensions/action/')) return {};
      if (url.includes('/extensions/')) return [];
      if (url.includes('/sources/')) return mockSources;
      if (url.includes('/search/')) return mockMangas;
      return [];
    });

    await act(async () => {
      await result.current.handleExtensionAction('pkg.name', 'install');
    });

    expect(result.current.error).toBeNull();
  });

  it('blocks extension actions when unauthenticated, without hitting the API', async () => {
    mockIsAuthenticated = false;
    const { result } = renderHook(() => useTachideskExplorer(), { wrapper });
    await waitFor(() => expect(result.current.sources).toEqual(mockSources));

    mockApiClient.mockClear();
    await act(async () => {
      await result.current.handleExtensionAction('pkg.name', 'update');
    });

    // Message clair, et aucun appel à l'endpoint d'action (pas de 401 opaque).
    expect(result.current.error).toMatch(/connecte-toi/i);
    expect(mockApiClient).not.toHaveBeenCalledWith(
      '/api/v1/explore/suwayomi/extensions/action/',
      expect.anything(),
    );
  });

  it('computes correct proxied image URL', async () => {
    const { result } = renderHook(() => useTachideskExplorer(), { wrapper });

    // URL vide -> placeholder.
    expect(result.current.getProxiedImageUrl('')).toBe('https://via.placeholder.com/300x450');
    // Une image déjà servie par l'app (manga importé) n'est PAS re-proxifiée.
    expect(result.current.getProxiedImageUrl('/api/v1/media/Manga/foo.png')).toBe(
      '/api/v1/media/Manga/foo.png',
    );
    // Vignettes Suwayomi (`/api/v1/manga/...`) et URLs distantes DOIVENT passer
    // par le proxy image (sinon fuite d'origine / SSRF côté navigateur).
    expect(result.current.getProxiedImageUrl('/api/v1/manga/1/thumbnail')).toContain(
      '/api/v1/media/Manga/suwayomi-image/?page_url=',
    );
    expect(result.current.getProxiedImageUrl('https://example.com/cover.jpg')).toContain(
      '/api/v1/media/Manga/suwayomi-image/?page_url=',
    );
  });
});
