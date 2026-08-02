import { createStore, get as idbGet, set as idbSet } from 'idb-keyval';
import { isChapterDownloaded } from './offlineLibrary';

// LE MÊME magasin que la bibliothèque hors-ligne : un seul quota navigateur,
// une seule purge. Une clé distincte y range la file.
const store = createStore('animetix-offline', 'kv');
const QUEUE_KEY = 'download-queue';

export type QueueItemStatus = 'pending' | 'active' | 'failed';
export type QueueState = 'idle' | 'running' | 'paused' | 'paused-quota';

export interface QueueItem {
  mediaId: string;
  mediaTitle: string;
  chapterNumber: number;
  chapterTitle: string;
  status: QueueItemStatus;
  /** Tentatives consommées. Un item n'est reproposé automatiquement qu'une fois. */
  attempts: number;
  failedReason?: string;
  queuedAt: number;
}

export interface QueueSnapshot {
  items: QueueItem[];
  state: QueueState;
}

export type QueueEntry = Pick<
  QueueItem,
  'mediaId' | 'mediaTitle' | 'chapterNumber' | 'chapterTitle'
>;

export const MAX_ATTEMPTS = 2;

const EMPTY: QueueSnapshot = { items: [], state: 'idle' };

const sameChapter = (item: QueueItem, mediaId: string, chapterNumber: number) =>
  item.mediaId === mediaId && item.chapterNumber === chapterNumber;

// Toutes les mutations passent par ici. Chaque fonction fait `lire → modifier →
// écrire` : sans sérialisation, une action d'interface qui s'intercale pendant
// qu'un téléchargement est en cours ferait réécrire à l'exécutant un instantané
// périmé — et les items que l'utilisateur vient de supprimer réapparaîtraient.
let chain: Promise<unknown> = Promise.resolve();

function serialize<T>(operation: () => Promise<T>): Promise<T> {
  const next = chain.then(operation, operation);
  // La chaîne ne doit jamais rester rejetée, sinon toute mutation ultérieure
  // hériterait de l'échec de la précédente.
  chain = next.catch(() => undefined);
  return next;
}

export async function readQueue(): Promise<QueueSnapshot> {
  return (await idbGet<QueueSnapshot>(QUEUE_KEY, store)) ?? EMPTY;
}

async function write(snapshot: QueueSnapshot): Promise<QueueSnapshot> {
  await idbSet(QUEUE_KEY, snapshot, store);
  return snapshot;
}

/** Empile des chapitres. Ignore ceux déjà en file et ceux déjà téléchargés :
 *  la bibliothèque est la source de vérité de ce qui est disponible hors ligne. */
export async function enqueue(entries: QueueEntry[]): Promise<QueueSnapshot> {
  return serialize(async () => {
    const snapshot = await readQueue();
    const items = [...snapshot.items];

    for (const entry of entries) {
      if (items.some((i) => sameChapter(i, entry.mediaId, entry.chapterNumber))) continue;
      if (await isChapterDownloaded(entry.mediaId, entry.chapterNumber)) continue;
      items.push({ ...entry, status: 'pending', attempts: 0, queuedAt: Date.now() });
    }

    return write({ ...snapshot, items });
  });
}

/** Le prochain chapitre à traiter, marqué `active`. `null` s'il n'y a rien à
 *  faire OU si la file est suspendue — c'est ce qui empêche un exécutant de
 *  repartir tout seul après une pause pour quota. */
export async function takeNext(): Promise<QueueItem | null> {
  return serialize(async () => {
    const snapshot = await readQueue();
    if (snapshot.state === 'paused' || snapshot.state === 'paused-quota') return null;

    const next = snapshot.items.find((i) => i.status === 'pending');
    if (!next) return null;

    const items = snapshot.items.map((i) =>
      sameChapter(i, next.mediaId, next.chapterNumber) ? { ...i, status: 'active' as const } : i,
    );
    await write({ ...snapshot, items });
    return { ...next, status: 'active' };
  });
}

/** Un chapitre téléchargé QUITTE la file : il n'existe pas de statut
 *  « terminé », l'index de la bibliothèque en est la seule trace. */
export async function markDone(mediaId: string, chapterNumber: number): Promise<QueueSnapshot> {
  return serialize(async () => {
    const snapshot = await readQueue();
    return write({
      ...snapshot,
      items: snapshot.items.filter((i) => !sameChapter(i, mediaId, chapterNumber)),
    });
  });
}

