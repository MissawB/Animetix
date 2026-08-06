import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import userEvent from '@testing-library/user-event';
import { vi, describe, it, expect, beforeEach } from 'vitest';
import MangaLibraryPage from '../MangaLibraryPage';

const mockApiClient = vi.fn();
vi.mock('../../../utils/apiClient', () => ({
  apiClient: (...args: unknown[]) => mockApiClient(...args),
}));

// Contrôle réactif de l'auth, comme le vrai store zustand : sélecteur ET
// `.getState()` doivent tous les deux fonctionner sur ce mock (cf.
// ChapterList.test.tsx / TrackerLinkCard.test.tsx). Par défaut anonyme — la
// rangée de catégories ne doit rien fetcher pour les tests existants, qui ne
// la concernent pas ; seuls les tests de filtre par catégorie basculent ce
// flag à true.
let mockIsAuthenticated = false;
// `isLoading` porte la fenêtre pendant laquelle Firebase n'a pas encore
// tranché : le store démarre à `{ isAuthenticated: false, isLoading: true }`,
// donc « pas connecté » et « pas encore su » sont deux états distincts.
let mockIsAuthLoading = false;
vi.mock('../../../store/authStore', () => {
  const state = () => ({
    isAuthenticated: mockIsAuthenticated,
    isLoading: mockIsAuthLoading,
  });
  const useAuthStore = Object.assign(
    (selector: (s: { isAuthenticated: boolean; isLoading: boolean }) => unknown) =>
      selector(state()),
    { getState: state },
  );
  return { useAuthStore };
});

const renderPage = () => {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>
        <MangaLibraryPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
};

const fav = {
  id: 1,
  status: 'reading',
  last_read_chapter: 3,
  unread_chapters_count: 2,
  read_count: 3,
  total_chapters: 5,
  has_started: true,
  created_at: '2026-07-01T00:00:00Z',
  manga: { id: 'm1', title: 'Berserk', author: 'Miura', image: '', media_type: 'Manga' },
};

