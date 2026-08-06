// La file de téléchargement (Task 2) s'appuie sur idb-keyval, qui a besoin
// d'un vrai IndexedDB : jsdom n'en fournit pas, d'où ce polyfill (même
// pattern que useDownloadQueue.test.ts / downloadQueue.test.ts).
import 'fake-indexeddb/auto';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { OfflineMangaPage } from '../OfflineMangaPage';
import * as lib from '../../../features/manga-reader/offline/offlineLibrary';
import { useDownloadQueue } from '../../../features/manga-reader/offline/useDownloadQueue';
import { clearQueue, enqueue } from '../../../features/manga-reader/offline/downloadQueue';
import * as serverDownloads from '../../../features/manga-reader/offline/serverDownloads';
import { vi, describe, it, expect, beforeEach } from 'vitest';

// Capturé AVANT tout `setState` de test : le store est un singleton de module,
// partagé par tous les describes de ce fichier. Neutraliser `refresh` dans un
// `beforeEach` (nécessaire pour isoler les tests d'état ci-dessous de l'IndexedDB
// réelle) écraserait sinon la vraie implémentation pour de bon — cette
// référence permet de la restaurer là où le montage réel est testé.
const realRefresh = useDownloadQueue.getState().refresh;

// Mock useNavigate
const mockNavigate = vi.fn();
vi.mock('react-router-dom', async (importOriginal) => {
  const actual = await importOriginal<typeof import('react-router-dom')>();
  return {
    ...actual,
    useNavigate: () => mockNavigate,
  };
});

// `ServerQueueSection` (Task 5) est désormais montée sur cette page et
// interroge `fetchServerQueue` au montage. Sans ce mock, le fetch global de
// setup.ts renvoie `[]` (un tableau, pas un `ServerQueueStatus`) : lire
// `.queue.length` dessus explose. Ce fichier ne teste pas la file serveur
// (voir ServerQueueSection.test.tsx) — un état STOPPED/vide neutre suffit.
vi.mock('../../../features/manga-reader/offline/serverDownloads', async (importOriginal) => ({
  ...(await importOriginal<typeof serverDownloads>()),
  fetchServerQueue: vi.fn(async () => ({ state: 'STOPPED' as const, queue: [] })),
  stopServerQueue: vi.fn(),
}));

// `ServerQueueSection` utilise `useQuery`/`useMutation` : il lui faut un
// `QueryClientProvider` en ancêtre, que la page ne fournissait pas avant son
// intégration (elle est normalement montée plus haut, dans AppRouter/Layout).
const renderPage = () => {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <OfflineMangaPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
};

