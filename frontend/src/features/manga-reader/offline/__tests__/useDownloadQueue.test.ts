// frontend/src/features/manga-reader/offline/__tests__/useDownloadQueue.test.ts
import 'fake-indexeddb/auto';
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest';
import { renderHook, waitFor, act } from '@testing-library/react';
import * as apiMod from '../../../../utils/apiClient';
import * as library from '../offlineLibrary';
import { OfflineQuotaError } from '../offlineLibrary';
import { clearQueue, enqueue, readQueue, takeNext, type QueueEntry } from '../downloadQueue';
import { useDownloadQueue, useDownloadQueueRunner } from '../useDownloadQueue';
import { useDownloadQualityStore } from '../useDownloadQualityStore';

const entry = (chapterNumber: number): QueueEntry => ({
  mediaId: 'm1',
  mediaTitle: 'One Piece',
  chapterNumber,
  chapterTitle: `Chapitre ${chapterNumber}`,
});

// `navigator.locks` n'existe pas dans jsdom. Ce stub sérialise réellement les
// appels concurrents : le second appelant tant que le premier tient le verrou
// reçoit `null` (donc n'attend pas — comportement d'`ifAvailable`), sinon le
// test du second exécutant passerait au vert sans rien prouver.
let lockHeld = false;
beforeEach(async () => {
  lockHeld = false;
  vi.stubGlobal('navigator', {
    ...globalThis.navigator,
    locks: {
      request: async (_name: string, _opts: unknown, cb: (lock: unknown) => Promise<void>) => {
        if (lockHeld) return cb(null);
        lockHeld = true;
        try {
          return await cb({});
        } finally {
          lockHeld = false;
        }
      },
    },
  });

  vi.restoreAllMocks();
  await clearQueue();
  useDownloadQueue.setState({ items: [], state: 'idle', activeProgress: 0 });
  // Le store de qualité est un singleton de MODULE : sans remise à zéro ici, un
  // `setQuality('compact')` posé par un test fuiterait vers tous les suivants
  // (localStorage compris), qui supposent tous silencieusement `'original'`.
  localStorage.removeItem('offline_download_quality');
  useDownloadQualityStore.setState({ quality: 'original' });
  // Les pages d'un chapitre sont redemandées au moment du téléchargement : la
  // file peut être drainée des heures après la mise en file.
  vi.spyOn(apiMod, 'apiClient').mockResolvedValue({
    pages: [{ number: 0, image_url: 'https://host/p0.jpg' }],
  });
});
afterEach(() => vi.restoreAllMocks());

