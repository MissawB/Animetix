import { apiClient } from '../../../utils/apiClient';

export interface SourceBinding {
  id: number;
  source_id: string;
  suwayomi_manga_id: string;
  source_name: string;
  extension_pkg: string;
  lang: string;
  matched_title: string;
  chapter_count: number | null;
  is_active: boolean;
}

export interface DiscoverResult {
  bindings: SourceBinding[];
  suggestions: SourceBinding[];
  unreachable: { source_id: string; name: string }[];
}

/** Une source telle que l'explorateur la connaît, réduite à ce que la
 *  découverte a besoin de recevoir. */
export interface ProbeSource {
  id: string;
  name: string;
  lang: string;
  pkg?: string;
}

export interface CountResult {
  /** Identifiant de liaison -> nombre de chapitres. */
  counts: Record<number, number>;
  /** Liaisons dont on ne sait TOUJOURS rien : une source muette n'est pas
   *  une source à zéro chapitre. */
  unreachable: number[];
}

export const sourceBindingsService = {
  /** Public, et sans réveil de machine : tout vient de la base. */
  list: async (mediaId: string): Promise<SourceBinding[]> =>
    apiClient(`/api/v1/media/Manga/${encodeURIComponent(mediaId)}/source-bindings/`, {
      skipToast: true,
    }),

  discover: async (
    mediaId: string,
    sources: ProbeSource[],
    extensionPkg?: string,
  ): Promise<DiscoverResult> =>
    apiClient(
      `/api/v1/media/Manga/${encodeURIComponent(mediaId)}/source-bindings/discover/` +
        (extensionPkg ? `?extension=${encodeURIComponent(extensionPkg)}` : ''),
      { method: 'POST', body: JSON.stringify({ sources }), skipToast: true },
    ),

  /** Écrit `chapter_count` pour des liaisons déjà connues, sans rien basculer.
   *
   *  Réveille la VM : à n'appeler que quand l'utilisateur REGARDE ces sources. */
  counts: async (mediaId: string, bindingIds: number[]): Promise<CountResult> =>
    apiClient(`/api/v1/media/Manga/${encodeURIComponent(mediaId)}/source-bindings/counts/`, {
      method: 'POST',
      body: JSON.stringify({ binding_ids: bindingIds }),
      skipToast: true,
    }),

  activate: async (bindingId: number): Promise<{ synced: number; unavailable: number }> =>
    apiClient(`/api/v1/manga/source-bindings/${bindingId}/activate/`, {
      method: 'POST',
      skipToast: true,
    }),
};
