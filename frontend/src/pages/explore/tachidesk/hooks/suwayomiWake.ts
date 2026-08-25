/**
 * Lecture de l'état du serveur manga porté par un 503.
 *
 * Module distinct de `suwayomiErrorMessage`, dont la signature ne change pas :
 * ses trois appelants et leurs tests continuent de fonctionner tels quels.
 */

export type SuwayomiWakeState = 'running' | 'starting' | 'asleep' | 'unreachable';

const KNOWN: readonly SuwayomiWakeState[] = ['running', 'starting', 'asleep', 'unreachable'];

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
