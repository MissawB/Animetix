import 'fake-indexeddb/auto';
import { describe, it, expect, beforeEach, vi, afterEach } from 'vitest';
import {
  clearQueue,
  enqueue,
  finishRunIfStillRunning,
  markDone,
  markFailed,
  pauseForQuota,
  readQueue,
  reclaimActive,
  replaceQueue,
  requeueFailed,
  setQueueState,
  takeNext,
  type QueueEntry,
} from '../downloadQueue';
import { downloadChapter, listDownloads } from '../offlineLibrary';

const entry = (chapterNumber: number): QueueEntry => ({
  mediaId: 'm1',
  mediaTitle: 'One Piece',
  chapterNumber,
  chapterTitle: `Chapitre ${chapterNumber}`,
});

beforeEach(async () => {
  await clearQueue();
  vi.stubGlobal(
    'fetch',
    vi.fn(async () => ({ ok: true, blob: async () => new Blob(['x'], { type: 'image/jpeg' }) })),
  );
});
afterEach(() => vi.unstubAllGlobals());

describe('downloadQueue', () => {
  it('survives a write and a read', async () => {
    await enqueue([entry(1), entry(2)]);
    const snapshot = await readQueue();
    expect(snapshot.items.map((i) => i.chapterNumber)).toEqual([1, 2]);
    expect(snapshot.items.every((i) => i.status === 'pending' && i.attempts === 0)).toBe(true);
  });

  it('never queues the same chapter twice', async () => {
    await enqueue([entry(1)]);
    const snapshot = await enqueue([entry(1), entry(2)]);
    expect(snapshot.items.map((i) => i.chapterNumber)).toEqual([1, 2]);
  });

  it('skips a chapter already in the offline library', async () => {
    // Rien à retélécharger : la bibliothèque est la source de vérité de ce qui
    // est déjà disponible hors ligne.
    await downloadChapter(
      { mediaId: 'm1', mediaTitle: 'One Piece', chapterNumber: 7, chapterTitle: 'Ch 7' },
      [{ number: 0, image_url: 'https://host/p0.jpg' }],
    );
    const snapshot = await enqueue([entry(7), entry(8)]);
    expect(snapshot.items.map((i) => i.chapterNumber)).toEqual([8]);
  });

  it('hands out one pending item at a time and marks it active', async () => {
    await enqueue([entry(1), entry(2)]);
    const first = await takeNext();
    expect(first?.chapterNumber).toBe(1);
    expect((await readQueue()).items[0].status).toBe('active');

    // Le second appel ne redonne PAS l'item déjà actif.
    const second = await takeNext();
    expect(second?.chapterNumber).toBe(2);
  });

  it('removes a finished chapter from the queue entirely', async () => {
    // Pas de statut « terminé » : l'item quitte la file, l'index de la
    // bibliothèque devient la seule trace.
    await enqueue([entry(1), entry(2)]);
    const snapshot = await markDone('m1', 1);
    expect(snapshot.items.map((i) => i.chapterNumber)).toEqual([2]);
  });

  it('counts an attempt and keeps the reason when a chapter fails', async () => {
    await enqueue([entry(1)]);
    await takeNext();
    const snapshot = await markFailed('m1', 1, 'source injoignable');
    expect(snapshot.items[0]).toMatchObject({
      status: 'failed',
      attempts: 1,
      failedReason: 'source injoignable',
    });
  });

  it('exhausts attempts immediately for a stable failure, without inflating a prior count', async () => {
    // Un échec STABLE (source qui rend zéro page) épuise les tentatives
    // d'emblée. Même après un premier échec normal, `exhaust: true` doit poser
    // `attempts` à MAX_ATTEMPTS, pas l'incrémenter au-delà — sinon l'invariant
    // `attempts <= MAX_ATTEMPTS` casse.
    await enqueue([entry(1)]);
    await takeNext();
    await markFailed('m1', 1, 'réseau');
    await takeNext();
    const snapshot = await markFailed('m1', 1, 'aucune page', true);
    expect(snapshot.items[0]).toMatchObject({ status: 'failed', attempts: 2 });
  });

  it('requeues a failed item once, then leaves it alone', async () => {
    await enqueue([entry(1)]);
    await takeNext();
    await markFailed('m1', 1, 'réseau');

    expect((await requeueFailed()).items[0].status).toBe('pending');

    await takeNext();
    await markFailed('m1', 1, 'réseau');
    // attempts vaut 2 : MAX_ATTEMPTS est atteint, plus de reprise automatique.
    expect((await requeueFailed()).items[0].status).toBe('failed');
  });

  it('returns the active item to pending when the quota pauses the queue', async () => {
    // Le cœur de la décision : le quota ne perd RIEN. Tout doit repartir dès
    // que la place est libérée.
    await enqueue([entry(1), entry(2), entry(3)]);
    await takeNext();
    const snapshot = await pauseForQuota();

    expect(snapshot.state).toBe('paused-quota');
    expect(snapshot.items).toHaveLength(3);
    expect(snapshot.items.every((i) => i.status === 'pending')).toBe(true);
  });

  it('reclaims an item left active by a tab closed mid-download', async () => {
    // Le scénario même de la fonctionnalité : fermer l'onglet en plein
    // téléchargement laisse un item `active` en IndexedDB. Sans reprise, il
    // reste affiché « En attente » à 0 % pour toujours, et « Réessayer » ne le
    // vise pas (il ne cible que les `failed`).
    await enqueue([entry(1), entry(2)]);
    await takeNext(); // chapitre 1 devient `active`, comme au moment où l'onglet s'est fermé

    const snapshot = await reclaimActive();

    expect(snapshot.items.find((i) => i.chapterNumber === 1)?.status).toBe('pending');
    expect(snapshot.items.find((i) => i.chapterNumber === 2)?.status).toBe('pending');
  });

  it('leaves a queue with no active item untouched', async () => {
    await enqueue([entry(1)]);
    const before = await readQueue();
    const snapshot = await reclaimActive();
    expect(snapshot).toEqual(before);
  });

  it('hands out nothing while the queue is paused', async () => {
    await enqueue([entry(1)]);
    await pauseForQuota();
    expect(await takeNext()).toBeNull();

    await setQueueState('idle');
    expect((await takeNext())?.chapterNumber).toBe(1);
  });

  it('clearing the queue leaves the downloaded library untouched', async () => {
    await downloadChapter(
      { mediaId: 'm1', mediaTitle: 'One Piece', chapterNumber: 7, chapterTitle: 'Ch 7' },
      [{ number: 0, image_url: 'https://host/p0.jpg' }],
    );
    await enqueue([entry(1)]);

    const snapshot = await clearQueue();
    expect(snapshot.items).toEqual([]);
    expect(snapshot.state).toBe('idle');
    // Vider la file n'est pas supprimer ce qui est déjà téléchargé.
    expect(await listDownloads()).toHaveLength(1);
  });

  it('does not lose one of two concurrent enqueues', async () => {
    // Deux mises en file lancées SANS être attendues l'une après l'autre. Les
    // deux font `lire → modifier → écrire` : sans sérialisation, elles lisent
    // toutes deux la file vide, puis la seconde écriture écrase la première —
    // un chapitre disparaît sans que rien ne le signale.
    await Promise.all([enqueue([entry(1)]), enqueue([entry(2)])]);

    const items = (await readQueue()).items;
    expect(items.map((i) => i.chapterNumber).sort()).toEqual([1, 2]);
  });

  it('finishRunIfStillRunning returns to idle only when the run is still running', async () => {
    await setQueueState('running');
    const snapshot = await finishRunIfStillRunning();
    expect(snapshot.state).toBe('idle');
  });

  it('finishRunIfStillRunning never overwrites a pause posed mid-run', async () => {
    // Le coeur du correctif : lire puis écrire en une seule opération
    // sérialisée, pour qu'aucune pause posée entre les deux ne soit écrasée.
    await setQueueState('paused');
    const snapshot = await finishRunIfStillRunning();
    expect(snapshot.state).toBe('paused');
  });

  it('replaceQueue preserves the complete snapshot with attempts and status', async () => {
    // `replaceQueue` est une fonction publique utilisée par la tâche suivante.
    // Elle doit permettre de réécrire la file compète, y compris les items
    // `failed` avec `attempts: 2`, que `enqueue` refuserait de remettre en queue.
    const customSnapshot = {
      state: 'idle' as const,
      items: [
        {
          mediaId: 'm1',
          mediaTitle: 'One Piece',
          chapterNumber: 1,
          chapterTitle: 'Ch 1',
          status: 'pending' as const,
          attempts: 0,
          queuedAt: Date.now(),
        },
        {
          mediaId: 'm1',
          mediaTitle: 'One Piece',
          chapterNumber: 2,
          chapterTitle: 'Ch 2',
          status: 'failed' as const,
          attempts: 2,
          failedReason: 'test',
          queuedAt: Date.now(),
        },
      ],
    };

    await clearQueue();
    const result = await replaceQueue(customSnapshot);
    expect(result.items).toHaveLength(2);
    expect(result.items[1]).toMatchObject({
      status: 'failed',
      attempts: 2,
      failedReason: 'test',
    });

    // Vérifier la persistence.
    const reread = await readQueue();
    expect(reread.items[1].attempts).toBe(2);
  });
});
