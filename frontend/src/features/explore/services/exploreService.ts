import { apiClient } from '../../../utils/apiClient';

export interface SuwayomiSource {
  id: string;
  name: string;
  lang: string;
  iconUrl?: string;
  supportsLatest: boolean;
  isConfigurable: boolean;
}

export interface SuwayomiExtension {
  name: string;
  pkgName: string;
  versionName: string;
  versionCode: number;
  lang: string;
  isNsfw: boolean;
  installed: boolean;
  hasUpdate: boolean;
  iconUrl?: string;
}

export const exploreService = {
  getSuwayomiSources: async (): Promise<SuwayomiSource[]> => {
    return apiClient('/api/v1/explore/suwayomi/sources/', { skipToast: true });
  },

  getSuwayomiExtensions: async (): Promise<SuwayomiExtension[]> => {
    return apiClient('/api/v1/explore/suwayomi/extensions/', { skipToast: true });
  },

  /** Réveille la VM qui héberge Suwayomi. POST, et non GET : consulter l'état
   *  ne doit jamais rien démarrer, sans quoi n'importe quel robot
   *  d'indexation rallumerait la machine en boucle. */
  wakeSuwayomi: async (): Promise<{ state: string; retry_after: number }> => {
    return apiClient('/api/v1/explore/suwayomi/status/', {
      method: 'POST',
      skipToast: true,
    });
  },

  // Le corps est construit clé par clé, jamais par `JSON.stringify(data)` : la
  // vue lit `source_id` / `suwayomi_manga_id`, et sérialiser l'objet d'entrée
  // tel quel laisse un renommage côté TypeScript casser le contrat en silence.
  // C'est précisément ce qui est arrivé le 2026-07-25 (`07a0ff37`) — les clés
  // sont devenues `sourceId` / `mangaUrl` et la route a rendu 400 pendant
  // treize jours. Le second nom mentait en prime : il porte un ID, pas une URL.
  importSuwayomiManga: async (data: { sourceId: string; suwayomiMangaId: string }) => {
    return apiClient('/api/v1/explore/suwayomi/import/', {
      method: 'POST',
      body: JSON.stringify({
        source_id: data.sourceId,
        suwayomi_manga_id: data.suwayomiMangaId,
      }),
    });
  },

  triggerSuwayomiExtensionAction: async (data: { action: string; pkgName: string }) => {
    return apiClient('/api/v1/explore/suwayomi/extensions/action/', {
      method: 'POST',
      body: JSON.stringify(data),
    });
  },

  getSeichijunreiMap: async () => {
    return apiClient('/api/v1/explore/seichijunrei/');
  },

  getMarketWiki: async () => {
    return apiClient('/api/v1/market/wiki/');
  },
};
