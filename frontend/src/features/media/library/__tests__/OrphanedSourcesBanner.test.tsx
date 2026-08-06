import { render, screen, act } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { OrphanedSourcesBanner } from '../OrphanedSourcesBanner';
import { fetchOrphans } from '../libraryMigrationService';

vi.mock('../libraryMigrationService', () => ({ fetchOrphans: vi.fn() }));

// `vi.waitFor(() => expect(fetchOrphans).toHaveBeenCalled())` est vrai dès le
// premier essai SYNCHRONE (l'effet appelle `fetchOrphans()` pendant le
// montage, avant même que sa promesse ne se résolve) : une assertion posée
// juste après s'exécute donc AVANT que `.then()` n'ait mis à jour l'état — un
// test « reste vide » passerait alors pour la mauvaise raison (l'état de
// départ est déjà vide), sans jamais avoir vérifié ce qui se passe une fois
// la promesse résolue. Repéré par mutation : retirer la condition sur
// `status` dans le composant NE faisait PAS rougir ce test tant qu'il
// utilisait ce seul `vi.waitFor`. On attend explicitement la promesse RENDUE
// par l'appel du composant (capturée via `mock.results`), enveloppée dans
// `act()` pour que React ait fini d'appliquer `setOrphans` avant l'assertion.
const flushFetch = () => act(() => vi.mocked(fetchOrphans).mock.results[0]!.value);

// Le bandeau lit désormais `useAuthStore` lui-même (I2, revue) : mock
// contrôlable identique à celui de `LibraryBackupPanel.test.tsx`, réinitialisé
// par défaut à « authentifié, résolu » pour ne pas affecter les trois tests
// ci-dessous — aucun d'eux ne porte sur la garde d'auth elle-même, seulement
// sur ce que fait le bandeau une fois `fetchOrphans` retourné.
let mockIsAuthenticated = true;
let mockIsAuthLoading = false;
vi.mock('../../../../store/authStore', () => {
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

describe('OrphanedSourcesBanner', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockIsAuthenticated = true;
    mockIsAuthLoading = false;
  });

  it('names the works whose source is gone', async () => {
    vi.mocked(fetchOrphans).mockResolvedValue({
      status: 'ok',
      orphans: [{ external_id: 'suwayomi:999:70', title: 'Berserk', source_id: '999' }],
    });

    render(<OrphanedSourcesBanner />);

    expect(await screen.findByText(/Berserk/)).toBeInTheDocument();
  });

  it('stays silent when the state could not be verified, even with a non-empty payload', async () => {
    /* Suwayomi éteint : afficher une alarme répondrait à une question que
       l'utilisateur n'a pas posée, sur une page qui fonctionne très bien
       sans lui. Le silence est le comportement voulu, pas un oubli.
       `orphans` est délibérément NON VIDE ici : un payload `unknown` avec un
       tableau vide ne prouverait rien — un composant qui ignorerait `status`
       et affichait `report.orphans` sans condition resterait vert, puisqu'il
       n'y aurait rien à afficher de toute façon. C'est précisément la
       distinction que le backend a été durci deux fois pour préserver. */
    vi.mocked(fetchOrphans).mockResolvedValue({
      status: 'unknown',
      orphans: [{ external_id: 'suwayomi:999:70', title: 'Berserk', source_id: '999' }],
    });

    const { container } = render(<OrphanedSourcesBanner />);
    await flushFetch();

    expect(container).toBeEmptyDOMElement();
    expect(screen.queryByText(/Berserk/)).not.toBeInTheDocument();
  });

  it('stays silent when nothing is orphaned', async () => {
    vi.mocked(fetchOrphans).mockResolvedValue({ status: 'ok', orphans: [] });

    const { container } = render(<OrphanedSourcesBanner />);
    await flushFetch();

    expect(container).toBeEmptyDOMElement();
  });

  // `/library/orphans/` est `IsAuthenticated` côté backend, et cette requête
  // part AUTOMATIQUEMENT au montage (contrairement à celles de
  // `LibraryBackupPanel`, qui n'partent que sur clic) : sans garde, un
  // visiteur anonyme confirmé déclenche un 401 garanti à chaque chargement de
  // la page Bibliothèque. `skipToast` (côté service) supprime le bruit du
  // toast, pas la requête — ce test prouve que la requête elle-même n'est
  // jamais tirée.
  it('never calls the route for a visitor known to be anonymous', async () => {
    mockIsAuthenticated = false;
    mockIsAuthLoading = false;
    vi.mocked(fetchOrphans).mockResolvedValue({
      status: 'ok',
      orphans: [{ external_id: 'suwayomi:999:70', title: 'Berserk', source_id: '999' }],
    });

    render(<OrphanedSourcesBanner />);

    // Rien à attendre en asynchrone : si l'effet devait fetcher, il l'aurait
    // fait de façon synchrone au montage, comme les trois tests ci-dessus le
    // démontrent.
    expect(fetchOrphans).not.toHaveBeenCalled();
  });

  // Le store démarre à `{ isAuthenticated: false, isLoading: true }` ; Firebase
  // tranche en asynchrone. Une garde sur `isAuthenticated` seul fetcherait
  // pendant cette fenêtre (lue comme "anonyme") puis re-fetcherait une fois
  // l'auth résolue — ou pire, ne fetcherait jamais si la résolution la lit
  // comme "anonyme" à tort. Ce test tient les deux temps du store séparés,
  // comme MangaLibraryPage le fait déjà pour le bouton catégories.
  it('waits for auth resolution before fetching, then fetches once it resolves', async () => {
    mockIsAuthenticated = false;
    mockIsAuthLoading = true;
    vi.mocked(fetchOrphans).mockResolvedValue({
      status: 'ok',
      orphans: [{ external_id: 'suwayomi:999:70', title: 'Berserk', source_id: '999' }],
    });

    const { rerender } = render(<OrphanedSourcesBanner />);
    expect(fetchOrphans).not.toHaveBeenCalled();

    mockIsAuthenticated = true;
    mockIsAuthLoading = false;
    rerender(<OrphanedSourcesBanner />);

    expect(await screen.findByText(/Berserk/)).toBeInTheDocument();
  });
});
