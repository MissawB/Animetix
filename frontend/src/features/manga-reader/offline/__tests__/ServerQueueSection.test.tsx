import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { ServerQueueSection } from '../ServerQueueSection';
import * as service from '../serverDownloads';

vi.mock('../serverDownloads', async (importOriginal) => ({
  ...(await importOriginal<typeof service>()),
  fetchServerQueue: vi.fn(),
  stopServerQueue: vi.fn(),
}));

// Fidèle au patron déjà en place dans ChapterList.test.tsx : `useAuthStore`
// mocké au niveau du hook (le composant ne consomme que `isAuthenticated`),
// piloté par une variable de module que chaque test repositionne.
let mockIsAuthenticated = false;
/** Propriétaire du serveur Suwayomi (`is_staff`). Par défaut `true` : les tests
 *  qui posent `mockIsAuthenticated = true` veulent dire « un compte qui a le
 *  droit d'arrêter la file ». Le compte ORDINAIRE a son propre test. */
let mockIsOwner = true;
vi.mock('../../../../store/authStore', () => {
  const state = () => ({
    isAuthenticated: mockIsAuthenticated,
    // `user` doit exister : le composant lit `s.user?.is_staff` pour savoir si
    // le compte peut arrêter la file PARTAGÉE du serveur.
    user: mockIsAuthenticated ? { is_staff: mockIsOwner } : null,
  });
  const useAuthStore = Object.assign(
    (selector: (s: { isAuthenticated: boolean; user: { is_staff: boolean } | null }) => unknown) =>
      selector(state()),
    { getState: state },
  );
  return { useAuthStore };
});

const renderSection = () => {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <ServerQueueSection />
    </QueryClientProvider>,
  );
};

const ITEM = {
  position: 0,
  progress: 0.25,
  state: 'DOWNLOADING' as const,
  tries: 0,
  chapter: { id: 20, name: 'Chapitre 20', chapterNumber: 20 },
  manga: { id: 50, title: 'Naruto' },
};

