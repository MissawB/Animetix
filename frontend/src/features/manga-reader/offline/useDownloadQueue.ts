// frontend/src/features/manga-reader/offline/useDownloadQueue.ts
import { useEffect } from 'react';
import { create } from 'zustand';
import { apiClient } from '../../../utils/apiClient';
import { downloadChapter, OfflineQuotaError, type DownloadablePage } from './offlineLibrary';
import {
  clearQueue,
  enqueue,
  finishRunIfStillRunning,
  markDone,
  markFailed,
  MAX_ATTEMPTS,
  pauseForQuota,
  readQueue,
  replaceQueue,
  requeueFailed,
  setQueueState,
  takeNext,
  type QueueEntry,
  type QueueItem,
  type QueueState,
} from './downloadQueue';

const LOCK_NAME = 'animetix-download-queue';

export interface DownloadQueueStore {
  items: QueueItem[];
  state: QueueState;
  /** Avancement 0..1 du chapitre en cours. */
  activeProgress: number;
  refresh: () => Promise<void>;
  add: (entries: QueueEntry[]) => Promise<void>;
  pause: () => Promise<void>;
  resume: () => Promise<void>;
  retryFailed: () => Promise<void>;
  clear: () => Promise<void>;
}

export const useDownloadQueue = create<DownloadQueueStore>((set) => ({
  items: [],
  state: 'idle',
  activeProgress: 0,

  refresh: async () => {
    const snapshot = await readQueue();
    set({ items: snapshot.items, state: snapshot.state });
  },
  add: async (entries) => {
    const snapshot = await enqueue(entries);
    set({ items: snapshot.items, state: snapshot.state });
  },
  pause: async () => {
    const snapshot = await setQueueState('paused');
    set({ items: snapshot.items, state: snapshot.state });
  },
  resume: async () => {
    const snapshot = await setQueueState('idle');
    set({ items: snapshot.items, state: snapshot.state });
  },
  retryFailed: async () => {
    // Reprise DEMANDÉE : elle remet les compteurs de tentatives à zéro, ce que
    // la reprise automatique (bornée par MAX_ATTEMPTS) ne fait pas. Passe par
    // `replaceQueue` et non `enqueue`, qui ignorerait ces items comme doublons.
    const current = await readQueue();
    const snapshot = await replaceQueue({
      state: 'idle',
      items: current.items.map((i) =>
        i.status === 'failed'
          ? { ...i, status: 'pending' as const, attempts: 0, failedReason: undefined }
          : i,
      ),
    });
    set({ items: snapshot.items, state: snapshot.state });
  },
  clear: async () => {
    const snapshot = await clearQueue();
    set({ items: snapshot.items, state: snapshot.state });
  },
}));

/** Télécharge UN chapitre. Les pages sont redemandées ici et pas à la mise en
 *  file : la file peut être drainée des heures plus tard. */
async function runOne(item: QueueItem, onProgress: (ratio: number) => void): Promise<void> {
  const chapter = await apiClient(
    `/api/v1/media/Manga/${item.mediaId}/chapters/${item.chapterNumber}/`,
    { skipToast: true },
  );
  const pages: DownloadablePage[] = chapter?.pages ?? [];
  if (pages.length === 0) {
    // Une source qui rend zéro page est un état STABLE, pas un aléa : on épuise
    // les tentatives d'emblée (`exhaust: true`) plutôt que de la redemander
    // sans fin.
    await markFailed(item.mediaId, item.chapterNumber, 'aucune page', true);
    return;
  }

  await downloadChapter(
    {
      mediaId: item.mediaId,
      mediaTitle: item.mediaTitle,
      chapterNumber: item.chapterNumber,
      chapterTitle: item.chapterTitle,
    },
    pages,
    onProgress,
  );
  await markDone(item.mediaId, item.chapterNumber);
}

/** Vide la file, en série, jusqu'à épuisement. Ne s'exécute que sous verrou.
 *  `isCancelled` protège l'ENTRÉE de chaque tour (voir note plus bas sur ce que
 *  ce drapeau garantit et ce qu'il ne garantit PAS). */
async function drain(sync: () => Promise<void>, isCancelled: () => boolean): Promise<void> {
  for (;;) {
    if (isCancelled()) return;

    const item = await takeNext();
    if (!item) {
      // `takeNext` rend `null` pour DEUX raisons distinctes : plus rien à
      // faire, OU file suspendue (`paused`/`paused-quota`). Les confondre fait
      // boucler à l'infini sur une pause posée en cours de route : la pause ne
      // change AUCUN statut d'item, donc « il reste du `pending` » reste vrai
      // en permanence alors que `takeNext` ne rendra plus jamais rien tant que
      // l'état ne change pas — la boucle martèle IndexedDB sans délai et
      // retient le verrou indéfiniment.
      const after = await requeueFailed();
      if (after.state === 'paused' || after.state === 'paused-quota') break;
      if (!after.items.some((i) => i.status === 'pending')) break;
      continue;
    }

    useDownloadQueue.setState({ activeProgress: 0 });
    try {
      await runOne(item, (ratio) => useDownloadQueue.setState({ activeProgress: ratio }));
    } catch (err) {
      if (err instanceof OfflineQuotaError) {
        await pauseForQuota();
        await sync();
        return;
      }
      const reason = err instanceof Error ? err.message : 'échec inconnu';
      await markFailed(item.mediaId, item.chapterNumber, reason);
    }
    await sync();
  }
  useDownloadQueue.setState({ activeProgress: 0 });
  await sync();
}

/** À monter UNE fois au niveau de l'app. Reprend la file au montage : c'est
 *  tout le mécanisme de « ça repart où ça s'est arrêté ». */
export function useDownloadQueueRunner(): void {
  useEffect(() => {
    let cancelled = false;
    const sync = async () => {
      if (cancelled) return;
      const snapshot = await readQueue();
      useDownloadQueue.setState({ items: snapshot.items, state: snapshot.state });
    };

    void (async () => {
      await sync();
      // Un seul exécutant, tous onglets confondus. `ifAvailable` fait que
      // l'onglet qui n'obtient pas le verrou n'attend pas : il OBSERVE.
      await navigator.locks?.request(LOCK_NAME, { ifAvailable: true }, async (lock) => {
        if (!lock || cancelled) return;
        // Ne PAS écraser une pause avec `running` : `takeNext` refuse de
        // servir un item tant que l'état est `paused`/`paused-quota`, mais ce
        // garde-fou est sans effet si on l'a nous-mêmes remplacé par
        // `running` avant même de vérifier pourquoi la file était arrêtée.
        const before = await readQueue();
        if (before.state === 'paused' || before.state === 'paused-quota') return;
        await setQueueState('running');
        await drain(sync, () => cancelled);
        // Lire puis écrire en deux temps laisserait une fenêtre où une pause
        // posée entre les deux se ferait aussitôt écraser par ce retour à
        // `idle` ; `finishRunIfStillRunning` fait les deux dans la même
        // opération sérialisée.
        await finishRunIfStillRunning();
        await sync();
      });
    })();

    return () => {
      // NE protège QUE l'entrée dans le verrou et les appels à `sync()` — pas
      // les écritures IndexedDB déjà en vol dans `runOne`/`drain`. C'est
      // volontaire : couper un `runOne()` en plein téléchargement laisserait
      // l'item bloqué en `active` pour toujours, sans jamais redevenir
      // `pending` ni `failed`. Un futur mainteneur ne doit pas « corriger »
      // cette asymétrie sans traiter d'abord ce cas.
      cancelled = true;
    };
  }, []);
}

export { MAX_ATTEMPTS };
