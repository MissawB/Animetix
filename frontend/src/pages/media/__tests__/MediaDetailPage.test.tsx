import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { vi } from 'vitest';
import MediaDetailPage from '../MediaDetailPage';
import { useMediaDetail } from '../../../features/media/hooks/useMediaDetail';
import { useMediaCharacters } from '../../../features/media/hooks/useMediaCharacters';
import { useAuthStore } from '../../../store/authStore';

vi.mock('react-i18next', () => ({
  useTranslation: () => ({
    t: (key: string, defaultValue?: string) =>
      typeof defaultValue === 'string' ? defaultValue : key,
  }),
  // authStore.ts (imported for real below so the test can call
  // useAuthStore.setState) pulls in src/i18n/config.ts, which calls
  // i18n.use(initReactI18next) at module load. Without this export the
  // per-file mock above shadows the global setup.ts mock and that call
  // throws on import.
  initReactI18next: { type: '3rdParty', init: () => {} },
}));
vi.mock('../../../features/media/hooks/useMediaDetail', () => ({ useMediaDetail: vi.fn() }));
vi.mock('../../../features/media/hooks/useMediaCharacters', () => ({
  useMediaCharacters: vi.fn(),
}));
vi.mock('../../../features/manga-reader/components/ChapterList', () => ({
  ChapterList: () => <div data-testid="chapter-list" />,
}));
// Section testée séparément dans features/media/sources/__tests__ ; ici on ne
// vérifie que son emplacement, pas son comportement (elle utilise i18n.language,
// absent du mock react-i18next de ce fichier).
vi.mock('../../../features/media/sources/SourceBindingsSection', () => ({
  SourceBindingsSection: () => <div data-testid="source-bindings-section" />,
}));
vi.mock('../../../utils/apiClient', () => ({ apiClient: vi.fn() }));
// react-force-graph-2d ne tourne pas sous jsdom (canvas) — on mocke le composant
vi.mock('../components/CharacterGraph', () => ({
  CharacterGraph: () => <div data-testid="character-graph" />,
}));

const mockedUseMediaDetail = vi.mocked(useMediaDetail);
const mockedUseMediaCharacters = vi.mocked(useMediaCharacters);

const item = {
  id: '38000',
  title: 'Kimetsu no Yaiba',
  media_type: 'Anime',
  image: 'poster.jpg',
  genres: ['Action'],
  title_native: '鬼滅の刃',
  year: '2019',
  popularity: 3,
  description: 'Tanjiro devient pourfendeur de démons.',
  studios: ['ufotable'],
  seiyuu: [{ id: 1, name: 'Natsuki Hanae', sample_url: '', role: 'Tanjiro' }],
  related_items: [{ id: '40000', title: 'Saison 2', image: '' }],
};

// Extrait de `render(...)` pour pouvoir reconstruire le meme arbre dans un
// `rerender` (voir le test de navigation fiche -> fiche plus bas) : `render`
// seul ne permet pas de rejouer la meme forme d'arbre avec un mock modifie.
const pageTree = (mediaType = 'Anime', itemId = '38000') => (
  <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <MemoryRouter initialEntries={[`/media/${mediaType}/${itemId}/`]}>
      <Routes>
        <Route path="/media/:mediaType/:itemId/" element={<MediaDetailPage />} />
      </Routes>
    </MemoryRouter>
  </QueryClientProvider>
);

const renderPage = (mediaType = 'Anime', itemId = '38000') => render(pageTree(mediaType, itemId));

