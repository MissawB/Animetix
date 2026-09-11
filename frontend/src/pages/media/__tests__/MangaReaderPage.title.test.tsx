import { render, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { vi, describe, it, expect, beforeEach } from 'vitest';
import MangaReaderPage from '../MangaReaderPage';
import { useReaderStore } from '../../../features/manga-reader/stores/useReaderStore';

// Fichier dédié au titre de l'onglet ; `MangaReaderPage.test.tsx` est celui de
// la progression de lecture. Mêmes doublures, autre sujet.

vi.mock('react-i18next', () => ({
  useTranslation: () => ({
    t: (key: string, defaultValue?: string) =>
      typeof defaultValue === 'string' ? defaultValue : key,
  }),
  initReactI18next: { type: '3rdParty', init: () => {} },
}));

const mockApiClient = vi.fn();
vi.mock('../../../utils/apiClient', () => ({
  apiClient: (...args: unknown[]) => mockApiClient(...args),
}));

vi.mock('../../../features/manga-reader', () => ({
  MangaReader: () => <div data-testid="reader" />,
}));

// Référence STABLE : un tableau neuf à chaque rendu ferait boucler l'effet du
// lecteur qui pousse les pages dans le store (« Maximum update depth »).
const PAGES = [{ url: 'p0', index: 0 }];
vi.mock('../../../features/manga-reader/offline/useChapterPages', () => ({
  useChapterPages: () => ({ pages: PAGES, source: 'network' }),
}));

let authState = { isAuthenticated: true, isLoading: false };
vi.mock('../../../store/authStore', () => ({
  useAuthStore: (selector: (state: typeof authState) => unknown) => selector(authState),
}));

vi.mock('react-router-dom', async () => {
  const actual = await vi.importActual<typeof import('react-router-dom')>('react-router-dom');
  return { ...actual, useNavigate: () => vi.fn() };
});

const renderReader = () =>
  render(
    <QueryClientProvider
      client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
    >
      <MemoryRouter initialEntries={['/media/manga/m1/12/']}>
        <Routes>
          <Route path="/media/manga/:mediaId/:chapterId/" element={<MangaReaderPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );

beforeEach(() => {
  vi.clearAllMocks();
  authState = { isAuthenticated: true, isLoading: false };
  useReaderStore.setState({ pages: [], currentPageIndex: 0 });
  // Le titre que le serveur a rendu pour la page d'où l'on vient : en
  // navigation client, c'est celui que l'onglet garderait sans le lecteur.
  document.title = 'Explorateur — Animetix';
  mockApiClient.mockImplementation(async (url: string) => {
    if (url.includes('/media/Manga/m1/')) return { title: 'Berserk' };
    return { chapters: [], resume: null, read_count: 0, total_count: 0 };
  });
});

describe('MangaReaderPage — titre de l onglet', () => {
  // Mesure du 2026-09-11 : explorateur -> manga -> chapitre en navigation
  // client, l'onglet disait encore « Explorateur ». Rien dans l'app ne
  // touchait `document.title`.
  it('nomme le manga et le chapitre une fois le manga chargé', async () => {
    renderReader();

    await waitFor(() => expect(document.title).toBe('Berserk — Chapitre 12 — Animetix'));
  });

  it('rend le titre précédent en quittant le lecteur', async () => {
    const { unmount } = renderReader();
    await waitFor(() => expect(document.title).toBe('Berserk — Chapitre 12 — Animetix'));

    unmount();

    expect(document.title).toBe('Explorateur — Animetix');
  });
});
