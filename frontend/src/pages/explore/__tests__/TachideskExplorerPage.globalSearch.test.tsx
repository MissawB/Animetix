import React from 'react';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { vi, describe, it, expect, beforeEach } from 'vitest';
import TachideskExplorerPage from '../TachideskExplorerPage';
import { useAuthStore } from '../../../store/authStore';

// Suite dédiée à la recherche multi-source (Task 4), séparée de
// TachideskExplorerPage.test.tsx pour rester sous le plafond de lignes du
// repo — ce dernier le talonnait déjà (485/500) avant ces tests.

const queryClient = new QueryClient({
  defaultOptions: { queries: { retry: false } },
});

const mockNavigate = vi.fn();
vi.mock('react-router-dom', async (importOriginal) => {
  const actual = await importOriginal<typeof import('react-router-dom')>();
  return { ...actual, useNavigate: () => mockNavigate };
});

const addToQueue = vi.fn();
vi.mock('../../../features/manga-reader/offline/useDownloadQueue', () => ({
  useDownloadQueue: (selector?: (s: unknown) => unknown) => {
    const store = { add: addToQueue, items: [], state: 'idle', activeProgress: 0 };
    return selector ? selector(store) : store;
  },
  useDownloadQueueRunner: () => {},
}));

const mockSources = [
  { id: '1', name: 'MangaDex', lang: 'en' },
  { id: '2', name: 'Manganato', lang: 'en' },
];

const renderExplorer = () =>
  render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter>
        <TachideskExplorerPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );

/** Compte les appels fetch vers `/search/` pour une source donnée — sert à
 *  prouver « exactement une requête », ni zéro (case bloquée) ni deux (doublon). */
const searchCallsFor = (sourceId: string) =>
  vi.mocked(global.fetch).mock.calls.filter(([url]) => {
    const u = typeof url === 'string' ? url : (url as URL).toString();
    return u.includes('/search/') && u.includes(`source_id=${sourceId}&`);
  }).length;

// Total, toutes sources confondues : un doublon qui partirait sur l'ANCIENNE
// source (fermeture périmée sur `selectedSource` au moment du clic) ferait
// grimper ce total sans que `searchCallsFor` sur la nouvelle source ne le
// voie — c'est ce filet qui l'attrape.
const totalSearchCalls = () =>
  vi.mocked(global.fetch).mock.calls.filter(([url]) => {
    const u = typeof url === 'string' ? url : (url as URL).toString();
    return u.includes('/search/');
  }).length;

// Seule la source `resultsSourceId` rend un manga ; les autres reçoivent un
// tableau vide. Un seul bouton « Tout voir dans … » apparaît alors, ce qui
// lève toute ambiguïté de sélecteur dans les tests ci-dessous.
const mockFetchWithResultsFrom = (resultsSourceId: string) =>
  vi.fn(async (url: RequestInfo | URL) => {
    const u = typeof url === 'string' ? url : url.toString();
    if (u.includes('/sources/')) return { ok: true, json: async () => mockSources } as Response;
    if (u.includes('/search/')) {
      const matches = u.includes(`source_id=${resultsSourceId}&`);
      return {
        ok: true,
        json: async () => ({
          mangas: matches ? [{ id: 'm1', title: 'Naruto', thumbnailUrl: '' }] : [],
        }),
      } as Response;
    }
    return { ok: true, json: async () => [] } as Response;
  });