beforeEach(() => {
  vi.clearAllMocks();
  // Sans ce nettoyage, les assertions sur le nombre de <title> passent par
  // ORDRE D'EXECUTION : un <title> laisse par un test precedent (MediaMeta
  // n'est jamais demonte entre deux `render`) resterait dans `document.head`
  // et fausserait `querySelectorAll('title')` du test suivant. Meme garde
  // que PageMeta.test.tsx et MediaMeta.test.tsx, ses deux voisins directs.
  document.head.querySelectorAll('title, meta, script, link').forEach((n) => n.remove());
  useAuthStore.setState({ isAuthenticated: false });
  mockedUseMediaDetail.mockReturnValue({
    data: item,
    isLoading: false,
    isError: false,
  } as unknown as ReturnType<typeof useMediaDetail>);
  mockedUseMediaCharacters.mockReturnValue({
    data: { characters: [] },
    isLoading: false,
    isError: false,
  } as unknown as ReturnType<typeof useMediaCharacters>);
});

it('hides the micro-tags section when micro_tags is empty', () => {
  renderPage();
  expect(screen.queryByText(/micro-tags ia/i)).toBeNull();
  expect(screen.queryByText(/analyse en cours/i)).toBeNull();
});

it('shows the micro-tags section when micro_tags has entries', () => {
  mockedUseMediaDetail.mockReturnValue({
    data: { ...item, micro_tags: ['revenge', 'sibling-bond'] },
    isLoading: false,
    isError: false,
  } as unknown as ReturnType<typeof useMediaDetail>);
  renderPage();
  expect(screen.getByText(/micro-tags ia/i)).toBeInTheDocument();
  expect(screen.getByText('revenge')).toBeInTheDocument();
});

it('renders the loading skeleton while fetching', () => {
  mockedUseMediaDetail.mockReturnValue({
    data: undefined,
    isLoading: true,
    isError: false,
  } as unknown as ReturnType<typeof useMediaDetail>);
  const { container } = renderPage();
  expect(container.querySelector('.animate-pulse')).toBeTruthy();
});

it('renders the not-found state on error', () => {
  mockedUseMediaDetail.mockReturnValue({
    data: undefined,
    isLoading: false,
    isError: true,
  } as unknown as ReturnType<typeof useMediaDetail>);
  renderPage();
  expect(screen.getByText(/œuvre introuvable/i)).toBeInTheDocument();
});

it('renders hero title, synopsis and studio', () => {
  renderPage();
  expect(screen.getByRole('heading', { level: 1, name: /kimetsu no yaiba/i })).toBeInTheDocument();
  expect(screen.getByText(/pourfendeur de démons/i)).toBeInTheDocument();
  expect(screen.getByText('ufotable')).toBeInTheDocument();
});

it('renders the seiyuu section when present and hides it when absent', () => {
  renderPage();
  expect(screen.getByText('Natsuki Hanae')).toBeInTheDocument();
  mockedUseMediaDetail.mockReturnValue({
    data: { ...item, seiyuu: [] },
    isLoading: false,
    isError: false,
  } as unknown as ReturnType<typeof useMediaDetail>);
  renderPage();
  expect(screen.queryAllByText('Natsuki Hanae')).toHaveLength(1); // only the first render's copy
});

it('links related items with the capitalized media type', () => {
  renderPage();
  expect(screen.getByRole('link', { name: /saison 2/i })).toHaveAttribute(
    'href',
    '/media/Anime/40000/',
  );
});

it('shows the chapter list only for manga', () => {
  renderPage();
  expect(screen.queryByTestId('chapter-list')).toBeNull();
  mockedUseMediaDetail.mockReturnValue({
    data: { ...item, media_type: 'Manga' },
    isLoading: false,
    isError: false,
  } as unknown as ReturnType<typeof useMediaDetail>);
  renderPage('Manga', '99');
  expect(screen.getByTestId('chapter-list')).toBeInTheDocument();
});

