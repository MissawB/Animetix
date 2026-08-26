import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { ChapterList } from '../ChapterList';
import { fetchServerQueue, enqueueOnServer } from '../../offline/serverDownloads';
import { useToastStore } from '../../../../store/toastStore';
import {
  addToQueueMock,
  invalidateQueriesMock,
  mockState,
  type ChaptersQueryResult,
} from './serverDownloadsTestKit';

// Les fabriques vivent dans `serverDownloadsTestKit` : `MangaDetailModal.server
// .test.tsx` pose exactement les mêmes. Import DYNAMIQUE obligatoire, les
// factories de `vi.mock` étant hissées au-dessus des imports statiques.
vi.mock('@tanstack/react-query', async () =>
  (await import('./serverDownloadsTestKit')).reactQueryMock(),
);
vi.mock('../../offline/serverDownloads', async () =>
  (await import('./serverDownloadsTestKit')).serverDownloadsMock(),
);
vi.mock('../../../../store/authStore', async () =>
  (await import('./serverDownloadsTestKit')).authStoreMock(),
);
vi.mock('../../offline/useDownloadQueue', async () =>
  (await import('./serverDownloadsTestKit')).downloadQueueMock(),
);

vi.mock('../ChapterDownloadButton', () => ({
  ChapterDownloadButton: () => <button type="button">download</button>,
}));

interface ApiChapter {
  id: number;
  number: number;
  title: string;
  pages: unknown[];
}

interface ChapterProgress {
  number: number;
  is_read: boolean;
  is_bookmarked: boolean;
  last_page_read: number;
  page_count: number;
}

interface MangaProgressData {
  resume: { chapter_number: number } | null;
  read_count: number;
  total_count: number;
}

const setChapters = (result: ChaptersQueryResult) => {
  mockState.chapters = result;
};

// Mock au niveau du hook, fidèle à la vraie signature `(mediaId, enabled)` :
// `enabled` false (anonyme) ne renvoie aucune donnée, comme la query réelle.
let mockProgressData: MangaProgressData | undefined;
let mockByChapter = new Map<number, ChapterProgress>();
vi.mock('../../progress/useMangaProgress', () => ({
  useMangaProgress: (_mediaId: string, enabled: boolean) =>
    enabled
      ? { data: mockProgressData, byChapter: mockByChapter }
      : { data: undefined, byChapter: new Map() },
  mangaProgressKey: (mediaId: string) => ['manga', mediaId, 'progress'],
}));

const markChaptersReadMock = vi.fn().mockResolvedValue(undefined);
const putChapterBookmarkMock = vi.fn().mockResolvedValue(undefined);
vi.mock('../../progress/progressService', () => ({
  markChaptersRead: (...args: unknown[]) => markChaptersReadMock(...args),
  putChapterBookmark: (...args: unknown[]) => putChapterBookmarkMock(...args),
}));

const TWO_CHAPTERS: ApiChapter[] = [
  { id: 1, number: 1, title: 'Romance Dawn', pages: [] },
  { id: 2, number: 2, title: 'Buggy the Clown', pages: [] },
];

const renderList = (overrides: { mediaId?: string } = {}) =>
  render(
    <MemoryRouter>
      <ChapterList mediaId={overrides.mediaId ?? '42'} mediaTitle="One Piece" />
    </MemoryRouter>,
  );

