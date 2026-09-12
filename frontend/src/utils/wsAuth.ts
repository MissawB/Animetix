import { auth } from './firebase';
import { logger } from './logger';

/**
 * Sous-protocoles à proposer à l'ouverture d'un WebSocket authentifié.
 *
 * L'app s'authentifie par jeton Firebase (Bearer) sur chaque requête HTTP et
 * n'ouvre jamais de session Django : côté serveur, un WebSocket sans jeton
 * est anonyme. Le navigateur ne peut pas poser d'en-tête `Authorization` sur
 * un handshake WS ; le jeton voyage donc dans `Sec-WebSocket-Protocol`
 * (`['bearer', <id_token>]`), jamais dans l'URL, qui finit dans les journaux
 * d'accès. Le middleware serveur (`animetix/ws_auth.py`) le vérifie et pose
 * l'utilisateur ; `BaseConsumer.accept` confirme « bearer ».
 *
 * Sans utilisateur (ou sans Firebase configuré, ou jeton impossible à
 * obtenir) : `undefined`, la connexion part anonyme — les salons ouverts aux
 * invités continuent de marcher.
 */
export async function wsSubprotocols(): Promise<string[] | undefined> {
  const firebaseUser = auth?.currentUser;
  if (!firebaseUser) return undefined;
  try {
    const token = await firebaseUser.getIdToken();
    return token ? ['bearer', token] : undefined;
  } catch (err) {
    logger.log('Jeton Firebase indisponible pour le WebSocket, connexion anonyme', err);
    return undefined;
  }
}
