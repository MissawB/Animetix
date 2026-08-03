import React from 'react';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { ChapterList } from '../ChapterList';
import { fetchServerQueue, enqueueOnServer } from '../../offline/serverDownloads';
// Pas de fichier dédié à la popup : elle partage les mocks déjà posés ici
// (même chemin absolu résolu pour `useDownloadQueue` etc.).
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

// La clé `serverQueueKey` invoque réellement `queryFn` (`fetchServerQueue`,
// mocké plus bas) et reflète l'issue en asynchrone, pour distinguer les deux
// causes d'indisponibilité ; les chapitres restent pilotés par `queryResult`.
interface ServerQueueQueryState {
  data: unknown;
  isError: boolean;
  isLoading: boolean;
}

// `useState`/`useEffect` TOUJOURS appelés (rules-of-hooks ne peut pas savoir
// que le branchement est stable par point d'appel). Régression (ronde 1) :
// dépendre de `opts` (recréé à chaque rendu) rebouclait l'effet — 3802 appels
// / 3803 rendus en 300 ms mesurés. On dépend de `queryFn` (extrait) et
// `enabled`, jamais de `opts`.
function useMockedUseQuery(opts: {
  queryKey: readonly unknown[];
  queryFn: () => Promise<unknown>;
  enabled?: boolean;
}): ServerQueueQueryState | QueryResult {
  const { queryFn } = opts;
  const isServerQueue = opts.queryKey[0] === 'suwayomi';
  const enabled = opts.enabled !== false;
  const [state, setState] = React.useState<ServerQueueQueryState>({
    data: undefined,
    isError: false,
    isLoading: true,
  });

  React.useEffect(() => {
    // Chapitres : rien à résoudre (piloté par `queryResult`). `enabled:false`
    // (non-Suwayomi, popup fermée) ne doit RIEN appeler.
    if (!isServerQueue || !enabled) return undefined;
    let cancelled = false;
    queryFn()
      .then((data) => {
        if (!cancelled) setState({ data, isError: false, isLoading: false });
      })
      .catch(() => {
        if (!cancelled) setState({ data: undefined, isError: true, isLoading: false });
      });
    return () => {
      cancelled = true;
    };
  }, [isServerQueue, enabled, queryFn]);

  return isServerQueue ? state : queryResult;
}

vi.mock('@tanstack/react-query', () => ({
  useQuery: useMockedUseQuery,
  useQueryClient: () => ({ invalidateQueries: invalidateQueriesMock }),
}));

vi.mock('../../../utils/apiClient', () => ({
  apiClient: vi.fn(),
}));

// Mocké localement (pas `src/test/setup.ts`, cf. contrainte du projet) : seul
// ce fichier a besoin de piloter la résolution/le rejet.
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
vi.mock('../../progress/progressService', () => ({
  markChaptersRead: (...args: unknown[]) => markChaptersReadMock(...args),
}));

// Mocke le MODULE, pas le store : `ChapterList` consomme
// `useDownloadQueue((s) => s.add)`, le mock doit honorer le sélecteur.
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
    vi.mocked(fetchServerQueue).mockClear();
    vi.mocked(enqueueOnServer).mockClear();
  });

  // Une cause par test : sans ça, l'une pourrait disparaître sans rougir. Un
  // chapitre est coché AVANT lecture du bouton, sinon `ordered.length === 0`
  // masquerait `disabled: serverDisabled` — vérifié par mutation (retrait de
  // la prop dans ChapterList.tsx => rouge, revert).
  it('explains that an account is needed when the visitor is anonymous', async () => {
    // Suwayomi répond bien : la seule cause est l'absence de session.
    vi.mocked(fetchServerQueue).mockResolvedValue({ state: 'STOPPED', queue: [] });
    mockIsAuthenticated = false;
    const user = userEvent.setup();
    renderList({ mediaId: 'suwayomi:1:42' });

    await user.click(await screen.findByRole('button', { name: /sélectionner/i }));
    await user.click(screen.getByRole('checkbox', { name: /chapitre 1/i }));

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
    await user.click(screen.getByRole('checkbox', { name: /chapitre 1/i }));

    await waitFor(() => {
      const button = screen.getByRole('button', { name: /préparer sur le serveur/i });
      expect(button).toBeDisabled();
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
    mockIsAuthenticated = true;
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

  it('offers nothing, and queries no status, for a media that does not come from Suwayomi', async () => {
    vi.mocked(fetchServerQueue).mockResolvedValue({ state: 'STOPPED', queue: [] });
    mockIsAuthenticated = true;
    const user = userEvent.setup();
    renderList({ mediaId: 'anilist:12345' });

    await user.click(await screen.findByRole('button', { name: /sélectionner/i }));

    expect(
      screen.queryByRole('button', { name: /préparer sur le serveur/i }),
    ).not.toBeInTheDocument();
    // enabled:canUseServer (Important 3) : aucune requête pour non-Suwayomi.
    await new Promise((resolve) => setTimeout(resolve, 0));
    expect(fetchServerQueue).not.toHaveBeenCalled();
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
        // Composite calculé par useTachideskExplorer (source "1", id Suwayomi
        // brut "809") : c'est cette forme que le lecteur consulte en route.
        progressMediaId="suwayomi:1:809"
        // Requis pour l'import préalable au catalogue : sans cette prop,
        // `onConfirm` refuse de mettre quoi que ce soit en file.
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

describe('MangaDetailModal — préparation sur le serveur', () => {
  beforeEach(() => {
    vi.mocked(fetchServerQueue).mockClear();
    vi.mocked(enqueueOnServer).mockClear();
  });

  const renderModal = (overrides: {
    onToggleChapterRead?: (chapterNumber: number, next: boolean) => void;
  }) =>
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
        progressMediaId="suwayomi:1:809"
        selectedSource="1"
        onToggleChapterRead={overrides.onToggleChapterRead}
      />,
    );

  // Pas de mock `useAuthStore` ici : le signal anonyme de la popup est
  // l'absence de `onToggleChapterRead` (`progressTrackingEnabled`). C'était
  // l'écart le plus risqué de la Task 4, jamais couvert sur ce montage.
  it('explains that an account is needed when onToggleChapterRead is absent (anonymous proxy)', async () => {
    vi.mocked(fetchServerQueue).mockResolvedValue({ state: 'STOPPED', queue: [] });
    const user = userEvent.setup();
    renderModal({});

    await user.click(await screen.findByRole('button', { name: /Sélectionner/ }));
    await user.click(screen.getByRole('checkbox', { name: /chapitre 1/i }));

    const button = screen.getByRole('button', { name: /préparer sur le serveur/i });
    expect(button).toBeDisabled();
    expect(button.getAttribute('title')).toMatch(/connecte-toi/i);
  });
});
