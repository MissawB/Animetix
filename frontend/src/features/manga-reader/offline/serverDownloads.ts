// La file de téléchargement de SUWAYOMI, à ne pas confondre avec la file
// hors-ligne du navigateur (`downloadQueue.ts`). Celle-ci écrit sur le disque du
// serveur : elle ne rend rien lisible hors ligne, elle évite de re-scraper la
// source aux lectures suivantes.
import { apiClient } from '../../../utils/apiClient';

const BASE = '/api/v1/explore/suwayomi/downloads/';

export type ServerDownloadState = 'QUEUED' | 'DOWNLOADING' | 'FINISHED' | 'ERROR';

export interface ServerQueueItem {
  position: number;
  /** Avancement de 0 à 1 de l'élément en cours. */
  progress: number;
  state: ServerDownloadState;
  tries: number;
  chapter: { id: number; name: string; chapterNumber: number };
  manga: { id: number; title: string };
}

export interface ServerQueueStatus {
  state: 'STARTED' | 'STOPPED';
  queue: ServerQueueItem[];
}

export const serverQueueKey = ['suwayomi', 'server-downloads'] as const;

/** `skipToast` : l'échec de cette requête est une information d'interface (le
 *  bouton se désactive), pas un incident à annoncer à chaque rafraîchissement. */
export const fetchServerQueue = (): Promise<ServerQueueStatus> =>
  apiClient(BASE, { skipToast: true });

export const enqueueOnServer = (
  mediaId: string,
  chapterNumbers: number[],
): Promise<ServerQueueStatus> =>
  apiClient(BASE, {
    method: 'POST',
    body: JSON.stringify({ media_id: mediaId, chapter_numbers: chapterNumbers }),
  });

export const stopServerQueue = (): Promise<ServerQueueStatus> =>
  apiClient(`${BASE}stop/`, { method: 'POST' });

/** Le composite `suwayomi:<sourceId>:<mangaId>`, seul cas où l'action a un sens. */
export const isSuwayomiMediaId = (mediaId: string): boolean => {
  const parts = (mediaId || '').split(':');
  return parts.length === 3 && parts[0] === 'suwayomi' && Boolean(parts[2]);
};