describe('MangaLibraryPage', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockIsAuthenticated = false;
    mockIsAuthLoading = false;
  });

  // L'icône d'étiquette n'apparaissait qu'APRÈS la résolution Firebase, alors
  // que les cartes viennent du cache persisté 24 h et sont peintes tout de
  // suite : elle surgissait sur une grille déjà affichée. Elle est désormais
  // là dès le premier rendu, mais inerte tant que l'auth n'est pas tranchée —
  // cliquable, elle ouvrirait le sélecteur sans session.
  describe('category button during auth resolution', () => {
    const categoryButton = () => screen.getByRole('button', { name: /Catégories de Berserk/i });

    it('is present but disabled while Firebase has not answered', async () => {
      mockIsAuthenticated = false;
      mockIsAuthLoading = true;
      mockApiClient.mockResolvedValue([fav]);

      renderPage();

      expect(await screen.findByText('Berserk')).toBeInTheDocument();
      expect(categoryButton()).toBeDisabled();
    });

    it('becomes usable once the user is known to be signed in', async () => {
      mockIsAuthenticated = true;
      mockIsAuthLoading = false;
      mockApiClient.mockResolvedValue([fav]);

      renderPage();

      expect(await screen.findByText('Berserk')).toBeInTheDocument();
      expect(categoryButton()).toBeEnabled();
    });

    it('is gone once the visitor is known to be anonymous', async () => {
      mockIsAuthenticated = false;
      mockIsAuthLoading = false;
      mockApiClient.mockResolvedValue([fav]);

      renderPage();

      expect(await screen.findByText('Berserk')).toBeInTheDocument();
      expect(screen.queryByRole('button', { name: /Catégories de Berserk/i })).toBeNull();
    });
  });

  // Audit dette 2026-07-19: a failed load used to be swallowed and rendered as
  // an (empty) library — misleading. It must now surface a distinct error state.
  it('shows an error state (not the empty state) when the favorites query fails', async () => {
    mockApiClient.mockRejectedValue(new Error('401 Unauthorized'));

    renderPage();

    expect(await screen.findByText(/Bibliothèque indisponible/i)).toBeInTheDocument();
    expect(screen.getByText(/Réessayer/i)).toBeInTheDocument();
    // The "empty library" copy must NOT be shown on a load failure.
    expect(screen.queryByText(/Bibliothèque vide/i)).not.toBeInTheDocument();
  });

  it('renders the empty state when the query succeeds with no favorites', async () => {
    mockApiClient.mockResolvedValue([]);

    renderPage();

    expect(await screen.findByText(/Bibliothèque vide/i)).toBeInTheDocument();
    expect(screen.queryByText(/Bibliothèque indisponible/i)).not.toBeInTheDocument();
  });

  it('renders favorites when the query returns data', async () => {
    mockApiClient.mockResolvedValue([fav]);

    renderPage();

    expect(await screen.findByText('Berserk')).toBeInTheDocument();
  });

  // Task 10: the card surfaces server-computed chapter progress and links back
  // to the media detail page (which already renders the "Reprendre" banner),
  // instead of calling the per-manga progress API for every card.
  it('shows the read/total chapter progress and a resume link to the media detail page', async () => {
    mockApiClient.mockResolvedValue([fav]);

    renderPage();

    expect(await screen.findByText('3/5 lus')).toBeInTheDocument();
    const resumeLink = screen.getByRole('link', { name: /reprendre/i });
    expect(resumeLink).toHaveAttribute('href', '/media/Manga/m1/');
  });

  it('hides the resume link when the manga was never opened, or is fully read', async () => {
    mockApiClient.mockResolvedValue([
      { ...fav, id: 2, read_count: 0, total_chapters: 5, has_started: false },
      { ...fav, id: 3, read_count: 5, total_chapters: 5, has_started: true },
    ]);

    renderPage();

    expect(await screen.findByText('0/5 lus')).toBeInTheDocument();
    expect(screen.getByText('5/5 lus')).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: /reprendre/i })).not.toBeInTheDocument();
  });

  // The card used to key the link on read_count > 0, i.e. "at least one chapter
  // finished". Someone in the middle of chapter 1 has read_count === 0 and got
  // no button, while the media page and the Tachidesk popup were both offering
  // "Reprendre au chapitre 1 — page 12/83" for that very same state.
  it('shows the resume link mid-first-chapter, when no chapter is finished yet', async () => {
    mockApiClient.mockResolvedValue([
      { ...fav, id: 4, read_count: 0, total_chapters: 5, has_started: true },
    ]);

    renderPage();

    expect(await screen.findByText('0/5 lus')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /reprendre/i })).toHaveAttribute(
      'href',
      '/media/Manga/m1/',
    );
  });

  // Task 5 : the category pill count must reflect the active status tab
  // (a client-side intersection over the already-loaded favorites), and the
  // final list must honor both filters at once — not just the category one.
  it('crosses the active status tab with the selected category', async () => {
    mockIsAuthenticated = true;
    const categories = [{ id: 1, name: 'Shonen', position: 0, manga_count: 2 }];
    const favorites = [
      {
        ...fav,
        id: 10,
        status: 'reading',
        category_ids: [1],
        manga: { ...fav.manga, id: 'm10', title: 'ShonenReading' },
      },
      {
        ...fav,
        id: 11,
        status: 'completed',
        category_ids: [1],
        manga: { ...fav.manga, id: 'm11', title: 'ShonenCompleted' },
      },
      {
        ...fav,
        id: 12,
        status: 'reading',
        category_ids: [],
        manga: { ...fav.manga, id: 'm12', title: 'NoCatReading' },
      },
    ];
    mockApiClient.mockImplementation((url: string) =>
      Promise.resolve(url.includes('/library/categories/') ? categories : favorites),
    );

    renderPage();

    // Les pastilles n'ont plus d'`aria-label` : leur nom accessible est le
    // texte visible, compteur COMPRIS. Les requêtes le vérifient au passage —
    // un `aria-label={category.name}` réintroduit ferait échouer ce match,
    // parce qu'il masquerait le compteur croisé aux lecteurs d'écran.
    // "Toutes" statuts, catégorie "Toutes" : les 3 favoris sont visibles.
    expect(await screen.findByRole('button', { name: /^Shonen\s*\d+$/ })).toBeInTheDocument();
    expect(await screen.findByText('ShonenReading')).toBeInTheDocument();
    expect(screen.getByText('ShonenCompleted')).toBeInTheDocument();
    expect(screen.getByText('NoCatReading')).toBeInTheDocument();

    // Onglet "En cours" : la pastille "Shonen" ne doit plus annoncer 2 (le
    // manga_count global) mais 1 — seul ShonenReading est à la fois "reading"
    // et dans la catégorie.
    await userEvent.click(screen.getByRole('button', { name: /en cours/i }));
    const shonenPill = await screen.findByRole('button', { name: /^Shonen\s*\d+$/ });
    expect(shonenPill).toHaveTextContent('1');
    // Croisement pas encore appliqué (catégorie toujours "Toutes") : les deux
    // favoris "reading" restent visibles, seul le "completed" disparaît.
    expect(screen.getByText('ShonenReading')).toBeInTheDocument();
    expect(screen.getByText('NoCatReading')).toBeInTheDocument();
    expect(screen.queryByText('ShonenCompleted')).not.toBeInTheDocument();

    await userEvent.click(shonenPill);

    // Croisement des deux filtres : "reading" ∩ "Shonen" = ShonenReading seul.
    expect(await screen.findByText('ShonenReading')).toBeInTheDocument();
    expect(screen.queryByText('ShonenCompleted')).not.toBeInTheDocument();
    expect(screen.queryByText('NoCatReading')).not.toBeInTheDocument();
  });

  it('shows only favorites without any category via the "Sans catégorie" chip', async () => {
    mockIsAuthenticated = true;
    const categories = [{ id: 1, name: 'Shonen', position: 0, manga_count: 1 }];
    const favorites = [
      {
        ...fav,
        id: 20,
        status: 'reading',
        category_ids: [1],
        manga: { ...fav.manga, id: 'm20', title: 'ShonenReading' },
      },
      {
        ...fav,
        id: 21,
        status: 'reading',
        category_ids: [],
        manga: { ...fav.manga, id: 'm21', title: 'NoCatReading' },
      },
    ];
    mockApiClient.mockImplementation((url: string) =>
      Promise.resolve(url.includes('/library/categories/') ? categories : favorites),
    );

    renderPage();

    await userEvent.click(await screen.findByRole('button', { name: /^Sans catégorie\s*\d+$/ }));

    expect(await screen.findByText('NoCatReading')).toBeInTheDocument();
    expect(screen.queryByText('ShonenReading')).not.toBeInTheDocument();
  });

  // Review follow-up: `categories` reads as `[]` both while the categories
  // request is still in flight and once it has resolved with none. Without
  // distinguishing the two, a user who already has categories briefly sees
  // the "create one" prompt on a slow network. The other tests all resolve
  // immediately, so `findBy*` never catches this intermediate frame — this
  // one holds the categories promise open on purpose.
  it('does not show the "create a category" prompt while categories are still loading', async () => {
    mockIsAuthenticated = true;
    const favorites = [{ ...fav, category_ids: [1] }];
    let resolveCategories: (value: unknown) => void = () => {};
    const categoriesPromise = new Promise((resolve) => {
      resolveCategories = resolve;
    });
    mockApiClient.mockImplementation((url: string) =>
      url.includes('/library/categories/') ? categoriesPromise : Promise.resolve(favorites),
    );

    renderPage();

    // Favorites have resolved (the manga card is on screen) but the
    // categories request is still pending: no empty-state prompt should
    // flash, since this user may well already have categories.
    expect(await screen.findByText(fav.manga.title)).toBeInTheDocument();
    expect(screen.queryByText(/créer une catégorie/i)).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Toutes' })).not.toBeInTheDocument();

    resolveCategories([{ id: 1, name: 'Shonen', position: 0, manga_count: 1 }]);

    expect(await screen.findByRole('button', { name: /^Shonen\s*\d+$/ })).toBeInTheDocument();
    expect(screen.queryByText(/créer une catégorie/i)).not.toBeInTheDocument();
  });

  // Task 6: the tag icon on each card must open the shared CategoryPicker
  // pre-filled with THAT card's own categories, not some stale/shared state —
  // and switching to a different card must not carry over the previous
  // card's local edits (the `key={mediaId}` remount is what guarantees this).
  it('opens the category picker for the clicked card with its own categories, and does not leak edits when switching cards', async () => {
    mockIsAuthenticated = true;
    const categories = [
      { id: 1, name: 'Shonen', position: 0, manga_count: 2 },
      { id: 2, name: 'Seinen', position: 1, manga_count: 1 },
    ];
    const favorites = [
      {
        ...fav,
        id: 30,
        category_ids: [1],
        manga: { ...fav.manga, id: 'm30', title: 'CardA' },
      },
      {
        ...fav,
        id: 31,
        category_ids: [2],
        manga: { ...fav.manga, id: 'm31', title: 'CardB' },
      },
    ];
    mockApiClient.mockImplementation((url: string) =>
      Promise.resolve(url.includes('/library/categories/') ? categories : favorites),
    );

    renderPage();

    await userEvent.click(await screen.findByRole('button', { name: 'Catégories de CardA' }));

    expect(await screen.findByRole('checkbox', { name: 'Shonen' })).toBeChecked();
    expect(screen.getByRole('checkbox', { name: 'Seinen' })).not.toBeChecked();

    // Toggle an extra category on CardA's picker — this local edit must not
    // bleed into CardB's picker once we switch cards.
    await userEvent.click(screen.getByRole('checkbox', { name: 'Seinen' }));
    expect(screen.getByRole('checkbox', { name: 'Seinen' })).toBeChecked();

    await userEvent.click(screen.getByRole('button', { name: 'Fermer' }));
    await userEvent.click(await screen.findByRole('button', { name: 'Catégories de CardB' }));

    expect(await screen.findByRole('checkbox', { name: 'Shonen' })).not.toBeChecked();
    expect(screen.getByRole('checkbox', { name: 'Seinen' })).toBeChecked();
  });

  // Review follow-up: the manager modal and the picker used to be mounted
  // OUTSIDE the isAuthenticated block. Nothing leaked only because an
  // anonymous visitor has no card to click — a transitive guard, held by
  // nothing. This test is the net: a visitor must trigger no
  // /library/categories/ call at all, and see no category surface.
  // Also covers the backup panel (I1 review follow-up): its two routes are
  // IsAuthenticated server-side, so an anonymous visitor must not see it
  // either — a visible "Exporter" button would only ever end in a 401 toast.
  it('never queries categories nor renders any category surface for an anonymous visitor', async () => {
    mockIsAuthenticated = false;
    // Un anonyme n'a normalement pas de favori ; on lui en sert un quand même
    // pour prouver que la garde tient, et n'est pas juste une conséquence
    // d'une grille vide.
    mockApiClient.mockImplementation((url: string) =>
      Promise.resolve(url.includes('/library/categories/') ? [] : [{ ...fav, category_ids: [1] }]),
    );

    renderPage();

    expect(await screen.findByText('Berserk')).toBeInTheDocument();
    expect(
      mockApiClient.mock.calls.filter(([url]) => String(url).includes('/library/categories/')),
    ).toHaveLength(0);
    expect(screen.queryByRole('button', { name: 'Toutes' })).not.toBeInTheDocument();
    expect(screen.queryByText(/créer une catégorie/i)).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Catégories de/ })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /exporter/i })).not.toBeInTheDocument();
  });
});