describe('useDownloadQueueRunner', () => {
  it('drains a queue that already has pending items when it mounts', async () => {
    const download = vi.spyOn(library, 'downloadChapter').mockResolvedValue({} as never);
    await enqueue([entry(1), entry(2)]);

    renderHook(() => useDownloadQueueRunner());

    await waitFor(() => expect(download).toHaveBeenCalledTimes(2));
    // Un chapitre téléchargé quitte la file.
    await waitFor(async () => expect((await readQueue()).items).toHaveLength(0));
  });

  it('downloads one chapter at a time, never two at once', async () => {
    let inFlight = 0;
    let maxInFlight = 0;
    vi.spyOn(library, 'downloadChapter').mockImplementation(async () => {
      inFlight += 1;
      maxInFlight = Math.max(maxInFlight, inFlight);
      await new Promise((r) => setTimeout(r, 5));
      inFlight -= 1;
      return {} as never;
    });
    await enqueue([entry(1), entry(2), entry(3)]);

    renderHook(() => useDownloadQueueRunner());

    await waitFor(async () => expect((await readQueue()).items).toHaveLength(0));
    expect(maxInFlight).toBe(1);
  });

  it('pauses the whole queue on a quota error, losing nothing', async () => {
    // La décision centrale : réessayer est inutile tant que la place n'est pas
    // libérée, et poursuivre échouerait sur chaque chapitre restant.
    vi.spyOn(library, 'downloadChapter').mockRejectedValue(new OfflineQuotaError());
    await enqueue([entry(1), entry(2), entry(3)]);

    renderHook(() => useDownloadQueueRunner());

    await waitFor(async () => expect((await readQueue()).state).toBe('paused-quota'));
    const snapshot = await readQueue();
    expect(snapshot.items).toHaveLength(3);
    expect(snapshot.items.every((i) => i.status === 'pending')).toBe(true);
  });

  it('skips a chapter that fails for any other reason and carries on', async () => {
    const download = vi
      .spyOn(library, 'downloadChapter')
      .mockRejectedValueOnce(new Error('429'))
      .mockResolvedValue({} as never);
    await enqueue([entry(1), entry(2)]);

    renderHook(() => useDownloadQueueRunner());

    // ch.1 échoue, ch.2 passe, puis ch.1 est reproposé UNE fois.
    await waitFor(() => expect(download.mock.calls.length).toBeGreaterThanOrEqual(3));
    await waitFor(async () => expect((await readQueue()).items).toHaveLength(0));
  });

  it('does not start on a queue paused for quota', async () => {
    const download = vi.spyOn(library, 'downloadChapter').mockResolvedValue({} as never);
    await enqueue([entry(1)]);
    const { pauseForQuota } = await import('../downloadQueue');
    await pauseForQuota();

    renderHook(() => useDownloadQueueRunner());

    await new Promise((r) => setTimeout(r, 50));
    expect(download).not.toHaveBeenCalled();
  });

  it('starts downloading a chapter queued after the runner mounted', async () => {
    // Le cas RÉEL : on ouvre l'app (file vide, le drainage se termine aussitôt),
    // puis on met en file. Sans relance, plus rien ne se passe jusqu'à un F5.
    const download = vi.spyOn(library, 'downloadChapter').mockResolvedValue({} as never);
    const downloadQueueMod = await import('../downloadQueue');
    const takeNextSpy = vi.spyOn(downloadQueueMod, 'takeNext');

    renderHook(() => useDownloadQueueRunner());
    // `state !== 'running'` est vrai aussi bien AVANT que l'exécutant démarre
    // qu'APRÈS qu'il ait fini — attendre `takeNext` d'abord prouve que le
    // premier cycle (file vide) a bien eu lieu, pour ne pas lire le "pas
    // encore démarré" comme un "déjà fini" et fausser tout le reste du test.
    await waitFor(() => expect(takeNextSpy).toHaveBeenCalled());
    await waitFor(async () => expect((await readQueue()).state).not.toBe('running'));

    await act(async () => {
      await useDownloadQueue.getState().add([entry(1)]);
    });

    await waitFor(() => expect(download).toHaveBeenCalledTimes(1));
  });

  it('lets a second runner observe without draining', async () => {
    // Deux onglets videraient la même file en double, avec écritures
    // concurrentes sur l'index de la bibliothèque. Le verrou l'interdit.
    const download = vi.spyOn(library, 'downloadChapter').mockImplementation(async () => {
      await new Promise((r) => setTimeout(r, 10));
      return {} as never;
    });
    await enqueue([entry(1), entry(2)]);

    renderHook(() => useDownloadQueueRunner());
    renderHook(() => useDownloadQueueRunner());

    await waitFor(async () => expect((await readQueue()).items).toHaveLength(0));
    // Deux exécutants concurrents auraient produit 3 ou 4 appels.
    expect(download).toHaveBeenCalledTimes(2);
  });

  it('resumes an item left active by a tab closed mid-download', async () => {
    // Le scénario même de la fonctionnalité : fermer l'onglet en plein
    // téléchargement laisse un item `active` en IndexedDB. Au montage
    // suivant, il doit être repris — pas affiché « En attente » pour toujours.
    const download = vi.spyOn(library, 'downloadChapter').mockResolvedValue({} as never);
    await enqueue([entry(1)]);
    await takeNext(); // simule l'item resté `active` après la fermeture de l'onglet

    renderHook(() => useDownloadQueueRunner());

    await waitFor(() => expect(download).toHaveBeenCalledTimes(1));
    await waitFor(async () => expect((await readQueue()).items).toHaveLength(0));
  });

  it('marks a chapter whose source returns no page, without retrying it forever', async () => {
    vi.spyOn(apiMod, 'apiClient').mockResolvedValue({ pages: [] });
    const download = vi.spyOn(library, 'downloadChapter');
    await enqueue([entry(1)]);

    renderHook(() => useDownloadQueueRunner());

    await waitFor(async () => {
      const item = (await readQueue()).items[0];
      expect(item.status).toBe('failed');
      expect(item.attempts).toBe(2); // épuisé d'emblée : état stable, pas un aléa
    });
    expect(download).not.toHaveBeenCalled();
  });

  it('stops spinning once paused mid-flight, instead of hammering the queue forever', async () => {
    // La pause ne change AUCUN statut d'item : sans garde sur l'état, la
    // boucle voit en permanence « il reste du pending » et tourne en boucle
    // serrée. Vérifier seulement `state === 'paused'` juste après coup ne
    // discrimine RIEN : c'est vrai dès l'instant de la pause, que la boucle
    // s'arrête ensuite ou continue de tourner derrière (on l'a vérifié : un
    // `setState('idle')` direct dans le test réveille même la VIEILLE boucle
    // infinie, qui absorbe alors la reprise et masque le bug). Le vrai
    // discriminant est l'ACTIVITÉ de la boucle pendant la pause : on la mesure
    // en comptant les appels à `takeNext`.
    const downloadQueueMod = await import('../downloadQueue');
    const takeNextSpy = vi.spyOn(downloadQueueMod, 'takeNext');
    vi.spyOn(library, 'downloadChapter').mockImplementation(async () => {
      await downloadQueueMod.setQueueState('paused'); // l'utilisateur suspend en plein téléchargement
      return {} as never;
    });
    await enqueue([entry(1), entry(2)]);

    renderHook(() => useDownloadQueueRunner());
    await waitFor(async () => expect((await readQueue()).state).toBe('paused'));

    const callsRightAfterPause = takeNextSpy.mock.calls.length;
    await new Promise((r) => setTimeout(r, 150)); // fenêtre réelle, sans intervention externe

    // Sans garde sur l'état, la boucle rappelle `takeNext` en continu tant que
    // la pause dure ; avec la garde, elle est sortie de `drain()` et ne rappelle
    // plus rien.
    expect(takeNextSpy.mock.calls.length).toBe(callsRightAfterPause);
    // Et la file n'a pas bougé : item2 reste `pending`, rien n'a été perdu.
    const snapshot = await readQueue();
    expect(snapshot.items.some((i) => i.status === 'pending')).toBe(true);
  });

  // La préférence est lue au TÉLÉCHARGEMENT, pas à l'empilement : un chapitre
  // mis en file la veille descend avec le réglage du jour. Ordre du test
  // délibéré — `enqueue` AVANT `setQuality` — : une implémentation qui
  // capturerait la qualité à l'empilement (ex. dans la `QueueEntry`) verrait
  // encore `'original'` et rendrait ce test rouge ; l'ordre inverse le
  // laisserait passer à l'identique sans rien prouver.
  it('passes the current quality preference to downloadChapter', async () => {
    const download = vi.spyOn(library, 'downloadChapter').mockResolvedValue({} as never);
    await enqueue([entry(1)]);
    useDownloadQualityStore.getState().setQuality('compact');

    renderHook(() => useDownloadQueueRunner());

    await waitFor(() => expect(download).toHaveBeenCalled());
    expect(download.mock.calls[0][3]).toBe('compact');
  });
});

describe('useDownloadQueue actions', () => {
  it('gives a failed chapter a clean slate when the user asks to retry', async () => {
    // « Réessayer » est une reprise DEMANDÉE : elle remet les compteurs à zéro,
    // là où la reprise automatique s'arrête à MAX_ATTEMPTS.
    const { markFailed, takeNext: take } = await import('../downloadQueue');
    await enqueue([entry(1)]);
    await take();
    await markFailed('m1', 1, 'réseau');
    await take();
    await markFailed('m1', 1, 'réseau');

    const { result } = renderHook(() => useDownloadQueue());
    await act(async () => await result.current.retryFailed());

    expect(result.current.items[0]).toMatchObject({ status: 'pending', attempts: 0 });
    expect(result.current.items[0].failedReason).toBeUndefined();
  });

  it('exposes the queue and lets the caller clear it', async () => {
    await enqueue([entry(1)]);
    const { result } = renderHook(() => useDownloadQueue());

    await act(async () => await result.current.refresh());
    expect(result.current.items).toHaveLength(1);

    await act(async () => await result.current.clear());
    expect(result.current.items).toHaveLength(0);
  });
});
