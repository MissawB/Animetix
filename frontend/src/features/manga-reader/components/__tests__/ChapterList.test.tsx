import React from 'react';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { ChapterList } from '../ChapterList';
import { fetchServerQueue } from '../../offline/serverDownloads';
// Pas de fichier de test dédié à la popup Tachidesk : elle partage les mocks
// déjà posés ici (notamment `useDownloadQueue`, résolu au même chemin absolu
// depuis les deux fichiers) donc elle rejoint cette suite plutôt que d'en
// démarrer une nouvelle.
import { MangaDetailModal } from '../../../../pages/explore/tachidesk/components/MangaDetailModal';

interface ApiChapter {
  id: number;
  number: number;
  title: string;
  pages: unknown[];
}

interface QueryResult {
  data: ApiChapter[] | undefined;
  isLoading: boolean;
  isError: boolean;
}

interface ChapterProgress {
  number: number;
  is_read: boolean;
  last_page_read: number;
  page_count: number;
}

interface MangaProgressData {
  resume: { chapter_number: number } | null;
  read_count: number;
  total_count: number;
}

let queryResult: QueryResult = { data: undefined, isLoading: true, isError: false };
const invalidateQueriesMock = vi.fn();

// La requête de statut de la file SERVEUR (clé `serverQueueKey`, préfixe
// `suwayomi`) doit réellement invoquer sa `queryFn` (`fetchServerQueue`, mocké
// plus bas) et refléter l'issue de façon asynchrone : c'est ce qui permet de
// distinguer les deux causes d'indisponibilité du bouton « Préparer sur le
// serveur » (session anonyme vs Suwayomi injoignable). La requête des
// chapitres, elle, reste pilotée par `queryResult` comme avant — elle n'a pas
// besoin d'être réellement asynchrone pour ce que ces tests vérifient.
interface ServerQueueQueryState {
  data: unknown;
  isError: boolean;
  isLoading: boolean;
}

// Un seul mock de hook, TOUJOURS appelé de la même façon (`useState` puis
// `useEffect` inconditionnels) : `react-hooks/rules-of-hooks` interdirait
// d'appeler `useServerQueueQueryMock` seulement pour une des deux clés — il ne
// peut pas savoir que ce choix est stable d'un rendu à l'autre pour un même
// point d'appel. Le branchement se fait donc À L'INTÉRIEUR, pas autour, de
// l'appel de Hook.
function useMockedUseQuery(opts: {
  queryKey: readonly unknown[];
  queryFn: () => Promise<unknown>;
}): ServerQueueQueryState | QueryResult {
  const isServerQueue = opts.queryKey[0] === 'suwayomi';
  const [state, setState] = React.useState<ServerQueueQueryState>({
    data: undefined,
    isError: false,
    isLoading: true,
  });

  React.useEffect(() => {
    // La requête des chapitres reste pilotée par `queryResult` (voir plus
    // bas) : rien à résoudre ici pour elle.
    if (!isServerQueue) return undefined;
    let cancelled = false;
    opts
      .queryFn()
      .then((data) => {
        if (!cancelled) setState({ data, isError: false, isLoading: false });
      })
      .catch(() => {
        if (!cancelled) setState({ data: undefined, isError: true, isLoading: false });
      });
    return () => {
      cancelled = true;
    };
  }, [isServerQueue, opts]);

  return isServerQueue ? state : queryResult;
}

vi.mock('@tanstack/react-query', () => ({
  useQuery: (opts: { queryKey: readonly unknown[]; queryFn: () => Promise<unknown> }) =>
    useMockedUseQuery(opts),
  useQueryClient: () => ({ invalidateQueries: invalidateQueriesMock }),
}));

vi.mock('../../../utils/apiClient', () => ({
  apiClient: vi.fn(),
}));

// Service de la file SERVEUR : mocké localement à ce fichier (pas dans
// `src/test/setup.ts`, cf. contrainte du projet) puisque c'est le seul endroit
// qui a besoin d'en piloter la résolution/le rejet.
vi.mock('../../offline/serverDownloads', async () => {
  const actual = await vi.importActual<typeof import('../../offline/serverDownloads')>(
    '../../offline/serverDownloads',
  );
  return {
    ...actual,
    fetchServerQueue: vi.fn().mockResolvedValue({ state: 'STARTED', queue: [] }),
    enqueueOnServer: vi.fn(),
    stopServerQueue: vi.fn(),
  };
});

vi.mock('../ChapterDownloadButton', () => ({
  ChapterDownloadButton: () => <button type="button">download</button>,
}));

// Contrôle réactif de l'auth, comme le vrai store zustand : sélecteur ET
// `.getState()` doivent tous les deux fonctionner sur ce mock.
let mockIsAuthenticated = false;
vi.mock('../../../../store/authStore', () => {
  const state = () => ({ isAuthenticated: mockIsAuthenticated });
  const useAuthStore = Object.assign(
    (selector: (s: { isAuthenticated: boolean }) => unknown) => selector(state()),
    { getState: state },
  );
  return { useAuthStore };
});

