/**
 * Lecture de l'état du serveur manga porté par un 503.
 *
 * Module distinct de `suwayomiErrorMessage`, dont la signature ne change pas :
 * ses trois appelants et leurs tests continuent de fonctionner tels quels.
 */

export type SuwayomiWakeState =
  'running' | 'starting' | 'asleep' | 'unreachable' | 'capacity_unavailable';

const KNOWN: readonly SuwayomiWakeState[] = [
  'running',
  'starting',
  'asleep',
  'unreachable',
  'capacity_unavailable',
];

/** États dont RIEN ne sortira tout seul : aucune reprise ne tourne, et la
 *  grille reste vide. Ils appellent donc un état vide au centre, là où un
 *  démarrage en cours se contente d'un bandeau au-dessus du contenu. */
const TERMINAL: readonly SuwayomiWakeState[] = ['unreachable', 'capacity_unavailable'];

const DEFAULT_RETRY_MS = 15_000;
/** Un intermédiaire peut renvoyer un `Retry-After` d'une journée : sans
 *  plafond, la page resterait figée jusqu'au rechargement manuel. */
const MAX_RETRY_MS = 60_000;

type WakeError = { status?: number; state?: string; retryAfter?: number };

const asWakeError = (err: unknown): WakeError | null =>
  err && typeof err === 'object' ? (err as WakeError) : null;

/**
 * État du serveur, ou `null` si l'erreur n'en porte pas.
 *
 * `null` couvre deux cas volontairement confondus : une erreur qui n'est pas
 * un 503 Suwayomi, et un 503 émis par un backend pas encore déployé. Dans les
 * deux cas l'appelant doit retomber sur le message générique — inventer
 * `unreachable` afficherait une panne à la place d'un message correct.
 */
export const suwayomiWakeState = (err: unknown): SuwayomiWakeState | null => {
  const e = asWakeError(err);
  if (!e || e.status !== 503) return null;
  const state = e.state as SuwayomiWakeState | undefined;
  return state && KNOWN.includes(state) ? state : null;
};

export const suwayomiRetryDelayMs = (err: unknown): number => {
  const e = asWakeError(err);
  const seconds = e?.retryAfter;
  if (typeof seconds !== 'number' || !Number.isFinite(seconds) || seconds <= 0) {
    return DEFAULT_RETRY_MS;
  }
  return Math.min(seconds * 1000, MAX_RETRY_MS);
};

/**
 * Faut-il le registre terminal (panneau centré) plutôt que le bandeau ?
 *
 * `givenUp` compte autant que l'état : il arrive sur `starting`, c'est-à-dire
 * que le serveur dit encore « ça monte » alors que plus rien ne sonde. C'est
 * la seule chose qui distingue ce cas d'un démarrage normal.
 */
export const isTerminalWakeState = (state: SuwayomiWakeState | null, givenUp = false): boolean =>
  givenUp || (state !== null && TERMINAL.includes(state));
