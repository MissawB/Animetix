import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { vi, describe, it, expect, beforeEach } from 'vitest';
import TachideskExplorerPage from '../TachideskExplorerPage';
import { useAuthStore } from '../../../store/authStore';

// Fichier dedie, comme `.globalSearch` et `.sourceIdentity` : le fichier
// principal bute sur la limite de 500 lignes, et le reveil de la machine est
// un sujet a part entiere.

const queryClient = new QueryClient({
  defaultOptions: { queries: { retry: false } },
});

vi.mock('../../../features/manga-reader/offline/useDownloadQueue', () => ({
  useDownloadQueue: (selector?: (s: unknown) => unknown) => {
    const store = { add: vi.fn(), items: [], state: 'idle', activeProgress: 0 };
    return selector ? selector(store) : store;
  },
  useDownloadQueueRunner: () => {},
}));

const renderPage = () =>
  render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter>
        <TachideskExplorerPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );

const serve503 = (state: string) =>
  vi.mocked(global.fetch).mockImplementation(
    async () =>
      ({
        ok: false,
        status: 503,
        headers: new Headers(),
        json: async () => ({
          error: 'suwayomi_unreachable',
          state,
          message: 'le front porte son propre texte',
        }),
      }) as unknown as Response,
  );

describe('TachideskExplorerPage — reveil de la machine', () => {
  beforeEach(() => {
    queryClient.clear();
    vi.restoreAllMocks();
    vi.stubGlobal('fetch', vi.fn());
    useAuthStore.setState({ isAuthenticated: true, user: null });
  });

  // Mesure du 2026-09-11 : Compute a refuse trois demarrages d'affilee
  // (ZONE_RESOURCE_POOL_EXHAUSTED) pendant que la page affichait « le serveur
  // demarre ». Sans ce test, le panneau pourrait se decabler et le mensonge
  // revenir sans qu'aucun test ne rougisse.
  it('shows the terminal panel when the machine cannot start at all', async () => {
    serve503('capacity_unavailable');

    renderPage();

    expect(await screen.findByRole('heading', { name: /n.a pas démarré/i })).toBeInTheDocument();
    // Le bandeau transitoire ne doit PAS coexister avec le panneau : deux
    // rendus du meme etat afficheraient le message en double.
    expect(screen.queryByText(/se recharge toute seule/i)).toBeNull();
  });

  it('keeps the transient banner for a machine that is really starting', async () => {
    serve503('starting');

    renderPage();

    // Un demarrage en cours garde la page intacte : la grille peut encore
    // servir du contenu, l'avis ne doit pas la remplacer.
    expect(await screen.findByRole('status')).toHaveTextContent(/démarre/i);
    expect(screen.queryByRole('heading', { name: /n.a pas démarré/i })).toBeNull();
  });
});
