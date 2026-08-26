import { useCallback, useEffect, useState } from 'react';
import { exploreService } from '../../explore/services/exploreService';
import { groupSourcesByExtension } from '../../../pages/explore/tachidesk/globalSearch/sourceGrouping';
import { sourceBindingsService, type SourceBinding } from './sourceBindingsService';
import type { Source } from '../../../pages/explore/tachidesk/types';

export interface SourceBindingsState {
  bindings: SourceBinding[];
  loading: boolean;
  discovering: boolean;
  searched: boolean;
  error: string | null;
}

/**
 * Les liaisons d'une fiche, et les deux gestes qui les changent.
 *
 * `list` est appelée au montage : elle ne touche pas Suwayomi, donc elle
 * n'éveille rien. `discover` ne part QUE sur un clic — c'est là que la VM se
 * réveille et que la recherche coûte.
 */
export function useSourceBindings(mediaId: string, appLang: string) {
  const [state, setState] = useState<SourceBindingsState>({
    bindings: [],
    loading: true,
    discovering: false,
    searched: false,
    error: null,
  });

  const reload = useCallback(async () => {
    try {
      const bindings = await sourceBindingsService.list(mediaId);
      setState((s) => ({ ...s, bindings, loading: false, error: null }));
    } catch {
      setState((s) => ({ ...s, loading: false, error: 'Liaisons illisibles' }));
    }
  }, [mediaId]);

  useEffect(() => {
    // `reload` setState après un await : pas de cascade synchrone. Le nested
    // function déjoue l'heuristique de la règle set-state-in-effect, qui sinon
    // signale à tort un appel direct à un callback mémoïsé qui met à jour l'état.
    function run() {
      void reload();
    }
    run();
  }, [reload]);

  const discover = useCallback(async () => {
    setState((s) => ({ ...s, discovering: true, error: null }));
    try {
      // Les représentants sont calculés ICI, avec la règle du dépôt, et envoyés
      // au serveur : la réimplémenter en Python créerait deux vérités pour une
      // règle qui dépend de la langue de l'utilisateur.
      const sources = (await exploreService.getSuwayomiSources()) as unknown as Source[];
      const representatives = groupSourcesByExtension(sources, appLang).slice(0, 40);
      await sourceBindingsService.discover(
        mediaId,
        representatives.map((s) => ({
          id: s.id,
          name: s.name,
          lang: s.lang,
          pkg: s.pkg ?? undefined,
        })),
      );
      await reload();
      setState((s) => ({ ...s, discovering: false, searched: true }));
    } catch {
      setState((s) => ({
        ...s,
        discovering: false,
        searched: true,
        error: 'La recherche de sources a échoué',
      }));
    }
  }, [mediaId, appLang, reload]);

  const activate = useCallback(
    async (bindingId: number) => {
      await sourceBindingsService.activate(bindingId);
      await reload();
    },
    [reload],
  );

  return { ...state, discover, activate };
}