// Progression de lecture : mock au niveau du hook (limite de responsabilité de
// ChapterList), fidèle à la vraie signature `(mediaId, enabled)` — quand
// `enabled` est false (visiteur anonyme), aucune donnée n'est renvoyée, comme
// le ferait la vraie query désactivée.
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
vi.mock('../../progress/progressService', () => ({
  markChaptersRead: (...args: unknown[]) => markChaptersReadMock(...args),
}));

// File de téléchargement : on mocke le MODULE et non le store, car
// `ChapterList` consomme `useDownloadQueue((s) => s.add)` — le mock doit donc
// honorer le sélecteur exactement comme le vrai store zustand.
const addToQueue = vi.fn();
vi.mock('../../offline/useDownloadQueue', () => ({
  useDownloadQueue: (selector?: (s: unknown) => unknown) => {
    const store = { add: addToQueue, items: [], state: 'idle', activeProgress: 0 };
    return selector ? selector(store) : store;
  },
  useDownloadQueueRunner: () => {},
}));

const renderList = (overrides: { mediaId?: string } = {}) =>
  render(
    <MemoryRouter>
      <ChapterList mediaId={overrides.mediaId ?? '42'} mediaTitle="One Piece" />
    </MemoryRouter>,
  );

describe('ChapterList', () => {
  beforeEach(() => {
    queryResult = { data: undefined, isLoading: true, isError: false };
    mockIsAuthenticated = false;
    mockProgressData = undefined;
    mockByChapter = new Map();
    invalidateQueriesMock.mockClear();
    markChaptersReadMock.mockClear();
  });

  it('renders a loading message', () => {
    renderList();
    expect(screen.getByText(/Chargement des chapitres/)).toBeInTheDocument();
  });

  it('renders an error message', () => {
    queryResult = { data: undefined, isLoading: false, isError: true };
    renderList();
    expect(screen.getByText(/Erreur lors du chargement/)).toBeInTheDocument();
  });

  it('renders an empty message when there are no chapters', () => {
    queryResult = { data: [], isLoading: false, isError: false };
    renderList();
    expect(screen.getByText(/Aucun chapitre disponible/)).toBeInTheDocument();
  });

  it('renders chapter rows with titles and links', () => {
    queryResult = {
      isLoading: false,
      isError: false,
      data: [
        { id: 1, number: 1, title: 'Romance Dawn', pages: [] },
        { id: 2, number: 2, title: '', pages: [] },
      ],
    };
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
    mockIsAuthenticated = true;
    mockProgressData = { resume: { chapter_number: 2 }, read_count: 1, total_count: 2 };
    mockByChapter = new Map([
      [1, { number: 1, is_read: true, last_page_read: 82, page_count: 83 }],
    ]);
    queryResult = {
      isLoading: false,
      isError: false,
      data: [
        { id: 1, number: 1, title: 'Romance Dawn', pages: [] },
        { id: 2, number: 2, title: 'Buggy the Clown', pages: [] },
      ],
    };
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
    mockIsAuthenticated = true;
    mockProgressData = { resume: null, read_count: 0, total_count: 1 };
    mockByChapter = new Map([
      [1, { number: 1, is_read: true, last_page_read: 82, page_count: 83 }],
    ]);
    queryResult = {
      isLoading: false,
      isError: false,
      data: [{ id: 1, number: 1, title: 'Romance Dawn', pages: [] }],
    };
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
    mockIsAuthenticated = false;
    // Même si des données de progression existaient quelque part, un visiteur
    // anonyme ne doit jamais les voir ni déclencher le hook en mode "enabled".
    mockProgressData = { resume: { chapter_number: 2 }, read_count: 1, total_count: 2 };
    mockByChapter = new Map([
      [1, { number: 1, is_read: true, last_page_read: 82, page_count: 83 }],
    ]);
    queryResult = {
      isLoading: false,
      isError: false,
      data: [
        { id: 1, number: 1, title: 'Romance Dawn', pages: [] },
        { id: 2, number: 2, title: 'Buggy the Clown', pages: [] },
      ],
    };
    renderList();

    expect(screen.queryByText(/Reprendre au chapitre/i)).not.toBeInTheDocument();
    expect(
      screen.queryByRole('button', { name: /marquer comme (non )?lu/i }),
    ).not.toBeInTheDocument();
  });
});

describe('ChapterList — mise en file', () => {
  beforeEach(() => {
    queryResult = {
      isLoading: false,
      isError: false,
      data: [
        { id: 1, number: 1, title: 'Romance Dawn', pages: [] },
        { id: 2, number: 2, title: 'Buggy the Clown', pages: [] },
      ],
    };
    mockIsAuthenticated = false;
    mockProgressData = undefined;
    mockByChapter = new Map();
    addToQueue.mockClear();
  });

  it('queues exactly the chapters that were ticked', async () => {
    const user = userEvent.setup();
    renderList();

    await user.click(await screen.findByRole('button', { name: /Sélectionner/ }));
    await user.click(screen.getByRole('checkbox', { name: /chapitre 1/i }));
    await user.click(screen.getByRole('button', { name: /Télécharger \(1\)/ }));

    expect(addToQueue).toHaveBeenCalledWith([
      expect.objectContaining({ mediaId: '42', chapterNumber: 1 }),
    ]);
  });
});

