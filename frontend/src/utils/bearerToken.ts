import { auth } from './firebase';
import { logger } from './logger';

/**
 * Le jeton d'identité Firebase du visiteur connecté, ou `undefined`.
 *
 * L'app n'ouvre jamais de session Django : tout ce qui n'est pas un appel
 * `apiClient` (WebSocket, flux SSE lu par `fetch`) doit porter ce jeton
 * lui-même, sinon le serveur voit un anonyme. `auth` est nul quand Firebase
 * n'est pas configuré (CI, e2e) : on part alors anonyme, sans jeter.
 */
export async function firebaseIdToken(): Promise<string | undefined> {
  const firebaseUser = auth?.currentUser;
  if (!firebaseUser) return undefined;
  try {
    return (await firebaseUser.getIdToken()) || undefined;
  } catch (err) {
    logger.log('Jeton Firebase indisponible, requête anonyme', err);
    return undefined;
  }
}