it('affiche la section des sources AVANT la liste de chapitres', () => {
  // L'ordre porte du sens : c'est la source active qui decide de ce que la
  // liste de chapitres affiche. Sans ce test, seule une relecture du JSX
  // garantit le placement.
  mockedUseMediaDetail.mockReturnValue({
    data: { ...item, media_type: 'Manga' },
    isLoading: false,
    isError: false,
  } as unknown as ReturnType<typeof useMediaDetail>);
  renderPage('Manga', '99');
  const section = screen.getByTestId('source-bindings-section');
  const chapitres = screen.getByTestId('chapter-list');
  expect(
    section.compareDocumentPosition(chapitres) & Node.DOCUMENT_POSITION_FOLLOWING,
  ).toBeTruthy();
});

it('shows the characters section when characters exist', () => {
  mockedUseMediaCharacters.mockReturnValue({
    data: { characters: [{ id: '126071', name: 'Tanjirou Kamado', image: '' }] },
    isLoading: false,
    isError: false,
  } as unknown as ReturnType<typeof useMediaCharacters>);
  renderPage();
  expect(screen.getByText(/personnages/i)).toBeInTheDocument();
  expect(screen.getByRole('link', { name: /tanjirou kamado/i })).toHaveAttribute(
    'href',
    '/character/126071/',
  );
});

it('hides the characters section when empty', () => {
  renderPage();
  expect(screen.queryByText(/personnages/i)).toBeNull();
});

it('offers "Voir les N personnages" when more exist and refetches with a limit', () => {
  mockedUseMediaCharacters.mockReturnValue({
    data: { characters: [{ id: '126071', name: 'Gon Freecss', image: '' }], total: 331 },
    isLoading: false,
    isError: false,
  } as unknown as ReturnType<typeof useMediaCharacters>);
  renderPage();
  // le mock t() ne fait pas l'interpolation {{count}}, on matche le gabarit
  const btn = screen.getByRole('button', { name: /voir les .*personnages/i });
  fireEvent.click(btn);
  expect(mockedUseMediaCharacters).toHaveBeenLastCalledWith('Anime', '38000', 500);
});

it('filters characters with the search bar', () => {
  mockedUseMediaCharacters.mockReturnValue({
    data: {
      characters: [
        { id: '1', name: 'Gon Freecss', image: '' },
        { id: '2', name: 'Killua Zoldyck', image: '' },
      ],
      total: 2,
    },
    isLoading: false,
    isError: false,
  } as unknown as ReturnType<typeof useMediaCharacters>);
  renderPage();
  fireEvent.change(screen.getByRole('searchbox'), { target: { value: 'killua' } });
  expect(screen.queryByText('Gon Freecss')).toBeNull();
  expect(screen.getByText('Killua Zoldyck')).toBeInTheDocument();
});

it('shows an empty message when no character matches the search', () => {
  mockedUseMediaCharacters.mockReturnValue({
    data: { characters: [{ id: '1', name: 'Gon Freecss', image: '' }], total: 1 },
    isLoading: false,
    isError: false,
  } as unknown as ReturnType<typeof useMediaCharacters>);
  renderPage();
  fireEvent.change(screen.getByRole('searchbox'), { target: { value: 'zzz' } });
  expect(screen.getByText(/aucun personnage ne correspond/i)).toBeInTheDocument();
});

it('paginates characters 18 per page', () => {
  const many = Array.from({ length: 20 }, (_, i) => ({
    id: String(i + 1),
    name: `Perso ${i + 1}`,
    image: '',
  }));
  mockedUseMediaCharacters.mockReturnValue({
    data: { characters: many, total: 20 },
    isLoading: false,
    isError: false,
  } as unknown as ReturnType<typeof useMediaCharacters>);
  renderPage();
  expect(screen.getByText('Perso 1')).toBeInTheDocument();
  expect(screen.queryByText('Perso 19')).toBeNull();
  expect(screen.getByText('1')).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: /page suivante/i }));
  expect(screen.getByText('Perso 19')).toBeInTheDocument();
  expect(screen.queryByText('Perso 1')).toBeNull();
  expect(screen.getByRole('button', { name: /page suivante/i })).toBeDisabled();
});