describe('OfflineMangaPage', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    mockNavigate.mockClear();

    // Mock navigator.storage.estimate
    if (global.navigator) {
      Object.defineProperty(global.navigator, 'storage', {
        value: {
          estimate: vi.fn().mockResolvedValue({ usage: 2048, quota: 10000 }),
        },
        configurable: true,
      });
    }
  });

  it('renders loading state initially and then empty state if no downloads exist', async () => {
    vi.spyOn(lib, 'listDownloads').mockResolvedValue([]);

    renderPage();

    // Shows loading indicator first
    expect(screen.getByText(/Initialisation du système.../i)).toBeInTheDocument();

    // Waits for the data load and renders the empty state
    await waitFor(() => {
      expect(screen.queryByText(/Initialisation du système.../i)).not.toBeInTheDocument();
      expect(screen.getByText('Aucun chapitre téléchargé')).toBeInTheDocument();
      expect(screen.getByText('Parcourir les mangas')).toBeInTheDocument();
    });
  });

  it('renders downloaded chapters when they are present', async () => {
    const mockChapters: lib.DownloadedChapter[] = [
      {
        mediaId: 'manga-1',
        mediaTitle: 'Chainsaw Man',
        chapterNumber: 15,
        chapterTitle: 'Ch 15 Title',
        pageCount: 19,
        pageKeys: ['img:manga-1:15:1', 'img:manga-1:15:2'],
        downloadedAt: Date.now() - 3600000, // 1 hour ago
        totalBytes: 5242880, // 5 MB
      },
    ];

    vi.spyOn(lib, 'listDownloads').mockResolvedValue(mockChapters);

    renderPage();

    await waitFor(() => {
      expect(screen.getByText('Chainsaw Man')).toBeInTheDocument();
      expect(screen.getByText(/Chapter 15/i)).toBeInTheDocument();
      expect(screen.getByText(/: Ch 15 Title/i)).toBeInTheDocument();
      expect(screen.getByText('Lire')).toBeInTheDocument();
      expect(screen.getByText('Supprimer')).toBeInTheDocument();
    });
  });

  it('navigates to the reader page when read button is clicked', async () => {
    const mockChapters: lib.DownloadedChapter[] = [
      {
        mediaId: 'manga-1',
        mediaTitle: 'Chainsaw Man',
        chapterNumber: 15,
        chapterTitle: 'Ch 15 Title',
        pageCount: 19,
        pageKeys: ['img:manga-1:15:1'],
        downloadedAt: Date.now(),
        totalBytes: 1024,
      },
    ];

    vi.spyOn(lib, 'listDownloads').mockResolvedValue(mockChapters);

    renderPage();

    await waitFor(() => {
      const readBtn = screen.getByText('Lire');
      fireEvent.click(readBtn);
      expect(mockNavigate).toHaveBeenCalledWith('/media/manga/manga-1/15/');
    });
  });

  it('deletes a chapter and refreshes list when delete button is clicked', async () => {
    const mockChapters: lib.DownloadedChapter[] = [
      {
        mediaId: 'manga-1',
        mediaTitle: 'Chainsaw Man',
        chapterNumber: 15,
        chapterTitle: 'Ch 15 Title',
        pageCount: 19,
        pageKeys: ['img:manga-1:15:1'],
        downloadedAt: Date.now(),
        totalBytes: 1024,
      },
    ];

    vi.spyOn(lib, 'listDownloads')
      .mockResolvedValueOnce(mockChapters) // first load
      .mockResolvedValueOnce([]); // second load after deletion

    const deleteSpy = vi.spyOn(lib, 'deleteChapter').mockResolvedValue();

    renderPage();

    await waitFor(() => {
      expect(screen.getByText('Chainsaw Man')).toBeInTheDocument();
    });

    const deleteBtn = screen.getByText('Supprimer');
    fireEvent.click(deleteBtn);

    expect(deleteSpy).toHaveBeenCalledWith('manga-1', 15);

    await waitFor(() => {
      expect(screen.queryByText('Chainsaw Man')).not.toBeInTheDocument();
      expect(screen.getByText('Aucun chapitre téléchargé')).toBeInTheDocument();
    });
  });

  it('deletes all chapters when clear all button is clicked and confirmed', async () => {
    const mockChapters: lib.DownloadedChapter[] = [
      {
        mediaId: 'manga-1',
        mediaTitle: 'Manga 1',
        chapterNumber: 1,
        chapterTitle: '',
        pageCount: 10,
        pageKeys: [],
        downloadedAt: Date.now(),
        totalBytes: 1000,
      },
      {
        mediaId: 'manga-2',
        mediaTitle: 'Manga 2',
        chapterNumber: 2,
        chapterTitle: '',
        pageCount: 10,
        pageKeys: [],
        downloadedAt: Date.now(),
        totalBytes: 2000,
      },
    ];

    vi.spyOn(lib, 'listDownloads').mockResolvedValueOnce(mockChapters).mockResolvedValueOnce([]);

    const deleteSpy = vi.spyOn(lib, 'deleteChapter').mockResolvedValue();
    const confirmSpy = vi.spyOn(window, 'confirm').mockReturnValue(true);

    renderPage();

    await waitFor(() => {
      expect(screen.getByText('Manga 1')).toBeInTheDocument();
    });

    const clearAllBtn = screen.getByText('Tout supprimer');
    fireEvent.click(clearAllBtn);

    expect(confirmSpy).toHaveBeenCalled();

    await waitFor(() => {
      expect(deleteSpy).toHaveBeenCalledWith('manga-1', 1);
      expect(deleteSpy).toHaveBeenCalledWith('manga-2', 2);
      expect(screen.queryByText('Manga 1')).not.toBeInTheDocument();
      expect(screen.getByText('Aucun chapitre téléchargé')).toBeInTheDocument();
    });
  });
});