describe('TachideskExplorerPage — global search', () => {
  beforeEach(() => {
    queryClient.clear();
    vi.restoreAllMocks();
    vi.stubGlobal('fetch', vi.fn());
    addToQueue.mockClear();
    useAuthStore.setState({ isAuthenticated: false });
  });

  it('keeps the query and jumps to the right source when leaving global search', async () => {
    // `handleSeeAll` ne touche délibérément pas à `searchQuery` : c'est ce qui
    // permet à l'utilisateur de retomber sur son texte de recherche au lieu de
    // le retaper. Un `setSearchQuery('')` ajouté par symétrie casserait cette
    // promesse sans qu'aucun test ne rougisse — vérifié par mutation (voir
    // rapport de tâche).
    vi.stubGlobal('fetch', mockFetchWithResultsFrom('2'));
    const user = userEvent.setup();
    renderExplorer();

    await user.type(await screen.findByPlaceholderText(/rechercher un manga/i), 'naruto');
    await user.click(screen.getByRole('checkbox', { name: /toutes les sources/i }));
    await user.click(screen.getByRole('button', { name: /scanner/i }));

    await user.click(await screen.findByRole('button', { name: /tout voir dans/i }));

    expect(screen.getByPlaceholderText(/rechercher un manga/i)).toHaveValue('naruto');
    expect(screen.getByRole('checkbox', { name: /toutes les sources/i })).not.toBeChecked();
    // La moitié de la promesse du bouton que la conservation de la requête ne
    // prouve pas à elle seule : on doit aussi retomber sur LA source qui avait
    // les résultats, pas rester sur la source par défaut.
    expect(screen.getByLabelText(/Source Suwayomi/i)).toHaveValue('2');
  });

  it('refetches exactly once when "see all" switches to a different source', async () => {
    vi.stubGlobal('fetch', mockFetchWithResultsFrom('2'));
    const user = userEvent.setup();
    renderExplorer();

    // Source par défaut = '1' (première source chargée) ; la recherche
    // globale suivante interroge donc '1' ET '2', chacune une fois.
    await waitFor(() => expect(screen.getByLabelText(/Source Suwayomi/i)).toHaveValue('1'));
    await user.type(screen.getByPlaceholderText(/rechercher un manga/i), 'naruto');
    await user.click(screen.getByRole('checkbox', { name: /toutes les sources/i }));
    await user.click(screen.getByRole('button', { name: /scanner/i }));
    await screen.findByRole('button', { name: /tout voir dans/i });

    expect(searchCallsFor('2')).toBe(1); // seul l'éventail a interrogé '2' jusqu'ici
    const totalBefore = totalSearchCalls();

    await user.click(screen.getByRole('button', { name: /tout voir dans/i }));

    // La source change ('1' -> '2') : l'effet interne de useTachideskExplorer
    // s'en charge tout seul. Une requête de plus pour '2', jamais deux — et le
    // total (toutes sources) ne doit croître que d'une unité, pas de deux (un
    // doublon parti sur l'ancienne source '1' par fermeture périmée ne se
    // verrait pas dans `searchCallsFor('2')` seul).
    await waitFor(() => expect(searchCallsFor('2')).toBe(2));
    await waitFor(() => expect(totalSearchCalls()).toBe(totalBefore + 1));
    expect(screen.getByLabelText(/Source Suwayomi/i)).toHaveValue('2');
    await screen.findByText('Naruto');
  });

  it('refetches exactly once when "see all" targets the already-selected source', async () => {
    // La source par défaut ('1') est aussi celle qui a des résultats : aucune
    // dépendance de l'effet interne (`selectedSource`) ne change au clic, donc
    // rien ne refetch automatiquement — c'est exactement le bug relevé en
    // revue (Important 1).
    vi.stubGlobal('fetch', mockFetchWithResultsFrom('1'));
    const user = userEvent.setup();
    renderExplorer();

    await waitFor(() => expect(screen.getByLabelText(/Source Suwayomi/i)).toHaveValue('1'));
    await user.type(screen.getByPlaceholderText(/rechercher un manga/i), 'naruto');
    await user.click(screen.getByRole('checkbox', { name: /toutes les sources/i }));
    await user.click(screen.getByRole('button', { name: /scanner/i }));
    await screen.findByRole('button', { name: /tout voir dans/i });

    const before = searchCallsFor('1'); // montage (1) + éventail (1) = 2
    const totalBefore = totalSearchCalls();

    await user.click(screen.getByRole('button', { name: /tout voir dans/i }));

    await waitFor(() => expect(searchCallsFor('1')).toBe(before + 1));
    await waitFor(() => expect(totalSearchCalls()).toBe(totalBefore + 1));
    expect(screen.getByLabelText(/Source Suwayomi/i)).toHaveValue('1');
    await screen.findByText('Naruto');
  });

  it('prevents a real form submission on Enter and fires the search instead', async () => {
    // Le brief donnait un `handleSubmit` sans paramètre d'événement : passé
    // tel quel au <form onSubmit>, valider au clavier aurait rechargé la page
    // au lieu de lancer la recherche. Ce test verrouille le `preventDefault`
    // réellement ajouté (voir rapport de tâche, écart n°2).
    vi.stubGlobal('fetch', mockFetchWithResultsFrom('1'));
    const user = userEvent.setup();
    renderExplorer();

    const input = await screen.findByPlaceholderText(/rechercher un manga/i);
    await user.type(input, 'naruto');

    const form = input.closest('form');
    if (!form) throw new Error('search form not found');
    const before = searchCallsFor('1');

    const notPrevented = fireEvent.submit(form);

    // `dispatchEvent` (que `fireEvent` relaie) renvoie `false` dès qu'un
    // gestionnaire a appelé `preventDefault` — la preuve directe qu'aucune
    // navigation native n'a eu lieu.
    expect(notPrevented).toBe(false);
    await waitFor(() => expect(searchCallsFor('1')).toBe(before + 1));
  });

  it('blocks a keyboard Enter submission while sources are mid-refresh, just like the button', async () => {
    // Le <form> reste actif même quand CatalogToolbar désactive « Scanner ».
    // Sources déjà chargées une première fois (tableau non vide), puis un
    // rafraîchissement en cours (`loadingSources` de nouveau vrai, ancien
    // tableau toujours en place) : sans le même garde côté soumission, Entrée
    // contournerait la protection du bouton.
    // Objet-porteur plutôt qu'un `let` capturé : évite un souci de narrowing
    // TypeScript sur une réaffectation qui n'a lieu que dans une closure async.
    const refreshResolver: { current: ((value: Response) => void) | null } = { current: null };
    let sourcesCallCount = 0;
    vi.stubGlobal(
      'fetch',
      vi.fn(async (url: RequestInfo | URL) => {
        const u = typeof url === 'string' ? url : url.toString();
        if (u.includes('/sources/')) {
          sourcesCallCount += 1;
          if (sourcesCallCount === 1) {
            return { ok: true, json: async () => mockSources } as Response;
          }
          // Le rafraîchissement ne se résout jamais pendant ce test : on veut
          // observer l'état « en cours », pas son issue.
          return new Promise<Response>((resolve) => {
            refreshResolver.current = resolve;
          });
        }
        return { ok: true, json: async () => [] } as Response;
      }),
    );
    const user = userEvent.setup();
    renderExplorer();

    await waitFor(() => expect(screen.getByLabelText(/Source Suwayomi/i)).toHaveValue('1'));
    await user.type(screen.getByPlaceholderText(/rechercher un manga/i), 'naruto');
    await user.click(screen.getByRole('checkbox', { name: /toutes les sources/i }));

    // Déclenche un second appel à `/sources/`, qui reste pendant : le tableau
    // `sources` (non vide) n'est pas vidé entre-temps, seul `loadingSources`
    // repasse à vrai.
    await user.click(screen.getByRole('button', { name: /rafraîchir/i }));
    await waitFor(() => expect(screen.getByRole('button', { name: /scanner/i })).toBeDisabled());

    const before = totalSearchCalls();
    const form = screen.getByPlaceholderText(/rechercher un manga/i).closest('form');
    if (!form) throw new Error('search form not found');

    fireEvent.submit(form);

    // Aucune recherche globale ne doit partir tant que le rafraîchissement
    // des sources est en cours.
    expect(totalSearchCalls()).toBe(before);

    refreshResolver.current?.({ ok: true, json: async () => mockSources } as Response);
  });
});