it('switches between the grid and the character graph', () => {
  mockedUseMediaCharacters.mockReturnValue({
    data: { characters: [{ id: '1', name: 'Gon Freecss', image: '' }], total: 1 },
    isLoading: false,
    isError: false,
  } as unknown as ReturnType<typeof useMediaCharacters>);
  renderPage();
  expect(screen.queryByTestId('character-graph')).toBeNull();
  fireEvent.click(screen.getByRole('button', { name: /^graphe$/i }));
  expect(screen.getByTestId('character-graph')).toBeInTheDocument();
  expect(screen.queryByText('Gon Freecss')).toBeNull();
  fireEvent.click(screen.getByRole('button', { name: /^grille$/i }));
  expect(screen.getByText('Gon Freecss')).toBeInTheDocument();
});

it('keeps the previous title during a card-to-card navigation, once the new card resolves', async () => {
  // Reproduit la vraie sequence de bug : useMediaDetail est indexee sur
  // [mediaType, itemId] sans placeholderData/keepPreviousData, donc une
  // navigation fiche -> fiche fait repasser `item` par `undefined` le temps
  // du refetch et la page rebascule sur le squelette de chargement.
  const { rerender } = renderPage();
  await waitFor(() => expect(document.title).toBe('Kimetsu no Yaiba — Animetix'));

  mockedUseMediaDetail.mockReturnValue({
    data: undefined,
    isLoading: true,
    isError: false,
  } as unknown as ReturnType<typeof useMediaDetail>);
  rerender(pageTree());

  // Le squelette est bien affiche...
  expect(screen.queryByRole('heading', { level: 1 })).toBeNull();
  // ...mais le titre de la fiche precedente reste en tete : MediaMeta n'a
  // ni ete demonte (il est hisse au-dessus des trois branches), ni rendu
  // `null` (il retient la derniere oeuvre connue).
  expect(document.title).toBe('Kimetsu no Yaiba — Animetix');

  mockedUseMediaDetail.mockReturnValue({
    data: { ...item, id: '40000', title: 'Kimetsu no Yaiba S2' },
    isLoading: false,
    isError: false,
  } as unknown as ReturnType<typeof useMediaDetail>);
  rerender(pageTree('Anime', '40000'));

  await waitFor(() => expect(document.title).toBe('Kimetsu no Yaiba S2 — Animetix'));
  expect(document.head.querySelectorAll('title')).toHaveLength(1);
});

it('drops the previous title on a definitive failure (invalid id from a stale carousel link)', async () => {
  // A la difference de la navigation transitoire ci-dessus, un echec
  // definitif (isLoading termine, toujours pas d'oeuvre) ne doit PAS garder
  // le titre de la fiche precedente : la page reste durablement sur
  // « Œuvre introuvable », et continuer d'y afficher le titre/OG d'une
  // autre oeuvre serait faux -- partager ce lien afficherait la vignette
  // d'une œuvre qui n'est pas celle demandee.
  const { rerender } = renderPage();
  await waitFor(() => expect(document.title).toBe('Kimetsu no Yaiba — Animetix'));

  mockedUseMediaDetail.mockReturnValue({
    data: undefined,
    isLoading: false,
    isError: true,
  } as unknown as ReturnType<typeof useMediaDetail>);
  rerender(pageTree('Anime', '999999'));

  expect(screen.getByText(/œuvre introuvable/i)).toBeInTheDocument();
  await waitFor(() => expect(document.title).not.toBe('Kimetsu no Yaiba — Animetix'));
  expect(document.title).toBe('Œuvre introuvable — Animetix');
  expect(document.head.querySelector('meta[property="og:title"]')).toBeNull();
  expect(document.head.querySelector('meta[name="description"]')).toBeNull();
});