describe('ChapterList', () => {
  beforeEach(() => {
    setChapters({ data: undefined, isLoading: true, isError: false });
    mockState.isAuthenticated = false;
    mockState.isOwner = true;
    mockProgressData = undefined;
    mockByChapter = new Map();
    invalidateQueriesMock.mockClear();
    markChaptersReadMock.mockClear();
    putChapterBookmarkMock.mockClear();
  });

  it('renders a loading message', () => {
    renderList();
    expect(screen.getByText(/Chargement des chapitres/)).toBeInTheDocument();
  });

  it('renders an error message', () => {
    setChapters({ data: undefined, isLoading: false, isError: true });
    renderList();
    expect(screen.getByText(/Erreur lors du chargement/)).toBeInTheDocument();
  });

  it('renders an empty message when there are no chapters', () => {
    setChapters({ data: [], isLoading: false, isError: false });
    renderList();
    expect(screen.getByText(/Aucun chapitre disponible/)).toBeInTheDocument();
  });

  it('renders chapter rows with titles and links', () => {
    setChapters({
      isLoading: false,
      isError: false,
      data: [
        { id: 1, number: 1, title: 'Romance Dawn', pages: [] },
        { id: 2, number: 2, title: '', pages: [] },
      ],
    });
    renderList();
    expect(screen.getByText('Romance Dawn')).toBeInTheDocument();
    // Falls back to "Chapitre {number}" when no title is provided.
    expect(screen.getByText('Chapitre 2')).toBeInTheDocument();
    expect(screen.getByText('Romance Dawn').closest('a')).toHaveAttribute(
      'href',
      '/media/manga/42/1/',
    );
  });

  it('shows the resume banner and read badges for an authenticated visitor', () => {
    mockState.isAuthenticated = true;
    mockProgressData = { resume: { chapter_number: 2 }, read_count: 1, total_count: 2 };
    mockByChapter = new Map([
      [1, { number: 1, is_read: true, is_bookmarked: false, last_page_read: 82, page_count: 83 }],
    ]);
    setChapters({ isLoading: false, isError: false, data: TWO_CHAPTERS });
    renderList();

    // Bandeau de reprise, avec les bons compteurs.
    expect(screen.getByText(/Reprendre au chapitre 2/i)).toBeInTheDocument();
    expect(screen.getByText('1/2 lus')).toBeInTheDocument();

    // Chapitre 1 : progression connue et lue -> badge "lu".
    expect(screen.getByRole('button', { name: /marquer comme non lu/i })).toBeInTheDocument();
    // Chapitre 2 : pas d'entrée dans byChapter -> badge par défaut "non lu".
    expect(screen.getByRole('button', { name: /marquer comme lu/i })).toBeInTheDocument();
  });

  it('toggles read state via markChaptersRead and invalidates the progress cache', async () => {
    mockState.isAuthenticated = true;
    mockProgressData = { resume: null, read_count: 0, total_count: 1 };
    mockByChapter = new Map([
      [1, { number: 1, is_read: true, is_bookmarked: false, last_page_read: 82, page_count: 83 }],
    ]);
    setChapters({
      isLoading: false,
      isError: false,
      data: [{ id: 1, number: 1, title: 'Romance Dawn', pages: [] }],
    });
    renderList();

    const toggleBtn = screen.getByRole('button', { name: /marquer comme non lu/i });
    await userEvent.click(toggleBtn);

    expect(markChaptersReadMock).toHaveBeenCalledWith('42', [1], false);
    await waitFor(() =>
      expect(invalidateQueriesMock).toHaveBeenCalledWith({
        queryKey: ['manga', '42', 'progress'],
      }),
    );
  });

  it('renders no resume banner and no read badges for an anonymous visitor', () => {
    mockState.isAuthenticated = false;
    // Même si des données de progression existaient quelque part, un visiteur
    // anonyme ne doit jamais les voir ni déclencher le hook en mode "enabled".
    mockProgressData = { resume: { chapter_number: 2 }, read_count: 1, total_count: 2 };
    mockByChapter = new Map([
      [1, { number: 1, is_read: true, is_bookmarked: false, last_page_read: 82, page_count: 83 }],
    ]);
    setChapters({ isLoading: false, isError: false, data: TWO_CHAPTERS });
    renderList();

    expect(screen.queryByText(/Reprendre au chapitre/i)).not.toBeInTheDocument();
    expect(
      screen.queryByRole('button', { name: /marquer comme (non )?lu/i }),
    ).not.toBeInTheDocument();
  });

  /** Deux chapitres affichés, le SECOND seulement marqué. */
  const withOneBookmark = () => {
    mockState.isAuthenticated = true;
    setChapters({ data: TWO_CHAPTERS, isLoading: false, isError: false });
    mockByChapter = new Map([
      [1, { number: 1, is_read: false, is_bookmarked: false, last_page_read: 0, page_count: 0 }],
      [2, { number: 2, is_read: false, is_bookmarked: true, last_page_read: 0, page_count: 0 }],
    ]);
  };

  it('shows no bookmark control to an anonymous visitor', async () => {
    setChapters({ data: TWO_CHAPTERS, isLoading: false, isError: false });
    mockState.isAuthenticated = false;
    renderList();

    expect(await screen.findByText(/Romance Dawn/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /signet/i })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /signets seulement/i })).not.toBeInTheDocument();
  });

  it('sends the wanted state when the star is clicked', async () => {
    withOneBookmark();
    const user = userEvent.setup();
    renderList();

    await user.click((await screen.findAllByRole('button', { name: /poser un signet/i }))[0]);

    expect(putChapterBookmarkMock).toHaveBeenCalledWith('42', 1, true);
    // Pas de mise à jour optimiste : l'étoile doit tenir sa valeur de la cache
    // invalidée, pas d'un état local. Sans cette assertion, supprimer
    // l'invalidation dans `handleToggleBookmark` laissait les 18 tests verts.
    await waitFor(() =>
      expect(invalidateQueriesMock).toHaveBeenCalledWith({
        queryKey: ['manga', '42', 'progress'],
      }),
    );
  });

  it('keeps only the bookmarked chapters when the filter is on', async () => {
    withOneBookmark();
    const user = userEvent.setup();
    renderList();

    await user.click(await screen.findByRole('button', { name: /signets seulement/i }));

    expect(screen.getByText(/Buggy the Clown/)).toBeInTheDocument();
    expect(screen.queryByText(/Romance Dawn/)).not.toBeInTheDocument();
  });

  // Si la liste NON filtrée était passée à `ChapterSelection`, « Tous »
  // sélectionnerait des chapitres invisibles et le compteur annoncerait 2.
  it('gives the selection only the chapters it displays', async () => {
    withOneBookmark();
    const user = userEvent.setup();
    renderList();

    await user.click(await screen.findByRole('button', { name: /signets seulement/i }));
    await user.click(screen.getByRole('button', { name: /^sélectionner$/i }));
    await user.click(screen.getByRole('button', { name: /^tous$/i }));

    expect(screen.getByRole('button', { name: /télécharger \(1\)/i })).toBeInTheDocument();
  });

  it('says so when the filter leaves nothing', async () => {
    mockState.isAuthenticated = true;
    setChapters({ data: TWO_CHAPTERS, isLoading: false, isError: false });
    mockByChapter = new Map();
    const user = userEvent.setup();
    renderList();

    await user.click(await screen.findByRole('button', { name: /signets seulement/i }));

    expect(screen.getByText(/aucun chapitre marqué/i)).toBeInTheDocument();
  });
});

