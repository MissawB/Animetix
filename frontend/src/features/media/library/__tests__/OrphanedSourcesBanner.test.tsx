import { render, screen, act } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { OrphanedSourcesBanner } from '../OrphanedSourcesBanner';
import { fetchOrphans } from '../libraryMigrationService';

vi.mock('../libraryMigrationService', () => ({ fetchOrphans: vi.fn() }));

// `MigrationDialog` a sa propre suite (MigrationDialog.test.tsx) : ici on ne
// teste QUE le rappel `onMigrated` que le bandeau lui passe, pas son contenu.
// Le remplacer par un simple bouton évite d'entraîner toute sa chaîne de
// dépendances (useGlobalSearch, apiClient, migrateWork) dans une suite qui ne
// porte pas dessus.
vi.mock('../MigrationDialog', () => ({
  MigrationDialog: ({ onMigrated }: { onMigrated?: () => void }) => (
    <button onClick={() => onMigrated?.()}>fake-migrate</button>
  ),
}));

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

  // I2 (revue) : sans ce rafraîchissement, l'œuvre migrée resterait affichée
  // comme orpheline jusqu'au rechargement complet de la page — et la
  // recliquer relancerait une migration sur un favori déjà supprimé côté
  // serveur, exactement le scénario que le verrou de fermeture du dialogue
  // (I1, `MigrationDialog.test.tsx`) empêche de son côté.
  it('refetches orphans after a successful migration, so a just-migrated title stops being listed', async () => {
    vi.mocked(fetchOrphans)
      .mockResolvedValueOnce({
        status: 'ok',
        orphans: [{ external_id: 'suwayomi:999:70', title: 'Berserk', source_id: '999' }],
      })
      .mockResolvedValueOnce({ status: 'ok', orphans: [] });

    const user = userEvent.setup();
    render(<OrphanedSourcesBanner />);
    expect(await screen.findByText(/Berserk/)).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Berserk' }));
    await user.click(screen.getByText('fake-migrate'));

    // Second appel de `fetchOrphans`, déclenché par `onMigrated` : on attend
    // sa promesse RENDUE (même motif que `flushFetch`, sur cet appel-ci —
    // `mock.results[1]`), pas `vi.waitFor(() => expect(...).toHaveBeenCalled())`,
    // qui réussirait dès le clic — avant que `.then()` n'ait vidé la liste —
    // et laisserait passer un composant qui ignorerait totalement `onMigrated`.
    await act(() => vi.mocked(fetchOrphans).mock.results[1]!.value);

    expect(screen.queryByText(/Berserk/)).not.toBeInTheDocument();
  });

  // I3 (revue) : les huit tests précédents de la même famille (garde `||`)
  // n'ont jamais posé `isAuthLoading` à `true` alors qu'`isAuthenticated`
  // vaut DÉJÀ `true` — la première clause de `!isAuthenticated ||
  // isAuthLoading` suffisait partout ailleurs à faire passer le test du
  // dessus (`isAuthenticated` y est `false`), laissant `|| isAuthLoading`
  // et `&& !isAuthLoading` (dans `visibleOrphans`) sans AUCUNE couverture.
  // Ce test tient `isAuthenticated` à `true` du début à la fin et ne fait
  // bouger QUE `isAuthLoading`, dans les deux sens : d'abord pour prouver
  // que la garde de l'effet le respecte seul, puis pour prouver que
  // `visibleOrphans` masque une liste déjà chargée quand l'auth se remet à
  // résoudre (ex. bascule de session), sans jamais vider `orphans` lui-même.
  it('treats isAuthLoading as its own gate, independent of isAuthenticated', async () => {
    mockIsAuthenticated = true;
    mockIsAuthLoading = true;
    vi.mocked(fetchOrphans).mockResolvedValue({
      status: 'ok',
      orphans: [{ external_id: 'suwayomi:999:70', title: 'Berserk', source_id: '999' }],
    });

    const { container, rerender } = render(<OrphanedSourcesBanner />);
    // `isAuthenticated` est DÉJÀ `true` ici : si `|| isAuthLoading` était
    // retiré de la garde de l'effet, ce fetch partirait quand même.
    expect(fetchOrphans).not.toHaveBeenCalled();
    expect(container).toBeEmptyDOMElement();

    mockIsAuthLoading = false;
    rerender(<OrphanedSourcesBanner />);
    expect(await screen.findByText(/Berserk/)).toBeInTheDocument();

    // La liste est chargée ; l'auth se remet à résoudre (ex. bascule de
    // session) SANS que `orphans` soit vidé côté état. Si `&& !isAuthLoading`
    // était retiré de `visibleOrphans`, Berserk resterait affiché ici.
    mockIsAuthLoading = true;
    rerender(<OrphanedSourcesBanner />);
    expect(screen.queryByText(/Berserk/)).not.toBeInTheDocument();
  });

  // Corollaire de I2, trouvé en implémentant le rafraîchissement : la garde
  // de rendu du bandeau (`visibleOrphans.length === 0`) masquait TOUTE la
  // section, dialogue de rapport compris, dès que la liste refraîchie devient
  // vide — soit exactement au moment où la migration qui vient de réussir a
  // le plus de chances d'être la dernière orpheline. Sans `&& !target`,
  // l'utilisateur perdrait le rapport (chapitres rattachés, hors-ligne) sous
  // ses yeux, sans jamais avoir cliqué pour fermer.
  it('keeps the dialog on screen even if the refreshed list becomes empty', async () => {
    vi.mocked(fetchOrphans)
      .mockResolvedValueOnce({
        status: 'ok',
        orphans: [{ external_id: 'suwayomi:999:70', title: 'Berserk', source_id: '999' }],
      })
      .mockResolvedValueOnce({ status: 'ok', orphans: [] });

    const user = userEvent.setup();
    render(<OrphanedSourcesBanner />);
    expect(await screen.findByText(/Berserk/)).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Berserk' }));
    await user.click(screen.getByText('fake-migrate'));
    await act(() => vi.mocked(fetchOrphans).mock.results[1]!.value);

    // La liste s'est vidée, mais le dialogue (ici mocké) reste monté : c'est
    // lui qui porte le rapport de migration, et l'utilisateur n'a pas encore
    // cliqué pour le fermer.
    expect(screen.getByText('fake-migrate')).toBeInTheDocument();
  });
});