it('hides the expand button when every character is already shown', () => {
  mockedUseMediaCharacters.mockReturnValue({
    data: { characters: [{ id: '126071', name: 'Gon Freecss', image: '' }], total: 1 },
    isLoading: false,
    isError: false,
  } as unknown as ReturnType<typeof useMediaCharacters>);
  renderPage();
  expect(screen.queryByRole('button', { name: /voir les .*personnages/i })).toBeNull();
});

// Une personne n'est pas une œuvre : les vieux liens `/media/Character/:id/`
// (cartes, cache persisté, partages) et `/media/Actor/:id/` renvoient vers la
// fiche de personne, sans charger l'œuvre qu'ils ne sont pas.
describe('MediaDetailPage — personnes', () => {
  const renderWithPersonRoutes = (mediaType: string, itemId: string) =>
    render(
      <QueryClientProvider
        client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
      >
        <MemoryRouter initialEntries={[`/media/${mediaType}/${itemId}/`]}>
          <Routes>
            <Route path="/media/:mediaType/:itemId/" element={<MediaDetailPage />} />
            <Route path="/character/:id/" element={<div>fiche personnage</div>} />
            <Route path="/staff/:id/" element={<div>fiche acteur</div>} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    );

  it('renvoie /media/Character/:id/ vers /character/:id/ sans charger de fiche d’œuvre', () => {
    mockedUseMediaDetail.mockReturnValue({
      data: undefined,
      isLoading: false,
      isError: false,
    } as unknown as ReturnType<typeof useMediaDetail>);
    renderWithPersonRoutes('Character', '422');
    expect(screen.getByText('fiche personnage')).toBeInTheDocument();
    // le hook est appelé sans type : sa requête reste désactivée
    expect(mockedUseMediaDetail).toHaveBeenCalledWith(undefined, '422');
  });

  it('renvoie /media/Actor/:id/ vers /staff/:id/', () => {
    mockedUseMediaDetail.mockReturnValue({
      data: undefined,
      isLoading: false,
      isError: false,
    } as unknown as ReturnType<typeof useMediaDetail>);
    renderWithPersonRoutes('Actor', '18897');
    expect(screen.getByText('fiche acteur')).toBeInTheDocument();
  });
});

// Étape B de la spec « fiches enrichies » (refus AdSense du 2026-09-24) : le
// serveur pré-rend ces deux sections (`seo/media.py`) ; la page doit les
// afficher aussi, sinon le robot lirait un contenu absent de la page.
describe('themes and Animetix neighbours', () => {
  const withData = (extra: Record<string, unknown>) =>
    mockedUseMediaDetail.mockReturnValue({
      data: { ...item, ...extra },
      isLoading: false,
      isError: false,
    } as unknown as ReturnType<typeof useMediaDetail>);

  it('shows the first ten tags as themes, in their rank order', () => {
    withData({ tags: Array.from({ length: 14 }, (_, i) => `Tag ${i}`) });
    renderPage();
    expect(screen.getByRole('heading', { name: 'Thèmes' })).toBeInTheDocument();
    expect(screen.getByText('Tag 9')).toBeInTheDocument();
    expect(screen.queryByText('Tag 10')).toBeNull();
  });

  it('links each neighbour computed by Animetix to its own page', () => {
    withData({
      neighbours: [
        { id: '5', media_type: 'Anime', title: 'Pluto' },
        { id: '7', media_type: 'Anime', title: 'Monster' },
      ],
    });
    renderPage();
    expect(screen.getByRole('heading', { name: 'Proches selon Animetix' })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Pluto' })).toHaveAttribute('href', '/media/Anime/5/');
    expect(screen.getByRole('link', { name: 'Monster' })).toHaveAttribute(
      'href',
      '/media/Anime/7/',
    );
  });

  it('shows neither section when the work has no tags and no neighbours', () => {
    renderPage();
    expect(screen.queryByRole('heading', { name: 'Thèmes' })).toBeNull();
    expect(screen.queryByRole('heading', { name: 'Proches selon Animetix' })).toBeNull();
  });
});