export async function markFailed(
  mediaId: string,
  chapterNumber: number,
  reason: string,
  /** `true` pour un échec STABLE (une source qui rend zéro page, par exemple) :
   *  inutile de retenter, les tentatives sont épuisées d'emblée plutôt
   *  qu'incrémentées — appeler `markFailed` deux fois pour simuler ça
   *  supposerait `MAX_ATTEMPTS === 2` et un compteur partant de 0, et casserait
   *  l'invariant `attempts <= MAX_ATTEMPTS` sur un item ayant déjà échoué. */
  exhaust = false,
): Promise<QueueSnapshot> {
  return serialize(async () => {
    const snapshot = await readQueue();
    const items = snapshot.items.map((i) =>
      sameChapter(i, mediaId, chapterNumber)
        ? {
            ...i,
            status: 'failed' as const,
            attempts: exhaust ? MAX_ATTEMPTS : i.attempts + 1,
            failedReason: reason,
          }
        : i,
    );
    return write({ ...snapshot, items });
  });
}

/** Rend `pending` tout item resté `active` — c'est-à-dire interrompu par une
 *  fermeture d'onglet en plein téléchargement. Sans ça il reste compté et
 *  affiché pour toujours, sans que rien ne puisse le reprendre. */
export async function reclaimActive(): Promise<QueueSnapshot> {
  return serialize(async () => {
    const snapshot = await readQueue();
    if (!snapshot.items.some((i) => i.status === 'active')) return snapshot;
    return write({
      ...snapshot,
      items: snapshot.items.map((i) =>
        i.status === 'active' ? { ...i, status: 'pending' as const } : i,
      ),
    });
  });
}

/** Le quota ne perd RIEN : l'item en cours redevient `pending` et la file
 *  entière s'arrête. Poursuivre échouerait sur chaque chapitre restant,
 *  pilonnerait la source pour rien et rendrait la liste d'échecs illisible. */
export async function pauseForQuota(): Promise<QueueSnapshot> {
  return serialize(async () => {
    const snapshot = await readQueue();
    const items = snapshot.items.map((i) =>
      i.status === 'active' ? { ...i, status: 'pending' as const } : i,
    );
    return write({ items, state: 'paused-quota' });
  });
}

/** Repropose les échecs qui n'ont pas épuisé leurs tentatives. Au-delà, ils
 *  attendent un « Réessayer » explicite : retenter sans fin une source morte
 *  est du bruit, pas de la robustesse. */
export async function requeueFailed(): Promise<QueueSnapshot> {
  return serialize(async () => {
    const snapshot = await readQueue();
    const items = snapshot.items.map((i) =>
      i.status === 'failed' && i.attempts < MAX_ATTEMPTS
        ? { ...i, status: 'pending' as const, failedReason: undefined }
        : i,
    );
    return write({ ...snapshot, items });
  });
}

/** Vide la file. Ne touche à AUCUN chapitre déjà téléchargé. */
export async function clearQueue(): Promise<QueueSnapshot> {
  return serialize(async () => write({ ...EMPTY }));
}

/** Réécrit la file telle quelle. Réservé aux reprises DEMANDÉES par
 *  l'utilisateur, qui doivent pouvoir remettre des compteurs de tentatives à
 *  zéro — ce qu'`enqueue` refuserait de faire, puisqu'il ignore les doublons. */
export async function replaceQueue(snapshot: QueueSnapshot): Promise<QueueSnapshot> {
  return serialize(async () => write(snapshot));
}

export async function setQueueState(state: QueueState): Promise<QueueSnapshot> {
  return serialize(async () => {
    const snapshot = await readQueue();
    return write({ ...snapshot, state });
  });
}

/** Clôt un drainage sans écraser une pause posée entre-temps. Lire puis écrire
 *  en deux temps hors de `serialize` laisserait une fenêtre où l'utilisateur
 *  suspend la file entre la lecture et l'écriture, et se fait aussitôt
 *  ignorer : ce couple lire-puis-écrire doit être une SEULE opération
 *  sérialisée pour qu'aucune mutation ne s'intercale entre les deux. */
export async function finishRunIfStillRunning(): Promise<QueueSnapshot> {
  return serialize(async () => {
    const snapshot = await readQueue();
    if (snapshot.state !== 'running') return snapshot;
    return write({ ...snapshot, state: 'idle' });
  });
}