describe('ServerQueueSection', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockIsAuthenticated = false;
    mockIsOwner = true;
  });

  it('lists what the server is downloading', async () => {
    vi.mocked(service.fetchServerQueue).mockResolvedValue({ state: 'STARTED', queue: [ITEM] });
    renderSection();

    expect(await screen.findByText(/Naruto/)).toBeInTheDocument();
    expect(screen.getByText(/Chapitre 20/)).toBeInTheDocument();
    expect(screen.getByText(/25\s?%/)).toBeInTheDocument();
  });

  // Un intervalle qui tourne indéfiniment sur une page ouverte est un défaut.
  // Testé par le COMPORTEMENT — le nombre d'appels réseau — et non par un
  // attribut exposé pour la circonstance : un `refetchInterval` laissé à une
  // constante passerait un test qui ne regarderait que le rendu.
  it('stops polling once the queue is empty', async () => {
    vi.useFakeTimers();
    vi.mocked(service.fetchServerQueue).mockResolvedValue({ state: 'STOPPED', queue: [] });
    renderSection();

    await vi.advanceTimersByTimeAsync(30_000);

    expect(service.fetchServerQueue).toHaveBeenCalledTimes(1);
    vi.useRealTimers();
  });

  // Ronde de correction 1 — mesuré en réel : `stopDownloader` laisse la file
  // PLEINE (`state: STOPPED, queue: [...]` inchangée). Un `refetchInterval`
  // indexé sur `queue.length` continuerait donc de sonder pour toujours dès
  // qu'un « Arrêter » a été cliqué une fois — exactement le scénario mesuré,
  // et distinct du test ci-dessus (file vide) qui ne l'aurait jamais révélé.
  it('stops polling when the downloader is stopped, even with items still queued', async () => {
    vi.useFakeTimers();
    vi.mocked(service.fetchServerQueue).mockResolvedValue({ state: 'STOPPED', queue: [ITEM] });
    renderSection();

    await vi.advanceTimersByTimeAsync(30_000);

    expect(service.fetchServerQueue).toHaveBeenCalledTimes(1);
    vi.useRealTimers();
  });

  it('keeps polling while the queue still has work', async () => {
    vi.useFakeTimers();
    vi.mocked(service.fetchServerQueue).mockResolvedValue({ state: 'STARTED', queue: [ITEM] });
    renderSection();

    await vi.advanceTimersByTimeAsync(10_000);

    expect(vi.mocked(service.fetchServerQueue).mock.calls.length).toBeGreaterThan(1);
    vi.useRealTimers();
  });

  it('shows an error state when Suwayomi is unreachable', async () => {
    vi.mocked(service.fetchServerQueue).mockRejectedValue(new Error('503'));
    renderSection();

    expect(await screen.findByText(/injoignable/i)).toBeInTheDocument();
  });

  // Ronde de correction finale — le cas que le test ci-dessus NE couvrait PAS :
  // il ne teste que l'échec INITIAL (`data === undefined`), le seul qui
  // s'arrêtait déjà. React Query CONSERVE `state.data` sur erreur, donc un
  // `STARTED` obtenu avant la panne faisait sonder indéfiniment une route qui
  // rend 503 — 12 requêtes ET 12 événements Sentry par minute et par onglet.
  it('stops polling when Suwayomi falls over mid-run, after a successful STARTED', async () => {
    vi.useFakeTimers();
    vi.mocked(service.fetchServerQueue)
      .mockResolvedValueOnce({ state: 'STARTED', queue: [ITEM] })
      .mockRejectedValue(new Error('503'));
    renderSection();

    // Laisse le premier succès s'installer, puis le premier poll échouer.
    await vi.advanceTimersByTimeAsync(12_000);
    const callsAtFailure = vi.mocked(service.fetchServerQueue).mock.calls.length;
    // Sans ce plancher, une régression qui arrêterait le sondage DÈS le
    // premier succès (intervalle toujours désactivé) laisserait `1 === 1`
    // à la comparaison finale et ce test resterait vert sans avoir prouvé
    // qu'un poll a bien eu lieu après le premier succès.
    expect(callsAtFailure).toBeGreaterThan(1);

    // Une minute entière de plus : plus AUCUN appel ne doit partir.
    await vi.advanceTimersByTimeAsync(60_000);

    expect(vi.mocked(service.fetchServerQueue).mock.calls.length).toBe(callsAtFailure);
    vi.useRealTimers();
  });

  // La page s'intitule « Manga Hors-ligne » : sans cette phrase, elle affirme
  // le contraire de ce que la file serveur fait réellement.
  it('says out loud that these downloads are not readable offline', async () => {
    vi.mocked(service.fetchServerQueue).mockResolvedValue({ state: 'STARTED', queue: [ITEM] });
    renderSection();

    expect(await screen.findByText(/pas disponibles hors connexion/i)).toBeInTheDocument();
    expect(screen.getByText(/disque de Suwayomi/i)).toBeInTheDocument();
  });

  // Corollaire : un élément fini ne doit pas porter un libellé qui promette
  // une lecture hors ligne (« Terminé »).
  it('labels a finished item as ready on the server, not simply done', async () => {
    vi.mocked(service.fetchServerQueue).mockResolvedValue({
      state: 'STARTED',
      queue: [{ ...ITEM, state: 'FINISHED' as const, progress: 1 }],
    });
    renderSection();

    expect(await screen.findByText(/prêt sur le serveur/i)).toBeInTheDocument();
    expect(screen.queryByText(/^Terminé$/)).not.toBeInTheDocument();
  });

  // Un utilisateur qui revient sur la page après un « Arrêter » ne doit pas
  // croire que le téléchargement continue juste parce que des lignes restent
  // affichées : la file pleine + arrêtée doit le dire explicitement.
  it('explains that the downloader is stopped when items remain queued', async () => {
    vi.mocked(service.fetchServerQueue).mockResolvedValue({ state: 'STOPPED', queue: [ITEM] });
    renderSection();

    expect(await screen.findByText(/Naruto/)).toBeInTheDocument();
    expect(screen.getByText(/téléchargeur est arrêté/i)).toBeInTheDocument();
  });

  it('says nothing about a stopped downloader while it is actually running', async () => {
    vi.mocked(service.fetchServerQueue).mockResolvedValue({ state: 'STARTED', queue: [ITEM] });
    renderSection();

    expect(await screen.findByText(/Naruto/)).toBeInTheDocument();
    expect(screen.queryByText(/téléchargeur est arrêté/i)).not.toBeInTheDocument();
  });

  describe('le bouton Arrêter', () => {
    it('is active for a signed-in visitor while the queue runs', async () => {
      mockIsAuthenticated = true;
      vi.mocked(service.fetchServerQueue).mockResolvedValue({ state: 'STARTED', queue: [ITEM] });
      renderSection();

      expect(await screen.findByRole('button', { name: /arrêter/i })).toBeEnabled();
    });

    it('is disabled with an explanatory title for an anonymous visitor', async () => {
      mockIsAuthenticated = false;
      vi.mocked(service.fetchServerQueue).mockResolvedValue({ state: 'STARTED', queue: [ITEM] });
      renderSection();

      const button = await screen.findByRole('button', { name: /arrêter/i });
      expect(button).toBeDisabled();
      expect(button).toHaveAttribute('title', expect.stringMatching(/connecte-toi/i));
    });

    it('is disabled with a DIFFERENT title for an ordinary account', async () => {
      // La file du serveur est PARTAGÉE : Suwayomi est mono-utilisateur, donc
      // l'arrêter arrête celui de tout le monde. « Connecte-toi » n'aiderait
      // pas quelqu'un qui est DÉJÀ connecté — d'où un message distinct, et non
      // une simple réutilisation du cas anonyme.
      mockIsAuthenticated = true;
      mockIsOwner = false;
      vi.mocked(service.fetchServerQueue).mockResolvedValue({ state: 'STARTED', queue: [ITEM] });
      renderSection();

      const button = await screen.findByRole('button', { name: /arrêter/i });
      expect(button).toBeDisabled();
      expect(button).toHaveAttribute('title', expect.stringMatching(/administrateur/i));
      expect(button.getAttribute('title')).not.toMatch(/connecte-toi/i);
    });

    it('is absent once the downloader is stopped', async () => {
      mockIsAuthenticated = true;
      vi.mocked(service.fetchServerQueue).mockResolvedValue({ state: 'STOPPED', queue: [ITEM] });
      renderSection();

      await screen.findByText(/Naruto/);
      expect(screen.queryByRole('button', { name: /arrêter/i })).not.toBeInTheDocument();
    });
  });

  it('makes a failed stop attempt visible instead of silently re-enabling the button', async () => {
    mockIsAuthenticated = true;
    vi.mocked(service.fetchServerQueue).mockResolvedValue({ state: 'STARTED', queue: [ITEM] });
    vi.mocked(service.stopServerQueue).mockRejectedValue(new Error('503'));
    const user = userEvent.setup();
    renderSection();

    await user.click(await screen.findByRole('button', { name: /arrêter/i }));

    expect(await screen.findByText(/impossible d'arrêter/i)).toBeInTheDocument();
  });
});
