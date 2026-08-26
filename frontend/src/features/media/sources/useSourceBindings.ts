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
    // `reload` ne pose son setState qu'après l'await : pas de rendu en
    // cascade ici. Si `reload` change un jour pour poser un setState AVANT
    // tout await, ce commentaire devient faux et la règle doit reprendre la main.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void reload();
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

  /** Ne sonde que les déclinaisons de langue d'UNE extension.
   *
   *  La découverte initiale n'en rend qu'une par extension, faute de quoi elle
   *  coûterait 106 recherches dont 61 pour MangaDex seul. C'est donc ce geste
   *  qui rend le rangement par langue non vide. */
  const expand = useCallback(
    async (pkg: string) => {
      setState((s) => ({ ...s, discovering: true }));
      try {
        const sources = (await exploreService.getSuwayomiSources()) as unknown as Source[];
        const ofExtension = sources
          .filter((s) => s.pkg === pkg)
          .slice(0, 40)
          .map((s) => ({ id: s.id, name: s.name, lang: s.lang, pkg: s.pkg ?? undefined }));
        await sourceBindingsService.discover(mediaId, ofExtension, pkg);
        await reload();
      } finally {
        setState((s) => ({ ...s, discovering: false }));
      }
    },
    [mediaId, reload],
  );

  const activate = useCallback(
    async (bindingId: number) => {
      await sourceBindingsService.activate(bindingId);
      await reload();
    },
    [reload],
  );

  return { ...state, discover, expand, activate };
}
