import React from 'react';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { vi, describe, it, expect, beforeEach } from 'vitest';
import TachideskExplorerPage from '../TachideskExplorerPage';
import { useAuthStore } from '../../../store/authStore';

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: false,
    },
  },
});

// Mock navigate
const mockNavigate = vi.fn();
vi.mock('react-router-dom', async (importOriginal) => {
  const actual = await importOriginal<typeof import('react-router-dom')>();
  return {
    ...actual,
    useNavigate: () => mockNavigate,
  };
});

// File de téléchargement : mock du MODULE (pas du store), honorant le
// sélecteur — même motif que ChapterList.test.tsx. Sert le test de trajet
// « MangaDetailModal reçoit bien le mediaId composite depuis la page », pas
// juste depuis une prop fournie à la main.
const addToQueue = vi.fn();
vi.mock('../../../features/manga-reader/offline/useDownloadQueue', () => ({
  useDownloadQueue: (selector?: (s: unknown) => unknown) => {
    const store = { add: addToQueue, items: [], state: 'idle', activeProgress: 0 };
    return selector ? selector(store) : store;
  },
  useDownloadQueueRunner: () => {},
}));

describe('TachideskExplorerPage', () => {
  beforeEach(() => {
    queryClient.clear();
    vi.restoreAllMocks();
    vi.stubGlobal('fetch', vi.fn());
    addToQueue.mockClear();
    // Anonyme par défaut : les actions d'extension sont gardées côté UI.
    useAuthStore.setState({ isAuthenticated: false, user: null });
  });

  const mockSources = [
    { id: '1', name: 'MangaDex', lang: 'en' },
    { id: '2', name: 'Manganato', lang: 'en' },
  ];

  const mockExtensions = [
    {
      pkgName: 'com.mangadex',
      name: 'MangaDex',
      versionName: '1.4.15',
      isInstalled: true,
      hasUpdate: false,
      lang: 'en',
      iconUrl: '/icon/mangadex.png',
      isNsfw: false,
      isObsolete: false,
    },
    {
      pkgName: 'com.manganato',
      name: 'Manganato',
      versionName: '1.3.0',
      isInstalled: true,
      hasUpdate: true,
      lang: 'en',
      iconUrl: '/icon/manganato.png',
      isNsfw: false,
      isObsolete: false,
    },
    {
      pkgName: 'com.mangafox',
      name: 'MangaFox',
      versionName: '1.2.0',
      isInstalled: false,
      hasUpdate: false,
      lang: 'en',
      iconUrl: '/icon/mangafox.png',
      isNsfw: true,
      isObsolete: true,
    },
  ];

  // La VM qui heberge Suwayomi dort par defaut : sans ce test, le cablage de
  // l'avis dans la page pourrait disparaitre sans qu'aucun test ne rougisse, et
  // le visiteur verrait « Impossible de charger les sources » sur un serveur
  // qui est simplement en train de demarrer.
  it('shows the waking notice instead of an error while the server starts', async () => {
    vi.mocked(global.fetch).mockImplementation(
      async () =>
        ({
          ok: false,
          status: 503,
          headers: new Headers({ 'Retry-After': '15' }),
          json: async () => ({
            error: 'suwayomi_unreachable',
            state: 'starting',
            message: 'Le serveur manga démarre',
          }),
        }) as unknown as Response,
    );

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>
          <TachideskExplorerPage />
        </MemoryRouter>
      </QueryClientProvider>,
    );

    expect(await screen.findByRole('status')).toHaveTextContent(/démarre/i);
    // L'erreur generique ne doit PAS s'afficher en meme temps : un demarrage
    // en cours n'est pas une panne et n'appelle pas le meme geste.
    expect(screen.queryByText(/Impossible de charger les sources/i)).not.toBeInTheDocument();
  });

  it('renders the explorer and defaults to the Catalogue tab', async () => {
    vi.mocked(global.fetch).mockImplementation(async (url) => {
      if (typeof url === 'string' && url.includes('/sources/')) {
        return {
          ok: true,
          json: async () => mockSources,
        } as Response;
      }
      return {
        ok: true,
        json: async () => [],
      } as Response;
    });

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>
          <TachideskExplorerPage />
        </MemoryRouter>
      </QueryClientProvider>,
    );

    expect(screen.getByRole('heading', { name: /Explorateur/i })).toBeInTheDocument();
    // L'onglet actif porte le rouge de marque. Le token `bg-shu` a remplacé le
    // hex en dur : même couleur, mais associée à un texte ink comme l'exige le
    // design system (crème sur shu ne fait que 3.51:1, sous le seuil AA).
    expect(screen.getByRole('button', { name: /Catalogue/i })).toHaveClass('bg-shu');
    expect(screen.getByRole('button', { name: /Extensions/i })).not.toHaveClass('bg-shu');

    await waitFor(() => {
      expect(screen.getByLabelText(/Source Suwayomi/i)).toBeInTheDocument();
    });
  });

  it('switches to the Extensions tab and lists extensions grouped by category', async () => {
    vi.mocked(global.fetch).mockImplementation(async (url) => {
      if (typeof url === 'string' && url.includes('/sources/')) {
        return {
          ok: true,
          json: async () => mockSources,
        } as Response;
      }
      if (typeof url === 'string' && url.includes('/extensions/')) {
        return {
          ok: true,
          json: async () => mockExtensions,
        } as Response;
      }
      return {
        ok: true,
        json: async () => [],
      } as Response;
    });

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>
          <TachideskExplorerPage />
        </MemoryRouter>
      </QueryClientProvider>,
    );

    // Switch to extensions tab
    const extensionsButton = screen.getByRole('button', { name: /Extensions/i });
    fireEvent.click(extensionsButton);

    // Wait for extensions data to render
    await waitFor(() => {
      expect(screen.getByText(/Total : 3 \/ 3 extensions/i)).toBeInTheDocument();
    });

    // Check Categories are displayed
    expect(screen.getByText(/Mises à jour disponibles/i)).toBeInTheDocument();
    expect(screen.getByText(/Extensions Installées/i)).toBeInTheDocument();
    expect(screen.getByText(/Extensions Disponibles/i)).toBeInTheDocument();

    // Check correct extensions rendered under appropriate sections
    expect(screen.getByText('MangaDex')).toBeInTheDocument();
    expect(screen.getByText('Manganato')).toBeInTheDocument();
    expect(screen.getByText('MangaFox')).toBeInTheDocument();

    // NSFW and Obsolete badges
    expect(screen.getByText('18+')).toBeInTheDocument();
    expect(screen.getByText('Obsolète')).toBeInTheDocument();
  });

  it('filters extensions using the search bar input', async () => {
    vi.mocked(global.fetch).mockImplementation(async (url) => {
      if (typeof url === 'string' && url.includes('/sources/')) {
        return {
          ok: true,
          json: async () => mockSources,
        } as Response;
      }
      if (typeof url === 'string' && url.includes('/extensions/')) {
        return {
          ok: true,
          json: async () => mockExtensions,
        } as Response;
      }
      return {
        ok: true,
        json: async () => [],
      } as Response;
    });

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>
          <TachideskExplorerPage />
        </MemoryRouter>
      </QueryClientProvider>,
    );

    fireEvent.click(screen.getByRole('button', { name: /Extensions/i }));

    await waitFor(() => {
      expect(screen.getByText(/Total : 3 \/ 3 extensions/i)).toBeInTheDocument();
    });

    const searchInput = screen.getByPlaceholderText(/Rechercher une extension/i);
    fireEvent.change(searchInput, { target: { value: 'Dex' } });

    // Only MangaDex matches "Dex"
    expect(screen.queryByText('MangaDex')).toBeInTheDocument();
    expect(screen.queryByText('Manganato')).not.toBeInTheDocument();
    expect(screen.queryByText('MangaFox')).not.toBeInTheDocument();
    expect(screen.getByText(/Total : 1 \/ 3 extensions/i)).toBeInTheDocument();
  });

  it('calls extension action endpoint on install, uninstall, or update clicks', async () => {
    // Gérer une extension exige d'être connecté.
    // Gérer les extensions mute le serveur PARTAGÉ (Suwayomi est
    // mono-utilisateur) : le bouton n'est actif que pour un compte
    // propriétaire, et le backend refuse les autres (403 `owner_required`).
    useAuthStore.setState({
      isAuthenticated: true,
      user: { is_staff: true } as never,
    });
    let actionPayload: { ids: string[]; action: string } | null = null;

    vi.mocked(global.fetch).mockImplementation(async (url, options) => {
      if (typeof url === 'string' && url.includes('/sources/')) {
        return {
          ok: true,
          json: async () => mockSources,
        } as Response;
      }
      if (typeof url === 'string' && url.includes('/extensions/action/')) {
        if (options && options.body) {
          actionPayload = JSON.parse(options.body as string);
        }
        return {
          ok: true,
          json: async () => [{ pkgName: 'com.mangafox', name: 'MangaFox', isInstalled: true }],
        } as Response;
      }
      if (typeof url === 'string' && url.includes('/extensions/')) {
        return {
          ok: true,
          json: async () => mockExtensions,
        } as Response;
      }
      return {
        ok: true,
        json: async () => [],
      } as Response;
    });

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>
          <TachideskExplorerPage />
        </MemoryRouter>
      </QueryClientProvider>,
    );

    fireEvent.click(screen.getByRole('button', { name: /Extensions/i }));

    await waitFor(() => {
      expect(screen.getByText('MangaFox')).toBeInTheDocument();
    });

    // Find and click the install button for MangaFox (which is not installed)
    const installBtn = screen.getByTitle("Installer l'extension");
    fireEvent.click(installBtn);

    await waitFor(() => {
      expect(actionPayload).toEqual({
        ids: ['com.mangafox'],
        action: 'install',
      });
    });
  });

  it('displays an error panel when loading extensions fails', async () => {
    vi.mocked(global.fetch).mockImplementation(async (url) => {
      if (typeof url === 'string' && url.includes('/sources/')) {
        return {
          ok: true,
          json: async () => mockSources,
        } as Response;
      }
      if (typeof url === 'string' && url.includes('/extensions/')) {
        return {
          ok: false,
          status: 500,
          statusText: 'Server Error',
        } as Response;
      }
      return {
        ok: true,
        json: async () => [],
      } as Response;
    });

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>
          <TachideskExplorerPage />
        </MemoryRouter>
      </QueryClientProvider>,
    );

    // Wait for sources to load first to avoid race conditions with tab switching state updates
    await waitFor(() => {
      expect(screen.getByLabelText(/Source Suwayomi/i)).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: /Extensions/i }));

    await waitFor(() => {
      expect(
        screen.getByText(/Impossible de charger|Erreur lors du chargement/i),
      ).toBeInTheDocument();
    });

    // Close/dismiss the error
    const dismissBtn = screen.getByRole('button', { name: /Fermer/i });
    fireEvent.click(dismissBtn);

    expect(
      screen.queryByText(/Impossible de charger|Erreur lors du chargement/i),
    ).not.toBeInTheDocument();
  });

  it('queues a chapter from the detail popup under the composite mediaId (real page trajectory)', async () => {
    // Ce test traverse le VRAI trajet — useTachideskExplorer -> TachideskExplorerPage
    // -> MangaDetailModal -- plutôt qu'une prop fournie à la main : si la ligne
    // `progressMediaId={progressMediaId}` disparaissait du montage de la popup
    // dans cette page, ce test échouerait (voir la vérification de régression
    // dans le rapport de tâche, qui a confirmé exactement ça).
    const mockCatalogManga = { id: 'm1', title: 'One Piece', thumbnailUrl: '' };
    const mockPopupChapters = [
      { id: 'c1', name: 'Romance Dawn', chapterNumber: 1 },
      { id: 'c2', name: 'Buggy the Clown', chapterNumber: 2 },
    ];

    vi.mocked(global.fetch).mockImplementation(async (url) => {
      const u = typeof url === 'string' ? url : url.toString();
      if (u.includes('/sources/')) return { ok: true, json: async () => mockSources } as Response;
      if (u.includes('/search/'))
        return {
          ok: true,
          json: async () => ({ mangas: [mockCatalogManga], hasNextPage: false }),
        } as Response;
      if (u.includes('/manga-details/'))
        return { ok: true, json: async () => ({ title: 'One Piece' }) } as Response;
      if (u.includes('/favorite/'))
        return { ok: true, json: async () => ({ is_favorite: false, status: null }) } as Response;
      if (u.includes('/manga-chapters/'))
        return { ok: true, json: async () => mockPopupChapters } as Response;
      if (u.includes('/import/')) return { ok: true, json: async () => ({}) } as Response;
      return { ok: true, json: async () => [] } as Response;
    });

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>
          <TachideskExplorerPage />
        </MemoryRouter>
      </QueryClientProvider>,
    );

    // Source choisie (auto-sélectionnée à la première, id "1" ici) : composite
    // attendu = suwayomi:1:m1.
    await waitFor(() => {
      expect(screen.getByLabelText(/Source Suwayomi/i)).toHaveValue('1');
    });

    // Sélectionne le manga du catalogue -> ouvre la popup de détail.
    const mangaButton = await screen.findByRole('button', { name: /One Piece/i });
    fireEvent.click(mangaButton);

    // Entre en mode sélection, coche le chapitre 1, valide.
    fireEvent.click(await screen.findByRole('button', { name: /Sélectionner/i }));
    fireEvent.click(screen.getByRole('checkbox', { name: /chapitre 1/i }));
    fireEvent.click(screen.getByRole('button', { name: /Télécharger \(1\)/i }));

    // La popup importe désormais l'œuvre au catalogue local avant de mettre en
    // file (voir IMPORTANT 1 du rapport final) : la mise en file suit un aller-
    // retour réseau, elle n'est plus synchrone avec le clic.
    await waitFor(() => {
      expect(addToQueue).toHaveBeenCalledWith([
        expect.objectContaining({ mediaId: expect.stringMatching(/^suwayomi:1:/) }),
      ]);
    });
  });

  it('does not queue chapters when the pre-download import fails', async () => {
    // Sans import réussi, l'exécutant recevrait un 404 par chapitre (voir
    // IMPORTANT 1) : mieux vaut ne rien empiler que promettre 37 échecs.
    const mockCatalogManga = { id: 'm1', title: 'One Piece', thumbnailUrl: '' };
    const mockPopupChapters = [{ id: 'c1', name: 'Romance Dawn', chapterNumber: 1 }];

    vi.mocked(global.fetch).mockImplementation(async (url) => {
      const u = typeof url === 'string' ? url : url.toString();
      if (u.includes('/sources/')) return { ok: true, json: async () => mockSources } as Response;
      if (u.includes('/search/'))
        return {
          ok: true,
          json: async () => ({ mangas: [mockCatalogManga], hasNextPage: false }),
        } as Response;
      if (u.includes('/manga-details/'))
        return { ok: true, json: async () => ({ title: 'One Piece' }) } as Response;
      if (u.includes('/favorite/'))
        return { ok: true, json: async () => ({ is_favorite: false, status: null }) } as Response;
      if (u.includes('/manga-chapters/'))
        return { ok: true, json: async () => mockPopupChapters } as Response;
      if (u.includes('/import/'))
        return { ok: false, status: 500, json: async () => ({}) } as Response;
      return { ok: true, json: async () => [] } as Response;
    });

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>
          <TachideskExplorerPage />
        </MemoryRouter>
      </QueryClientProvider>,
    );

    await waitFor(() => {
      expect(screen.getByLabelText(/Source Suwayomi/i)).toHaveValue('1');
    });

    const mangaButton = await screen.findByRole('button', { name: /One Piece/i });
    fireEvent.click(mangaButton);

    fireEvent.click(await screen.findByRole('button', { name: /Sélectionner/i }));
    fireEvent.click(screen.getByRole('checkbox', { name: /chapitre 1/i }));
    fireEvent.click(screen.getByRole('button', { name: /Télécharger \(1\)/i }));

    await waitFor(() => {
      expect(global.fetch).toHaveBeenCalledWith(
        expect.stringContaining('/import/'),
        expect.anything(),
      );
    });
    expect(addToQueue).not.toHaveBeenCalled();
  });
});

// La recherche multi-source a sa propre suite : voir
// TachideskExplorerPage.globalSearch.test.tsx (fichier séparé pour rester sous
// le plafond de lignes du repo — celui-ci le talonnait déjà).
