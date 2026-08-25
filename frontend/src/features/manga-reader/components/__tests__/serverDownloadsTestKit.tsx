// Mocks partagés par `ChapterList.test.tsx` et `MangaDetailModal.server.test.tsx`.
//
// POURQUOI un fichier commun : les deux points de montage de « Préparer sur le
// serveur » vivaient dans UN seul fichier de test, arrivé à exactement 500
// lignes — le plafond ESLint, sans exemption possible. Il n'y avait donc plus
// une ligne pour couvrir les cas manquants. Les deux fichiers sont dans le MÊME
// répertoire, donc tous les chemins relatifs mockés ici valent pour les deux.
//
// Chaque fabrique est appelée depuis un `vi.mock(..., async () => (await
// import('./serverDownloadsTestKit')).xxx())` : l'import DYNAMIQUE est
// indispensable, les factories de `vi.mock` étant hissées au-dessus des imports
// statiques du fichier appelant.
import React from 'react';
import { vi } from 'vitest';

export interface ChaptersQueryResult {
  data: unknown;
  isLoading: boolean;
  isError: boolean;
}

/** État mutable que chaque test repositionne dans son `beforeEach`. */
export const mockState = {
  isAuthenticated: false,
  /** Propriétaire du serveur Suwayomi (`is_staff`). Par défaut `true` : les
   *  tests existants qui posent `isAuthenticated = true` veulent dire « un
   *  compte qui a le droit de faire ça ». Le cas du compte ORDINAIRE, apparu
   *  avec la mise en ligne, est couvert explicitement par ses propres tests. */
  isOwner: true,
  chapters: { data: undefined, isLoading: true, isError: false } as ChaptersQueryResult,
};

export const invalidateQueriesMock = vi.fn();
export const addToQueueMock = vi.fn();

interface ServerQueueQueryState {
  data: unknown;
  isError: boolean;
  isLoading: boolean;
}

// `useState`/`useEffect` TOUJOURS appelés (rules-of-hooks ne peut pas savoir que
// le branchement est stable par point d'appel). Régression (ronde 1) : dépendre
// de `opts` (recréé à chaque rendu) rebouclait l'effet — 3802 appels / 3803
// rendus en 300 ms mesurés. On dépend de `queryFn` (extrait) et `enabled`,
// jamais de `opts`.
function useMockedUseQuery(opts: {
  queryKey: readonly unknown[];
  queryFn: () => Promise<unknown>;
  enabled?: boolean;
}): ServerQueueQueryState | ChaptersQueryResult {
  const { queryFn } = opts;
  const isServerQueue = opts.queryKey[0] === 'suwayomi';
  const enabled = opts.enabled !== false;
  const [state, setState] = React.useState<ServerQueueQueryState>({
    data: undefined,
    isError: false,
    isLoading: true,
  });

  React.useEffect(() => {
    // Chapitres : rien à résoudre (piloté par `mockState.chapters`).
    // `enabled:false` (non-Suwayomi, popup fermée) ne doit RIEN appeler.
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

  return isServerQueue ? state : mockState.chapters;
}

export const reactQueryMock = () => ({
  useQuery: useMockedUseQuery,
  useQueryClient: () => ({ invalidateQueries: invalidateQueriesMock }),
});

// Contrôle réactif de l'auth, comme le vrai store zustand : sélecteur ET
// `.getState()` doivent tous les deux fonctionner sur ce mock.
export const authStoreMock = () => {
  // `user` doit exister : les composants lisent `s.user?.is_staff` pour savoir
  // si le compte peut écrire sur le serveur PARTAGÉ.
  const state = () => ({
    isAuthenticated: mockState.isAuthenticated,
    user: mockState.isAuthenticated ? { is_staff: mockState.isOwner } : null,
  });
  const useAuthStore = Object.assign(
    (selector: (s: { isAuthenticated: boolean; user: { is_staff: boolean } | null }) => unknown) =>
      selector(state()),
    { getState: state },
  );
  return { useAuthStore };
};

// Mocke le MODULE, pas le store : les composants consomment
// `useDownloadQueue((s) => s.add)`, le mock doit honorer le sélecteur.
export const downloadQueueMock = () => ({
  useDownloadQueue: (selector?: (s: unknown) => unknown) => {
    const store = { add: addToQueueMock, items: [], state: 'idle', activeProgress: 0 };
    return selector ? selector(store) : store;
  },
  useDownloadQueueRunner: () => {},
});

// Mocké localement (pas dans `src/test/setup.ts`, cf. contrainte du projet) :
// seuls ces fichiers ont besoin de piloter la résolution/le rejet.
// `enqueueOnServer` DOIT rendre une promesse : `useServerEnqueue` enchaîne un
// `.then` dessus pour émettre le toast de succès.
export const serverDownloadsMock = async () => {
  const actual = await vi.importActual<typeof import('../../offline/serverDownloads')>(
    '../../offline/serverDownloads',
  );
  return {
    ...actual,
    fetchServerQueue: vi.fn().mockResolvedValue({ state: 'STARTED', queue: [] }),
    enqueueOnServer: vi.fn().mockResolvedValue({ state: 'STARTED', queue: [] }),
    stopServerQueue: vi.fn(),
  };
};