// File de téléchargement : chapitres en attente, échecs, et blocage quota.
// `listDownloads` est neutralisé (liste des téléchargés déjà couverte plus
// haut) pour isoler ce qui concerne uniquement la file.
const queueItem = (chapterNumber: number, status: 'pending' | 'active' | 'failed') => ({
  mediaId: 'm1',
  mediaTitle: 'One Piece',
  chapterNumber,
  chapterTitle: `Chapitre ${chapterNumber}`,
  status,
  attempts: status === 'failed' ? 1 : 0,
  failedReason: status === 'failed' ? 'source injoignable' : undefined,
  queuedAt: 0,
});

describe('OfflineMangaPage — file', () => {
  beforeEach(() => {
    vi.spyOn(lib, 'listDownloads').mockResolvedValue([]);
    // `refresh()` relit la file depuis IndexedDB au montage (voir l'effet de
    // la page) : sans le neutraliser ici, il écraserait de façon asynchrone
    // l'état posé ci-dessous par `setState`, qui lui ne touche pas le disque.
    useDownloadQueue.setState({
      items: [],
      state: 'idle',
      activeProgress: 0,
      refresh: vi.fn(async () => undefined),
    });
  });

  it('shows nothing about the queue when it is empty', async () => {
    renderPage();
    expect(screen.queryByText(/En attente/i)).toBeNull();
  });

  // Verrou du MONTAGE de `<ServerQueueSection/>` : sans ce test, supprimer la
  // ligne dans `OfflineMangaPage.tsx` laissait toute la suite verte, alors que
  // c'est la seule page où l'on peut voir ce que le serveur prépare. Le contenu
  // de la section est testé chez elle (ServerQueueSection.test.tsx) ; ici on ne
  // prouve QUE sa présence, plus sa phrase de cadrage — parce que c'est cette
  // page-là, intitulée « Manga Hors-ligne », qui affirmerait le contraire de la
  // vérité si elle disparaissait.
  it('mounts the server queue section, with its not-offline warning', async () => {
    renderPage();

    // En-tête ciblé par son compteur : « Rien à télécharger sur le serveur. »,
    // le message de file vide de la même section, contient lui aussi « sur le
    // serveur » et rendrait un `findByText` large ambigu.
    expect(await screen.findByText(/Sur le serveur \(0\)/i)).toBeInTheDocument();
    expect(screen.getByText(/pas disponibles hors connexion/i)).toBeInTheDocument();
  });

  it('lists what is waiting and what failed, separately', async () => {
    useDownloadQueue.setState({
      items: [queueItem(1, 'active'), queueItem(2, 'pending'), queueItem(3, 'failed')],
      state: 'running',
    });
    renderPage();

    expect(await screen.findByText(/En attente \(2\)/i)).toBeInTheDocument();
    expect(screen.getByText(/Échecs \(1\)/i)).toBeInTheDocument();
    expect(screen.getByText(/source injoignable/i)).toBeInTheDocument();
  });

  it('explains what to do when the quota stopped the queue', async () => {
    // Un état d'erreur doit dire comment en sortir, pas seulement ce qui s'est
    // passé : c'est l'utilisateur qui doit libérer de la place.
    useDownloadQueue.setState({ items: [queueItem(1, 'pending')], state: 'paused-quota' });
    renderPage();

    expect(await screen.findByText(/Stockage plein/i)).toBeInTheDocument();
    expect(screen.getByText(/Libère de la place/i)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Reprendre/i })).toBeInTheDocument();
  });

  it('leaves the pause control out of reach while the quota blocks the queue', async () => {
    useDownloadQueue.setState({ items: [queueItem(1, 'pending')], state: 'paused-quota' });
    renderPage();

    // Le bandeau porte la reprise ; ce bouton ne doit pas pouvoir la contourner
    // en basculant vers un `paused` qui masquerait le message.
    expect(await screen.findByRole('button', { name: /Suspendre/ })).toBeDisabled();
    expect(screen.getByText(/Stockage plein/i)).toBeInTheDocument();
  });

  it('reloads Téléchargés as soon as an item leaves En attente, without a remount', async () => {
    // `loadData` ne tourne qu'au montage, alors que la file vient du store
    // vivant : rester sur la page pendant qu'elle se vide faisait disparaître
    // le chapitre de « En attente » sans jamais apparaître nulle part — la
    // lecture même de « retiré en silence » que la spec interdit.
    const listDownloadsSpy = vi
      .spyOn(lib, 'listDownloads')
      .mockResolvedValueOnce([]) // chargement initial : rien encore de téléchargé
      .mockResolvedValueOnce([
        {
          mediaId: 'm1',
          mediaTitle: 'One Piece',
          chapterNumber: 1,
          chapterTitle: 'Chapitre 1',
          pageCount: 5,
          pageKeys: [],
          downloadedAt: Date.now(),
          totalBytes: 1000,
        },
      ]); // rechargé une fois l'item sorti de la file
    // Le spy est un singleton de module partagé par tout ce fichier de test :
    // ne pas repartir d'un compteur à zéro ferait accuser à tort des appels
    // accumulés par les tests précédents.
    const callsBefore = listDownloadsSpy.mock.calls.length;

    useDownloadQueue.setState({ items: [queueItem(1, 'active')], state: 'running' });
    renderPage();

    expect(await screen.findByText(/En attente \(1\)/i)).toBeInTheDocument();
    expect(screen.queryByText('One Piece')).not.toBeInTheDocument();

    // Le chapitre quitte la file (pas de statut « terminé » : il disparaît
    // simplement des items) — exactement ce qui arrive quand l'exécutant
    // termine un téléchargement pendant que l'utilisateur reste sur la page.
    useDownloadQueue.setState({ items: [], state: 'idle' });

    await waitFor(() => {
      expect(listDownloadsSpy.mock.calls.length - callsBefore).toBe(2);
      expect(screen.getByText('One Piece')).toBeInTheDocument();
    });
    expect(screen.queryByText(/En attente/i)).toBeNull();
  });
});

// Isolé du describe ci-dessus : `refresh` y est neutralisé pour tous les
// tests, ce qui masque le seul comportement vérifié ici — que la page relit
// bien la file persistée à son montage, sans aucune injection de store.
describe('OfflineMangaPage — file (lecture réelle au montage)', () => {
  beforeEach(async () => {
    vi.spyOn(lib, 'listDownloads').mockResolvedValue([]);
    await clearQueue();
    // `refresh` restauré : c'est justement lui qu'on veut voir agir.
    useDownloadQueue.setState({
      items: [],
      state: 'idle',
      activeProgress: 0,
      refresh: realRefresh,
    });
  });

  it('reads the persisted queue on mount, with no store injection', async () => {
    await enqueue([
      { mediaId: 'm1', mediaTitle: 'One Piece', chapterNumber: 7, chapterTitle: 'Chapitre 7' },
    ]);

    renderPage();

    expect(await screen.findByText(/En attente \(1\)/i)).toBeInTheDocument();
    expect(screen.getByText(/One Piece/)).toBeInTheDocument();
  });
});