describe('ChapterList — préparation sur le serveur', () => {
  beforeEach(() => {
    queryResult = {
      isLoading: false,
      isError: false,
      data: [
        { id: 1, number: 1, title: 'Romance Dawn', pages: [] },
        { id: 2, number: 2, title: 'Buggy the Clown', pages: [] },
      ],
    };
    mockProgressData = undefined;
    mockByChapter = new Map();
  });

  // Deux causes d'indisponibilité distinctes — session anonyme, Suwayomi
  // injoignable — donc un test PAR cause : sans ça, l'une pourrait disparaître
  // sans que rien ne rougisse, et le message affiché serait faux.
  it('explains that an account is needed when the visitor is anonymous', async () => {
    // Suwayomi répond bien : la seule cause est l'absence de session.
    // Media composite Suwayomi (`suwayomi:<source>:<id>`) : sans cette forme,
    // le bouton n'existerait pas du tout (cf. le 3ᵉ test de ce bloc), ce
    // n'est pas ce qu'on veut isoler ici.
    vi.mocked(fetchServerQueue).mockResolvedValue({ state: 'STOPPED', queue: [] });
    mockIsAuthenticated = false;
    const user = userEvent.setup();
    renderList({ mediaId: 'suwayomi:1:42' });

    await user.click(await screen.findByRole('button', { name: /sélectionner/i }));

    const button = screen.getByRole('button', { name: /préparer sur le serveur/i });
    expect(button).toBeDisabled();
    expect(button.getAttribute('title')).toMatch(/connecte-toi/i);
  });

  it('explains that Suwayomi is unreachable when the status query fails', async () => {
    // Session valide : la seule cause est l'indisponibilité du serveur.
    vi.mocked(fetchServerQueue).mockRejectedValue(new Error('503'));
    mockIsAuthenticated = true;
    const user = userEvent.setup();
    renderList({ mediaId: 'suwayomi:1:42' });

    await user.click(await screen.findByRole('button', { name: /sélectionner/i }));

    await waitFor(() => {
      const button = screen.getByRole('button', { name: /préparer sur le serveur/i });
      expect(button.getAttribute('title')).toMatch(/injoignable/i);
    });
  });

  it('offers nothing for a media that does not come from Suwayomi', async () => {
    vi.mocked(fetchServerQueue).mockResolvedValue({ state: 'STOPPED', queue: [] });
    mockIsAuthenticated = true;
    const user = userEvent.setup();
    renderList({ mediaId: 'anilist:12345' });

    await user.click(await screen.findByRole('button', { name: /sélectionner/i }));

    expect(
      screen.queryByRole('button', { name: /préparer sur le serveur/i }),
    ).not.toBeInTheDocument();
  });
});

describe('MangaDetailModal — mise en file (id Suwayomi composite)', () => {
  beforeEach(() => {
    addToQueue.mockClear();
  });

  const renderModal = () =>
    render(
      <MangaDetailModal
        isOpen
        selectedManga={{ id: '809', title: 'One Piece', thumbnailUrl: '' }}
        mangaDetails={null}
        chapters={[
          { id: 'c1', name: 'Romance Dawn', chapterNumber: 1 },
          { id: 'c2', name: 'Buggy the Clown', chapterNumber: 2 },
        ]}
        loadingDetails={false}
        importStatus={null}
        importingChapter={null}
        onClose={vi.fn()}
        onReadChapter={vi.fn()}
        getProxiedImageUrl={(url) => url}
        // Clé composite telle que la calcule useTachideskExplorer : source
        // "1", id Suwayomi brut "809". C'est CETTE forme, et non l'id nu, que
        // le lecteur consulte comme mediaId de route (voir mediaId ci-dessous).
        progressMediaId="suwayomi:1:809"
        // Nécessaire pour l'import préalable au catalogue local (voir
        // IMPORTANT 1 du rapport final) : sans cette prop, `onConfirm` refuse
        // de mettre quoi que ce soit en file.
        selectedSource="1"
      />,
    );

  it('queues chapters under the composite suwayomi:<source>:<id> key, not the raw id', async () => {
    const user = userEvent.setup();
    renderModal();

    await user.click(await screen.findByRole('button', { name: /Sélectionner/ }));
    await user.click(screen.getByRole('checkbox', { name: /chapitre 1/i }));
    await user.click(screen.getByRole('button', { name: /Télécharger \(1\)/ }));

    // La popup importe désormais l'œuvre au catalogue local avant de mettre en
    // file (voir IMPORTANT 1) : la mise en file suit un aller-retour réseau.
    await waitFor(() => {
      expect(addToQueue).toHaveBeenCalledWith([
        expect.objectContaining({ mediaId: 'suwayomi:1:809', chapterNumber: 1 }),
      ]);
    });
  });
});