describe('ChapterList — mise en file', () => {
  beforeEach(() => {
    setChapters({ isLoading: false, isError: false, data: TWO_CHAPTERS });
    mockState.isAuthenticated = false;
    mockState.isOwner = true;
    mockProgressData = undefined;
    mockByChapter = new Map();
    addToQueueMock.mockClear();
  });

  it('queues exactly the chapters that were ticked', async () => {
    const user = userEvent.setup();
    renderList();

    await user.click(await screen.findByRole('button', { name: /Sélectionner/ }));
    await user.click(screen.getByRole('checkbox', { name: /chapitre 1/i }));
    await user.click(screen.getByRole('button', { name: /Télécharger \(1\)/ }));

    expect(addToQueueMock).toHaveBeenCalledWith([
      expect.objectContaining({ mediaId: '42', chapterNumber: 1 }),
    ]);
  });
});

describe('ChapterList — préparation sur le serveur', () => {
  beforeEach(() => {
    setChapters({ isLoading: false, isError: false, data: TWO_CHAPTERS });
    // Remise à zéro obligatoire : un test qui pose `isOwner = false` sans
    // cette ligne contaminerait tous les suivants du bloc.
    mockState.isOwner = true;
    mockProgressData = undefined;
    mockByChapter = new Map();
    vi.mocked(fetchServerQueue).mockClear();
    vi.mocked(enqueueOnServer).mockClear();
    invalidateQueriesMock.mockClear();
    useToastStore.setState({ toasts: [] });
  });

  // Une cause par test : sans ça, l'une pourrait disparaître sans rougir. Un
  // chapitre est coché AVANT lecture du bouton, sinon `ordered.length === 0`
  // masquerait `disabled: serverDisabled` — vérifié par mutation (retrait de
  // la prop dans ChapterList.tsx => rouge, revert).
  it('explains that an account is needed when the visitor is anonymous', async () => {
    // Suwayomi répond bien : la seule cause est l'absence de session.
    vi.mocked(fetchServerQueue).mockResolvedValue({ state: 'STOPPED', queue: [] });
    mockState.isAuthenticated = false;
    const user = userEvent.setup();
    renderList({ mediaId: 'suwayomi:1:42' });

    await user.click(await screen.findByRole('button', { name: /sélectionner/i }));
    await user.click(screen.getByRole('checkbox', { name: /chapitre 1/i }));

    const button = screen.getByRole('button', { name: /préparer sur le serveur/i });
    expect(button).toBeDisabled();
    // Le motif doit être LISIBLE : Chromium n'affiche aucun tooltip natif sur
    // un contrôle désactivé, et un `<button disabled>` n'est pas annoncé par
    // un lecteur d'écran. Le `title` reste posé, mais il ne suffit pas.
    expect(screen.getByRole('status')).toHaveTextContent(/connecte-toi/i);
    expect(button.getAttribute('title')).toMatch(/connecte-toi/i);
  });

  it('explains that an ORDINARY account is not enough, with a distinct message', async () => {
    // La file du serveur est PARTAGÉE : Suwayomi est mono-utilisateur, donc
    // empiler modifie l'état de tout le site. « Connecte-toi » n'aiderait pas
    // quelqu'un déjà connecté — d'où un message distinct du cas anonyme, et
    // pas une simple réutilisation.
    vi.mocked(fetchServerQueue).mockResolvedValue({ state: 'STOPPED', queue: [] });
    mockState.isAuthenticated = true;
    mockState.isOwner = false;
    const user = userEvent.setup();
    renderList({ mediaId: 'suwayomi:1:42' });

    await user.click(await screen.findByRole('button', { name: /sélectionner/i }));
    await user.click(screen.getByRole('checkbox', { name: /chapitre 1/i }));

    const button = screen.getByRole('button', { name: /préparer sur le serveur/i });
    expect(button).toBeDisabled();
    expect(screen.getByRole('status')).toHaveTextContent(/administrateur/i);
    expect(screen.getByRole('status')).not.toHaveTextContent(/connecte-toi/i);
  });

  it('explains that Suwayomi is unreachable when the status query fails', async () => {
    // Session valide : la seule cause est l'indisponibilité du serveur.
    vi.mocked(fetchServerQueue).mockRejectedValue(new Error('503'));
    mockState.isAuthenticated = true;
    const user = userEvent.setup();
    renderList({ mediaId: 'suwayomi:1:42' });

    await user.click(await screen.findByRole('button', { name: /sélectionner/i }));
    await user.click(screen.getByRole('checkbox', { name: /chapitre 1/i }));

    await waitFor(() => {
      const button = screen.getByRole('button', { name: /préparer sur le serveur/i });
      expect(button).toBeDisabled();
      expect(screen.getByRole('status')).toHaveTextContent(/injoignable/i);
      expect(button.getAttribute('title')).toMatch(/injoignable/i);
    });
  });

  // Chemin actif (aucune cause présente) : pendant du test de mise en file
  // principal, pour l'action serveur. Assère aussi le bornage des appels à
  // `fetchServerQueue` — régression Important 1, dépendance d'effet instable
  // rebouclant le rendu (3802 appels / 3803 rendus mesurés en 300 ms avant
  // correction) : un rendu stable ne doit en produire qu'UN seul.
  it('sends the composite media id and ticked numbers, and queries status only once', async () => {
    vi.mocked(fetchServerQueue).mockResolvedValue({ state: 'STARTED', queue: [] });
    mockState.isAuthenticated = true;
    const user = userEvent.setup();
    renderList({ mediaId: 'suwayomi:1:42' });

    await user.click(await screen.findByRole('button', { name: /sélectionner/i }));
    await user.click(screen.getByRole('checkbox', { name: /chapitre 1/i }));

    const button = await screen.findByRole('button', { name: /préparer sur le serveur/i });
    await waitFor(() => expect(button).not.toBeDisabled());
    await user.click(button);

    expect(enqueueOnServer).toHaveBeenCalledWith('suwayomi:1:42', [1]);
    // Laisse une marge à l'event loop pour révéler une éventuelle boucle.
    await new Promise((resolve) => setTimeout(resolve, 20));
    expect(fetchServerQueue).toHaveBeenCalledTimes(1);
  });

  // La barre de sélection se referme au clic : sans retour, rien ne distingue
  // « c'est parti » de « le clic n'a rien fait ». Et sans invalidation, la
  // section de suivi de la page hors-ligne resterait sur son cache de 60 s.
  it('confirms the success out loud and refreshes the tracking section', async () => {
    vi.mocked(fetchServerQueue).mockResolvedValue({ state: 'STARTED', queue: [] });
    mockState.isAuthenticated = true;
    const user = userEvent.setup();
    renderList({ mediaId: 'suwayomi:1:42' });

    await user.click(await screen.findByRole('button', { name: /sélectionner/i }));
    await user.click(screen.getByRole('checkbox', { name: /chapitre 1/i }));
    const button = await screen.findByRole('button', { name: /préparer sur le serveur/i });
    await waitFor(() => expect(button).not.toBeDisabled());
    await user.click(button);

    await waitFor(() => {
      expect(
        useToastStore
          .getState()
          .toasts.map((t) => t.message)
          .join(' '),
      ).toMatch(/confiés au serveur/i);
    });
    expect(invalidateQueriesMock).toHaveBeenCalledWith({
      queryKey: ['suwayomi', 'server-downloads'],
    });
  });

  it('offers nothing, and queries no status, for a media that does not come from Suwayomi', async () => {
    vi.mocked(fetchServerQueue).mockResolvedValue({ state: 'STOPPED', queue: [] });
    mockState.isAuthenticated = true;
    const user = userEvent.setup();
    renderList({ mediaId: 'anilist:12345' });

    await user.click(await screen.findByRole('button', { name: /sélectionner/i }));

    expect(
      screen.queryByRole('button', { name: /préparer sur le serveur/i }),
    ).not.toBeInTheDocument();
    // enabled:canUse (Important 3) : aucune requête pour non-Suwayomi.
    await new Promise((resolve) => setTimeout(resolve, 0));
    expect(fetchServerQueue).not.toHaveBeenCalled();
  });

  it('rend inouvrable un chapitre absent de la source active', () => {
    // Sans cela, cliquer le 900 après une bascule lit les pages EN CACHE de
    // l'ancienne source, sous une fiche annonçant la nouvelle.
    setChapters({
      isLoading: false,
      isError: false,
      data: [
        { id: 1, number: 1, title: 'Romance Dawn', pages: [], is_available: true },
        { id: 2, number: 900, title: 'Vieux chapitre', pages: [], is_available: false },
      ],
    });
    renderList();

    expect(screen.getByText('Vieux chapitre').closest('a')).toBeNull();
    expect(screen.getByTestId('chapitre-indisponible-900')).toHaveAttribute('title');
    expect(screen.getByText(/absent de la source active/i)).toBeInTheDocument();
    // Le disponible garde son lien : le motif distingue, il n'éteint pas tout.
    expect(screen.getByText('Romance Dawn').closest('a')).toHaveAttribute(
      'href',
      '/media/manga/42/1/',
    );
    // Un seul bouton de téléchargement : celui du chapitre disponible.
    expect(screen.getAllByRole('button', { name: 'download' })).toHaveLength(1);
  });

  it('traite un chapitre sans le champ comme disponible', () => {
    // Le cache react-query persiste 24 h : une charge utile d'hier ne porte
    // pas `is_available`, et l'absence ne doit PAS éteindre la liste entière.
    setChapters({ isLoading: false, isError: false, data: TWO_CHAPTERS });
    renderList();

    expect(screen.getByText('Romance Dawn').closest('a')).not.toBeNull();
    expect(screen.queryByText(/absent de la source active/i)).toBeNull();
  });
});
