import { useToastStore } from '../store/toastStore';
import { usePersonalizationStore } from '../store/personalizationStore';
import i18next from 'i18next';
import { auth } from './firebase';

/** Les routes qui prélèvent des Berrix (`deduct_berrix` côté serveur) : les
 *  labs, les jeux à IA, le lecteur, le compagnon, la forge. Un préfixe suffit —
 *  un rafraîchissement de trop coûte un GET, un de moins laisse un faux solde. */
const CHARGED_ROUTE =
  /\/api\/v1\/(labs|singularity-lab|cognition|manga|companion|forge|game\/(vs_battle|sketchix|world-boss)|multiverse)\//;

/** Un appel long en flux (`@long_call` côté serveur) : le serveur répond en
 *  SSE — `: open` tout de suite, `: keepalive` toutes les 10 s, puis UN
 *  événement `result` qui porte le statut HTTP et le corps JSON de la vue. Le
 *  domaine coupe toute requête muette à 125 s (mesuré le 2026-09-18), un flux
 *  qui bat passe. On reconstruit un `Response` réel à partir de l'événement
 *  final pour rejoindre le chemin ordinaire (erreurs typées, toast, solde). */
const readLongCall = async (response: Response): Promise<Response> => {
  const reader = response.body?.getReader();
  if (!reader) throw new TypeError('Flux vide');
  const decoder = new TextDecoder();
  let buffer = '';
  let result: { status: number; body: unknown } | null = null;
  while (result === null) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let cut = buffer.indexOf('\n\n');
    while (cut !== -1 && result === null) {
      const block = buffer.slice(0, cut);
      buffer = buffer.slice(cut + 2);
      cut = buffer.indexOf('\n\n');
      if (block.startsWith(':')) continue; // commentaire : open / keepalive
      const lines = block.split('\n');
      const event = lines
        .find((l) => l.startsWith('event:'))
        ?.slice(6)
        .trim();
      const data = lines
        .filter((l) => l.startsWith('data:'))
        .map((l) => l.slice(5).trimStart())
        .join('\n');
      if (event === 'result') result = JSON.parse(data);
    }
  }
  if (result === null) {
    // Le flux s'est terminé sans verdict : une coupure, pas une réponse.
    throw new TypeError('Flux interrompu avant le résultat');
  }
  const headers = new Headers({ 'Content-Type': 'application/json' });
  const status = result.status === 204 ? 204 : result.status;
  return new Response(status === 204 ? null : JSON.stringify(result.body ?? null), {
    status,
    headers,
  });
};

// eslint-disable-next-line @typescript-eslint/no-explicit-any
export const apiClient = async <T = any>(
  url: string,
  options: RequestInit & {
    skipToast?: boolean;
    isFormData?: boolean;
    responseType?: 'json' | 'blob';
    /** Appel long en flux (voir `readLongCall`). */
    long?: boolean;
  } = {},
): Promise<T> => {
  const { skipToast, isFormData, responseType = 'json', long, ...fetchOptions } = options;
  const defaultHeaders: Record<string, string> = {
    'X-Requested-With': 'XMLHttpRequest',
  };
  // La langue choisie dans l'interface, pas celle du navigateur : le serveur
  // s'en sert pour rendre les textes de contenu (ex. l'indice « Description »
  // du mode classique, en français ou en anglais). L'instance i18next partagée,
  // pas `i18n/config` : l'importer ici déclencherait son initialisation.
  if (i18next.language) defaultHeaders['Accept-Language'] = i18next.language;
  if (long) {
    // JSON annoncé aussi : DRF n'a pas de renderer SSE et rendrait 406 ; la
    // négociation retombe sur JSON, l'enveloppeur voit la demande de flux.
    defaultHeaders['Accept'] = 'text/event-stream, application/json;q=0.9';
  }

  // Le corps est inspecté en plus du drapeau, et ce n'est pas de la ceinture
  // et bretelles : poser `Content-Type: application/json` sur un `FormData`
  // EMPÊCHE le navigateur d'ajouter la frontière multipart, Django reçoit un
  // fichier vide et rend 400. Oublier `isFormData: true` est donc une faute
  // silencieuse — et elle avait été commise sur cinq des six appels de labs
  // qui envoient un fichier (`VideoLabPage`, `SpatialLabPage` ×2,
  // `SoundscapeLabPage`, `MangaVoicePage` ; seul `CinematicReconstructionPage`
  // posait le drapeau). C'est probablement une partie de la raison pour
  // laquelle le README classe ces labs « not currently functional in the
  // browser ».
  //
  // Le drapeau reste accepté : il documente l'intention côté appelant, et il
  // couvre le cas d'un corps multipart qui ne serait pas une instance de
  // `FormData`.
  const bodyIsMultipart = typeof FormData !== 'undefined' && fetchOptions.body instanceof FormData;
  if (!isFormData && !bodyIsMultipart && responseType === 'json') {
    defaultHeaders['Content-Type'] = 'application/json';
  }

  // Inject Firebase Auth Token if available. `auth` is exported as non-null for
  // compile-time convenience but is genuinely null at runtime when the Firebase
  // config is absent (e.g. CI/e2e, where firebase.googleapis.com is blocked), so
  // guard it — otherwise every apiClient call throws and AllowAny features (e.g.
  // akinetix classic) crash for unauthenticated users.
  const firebaseUser = auth?.currentUser;
  if (firebaseUser) {
    try {
      const token = await firebaseUser.getIdToken();
      defaultHeaders['Authorization'] = `Bearer ${token}`;
    } catch (err) {
      console.error('Failed to get Firebase ID Token', err);
    }
  }

  // Récupération du CSRF Token
  const match = document.cookie.match(new RegExp('(^| )csrftoken=([^;]+)'));
  if (match) {
    (defaultHeaders as Record<string, string>)['X-CSRFToken'] = match[2];
  }

  const config: RequestInit = {
    ...fetchOptions,
    headers: { ...defaultHeaders, ...fetchOptions.headers },
  };

  try {
    let response = await fetch(url, config);
    if (long && response.headers?.get('content-type')?.includes('text/event-stream')) {
      response = await readLongCall(response);
    }

    if (!response.ok) {
      const errorData = await response.json().catch(() => null);
      // DRF surfaces errors as `detail`; our views use `error`/`message`.
      const errorMessage =
        errorData?.message ||
        errorData?.error ||
        errorData?.detail ||
        `Erreur ${response.status}: Impossible de récupérer les données.`;

      // 503 {maintenance:true} : le middleware backend annonce le mode
      // maintenance — on notifie la garde globale (bascule immédiate) et on
      // n'affiche pas de toast (la page dédiée prend le relais).
      const isMaintenance = response.status === 503 && errorData?.maintenance === true;
      if (isMaintenance) {
        window.dispatchEvent(new CustomEvent('animetix:maintenance'));
      }

      // Déclenchement global du Toast
      if (!skipToast && !isMaintenance) {
        useToastStore.getState().addToast(errorMessage, 'error');
      }

      // On attache le code HTTP à l'erreur pour permettre une gestion fine en aval
      // (ex. ne pas retenter les 4xx dans React Query).
      const error = new Error(errorMessage) as Error & {
        status?: number;
        code?: string;
        state?: string;
        retryAfter?: number;
      };
      error.status = response.status;
      // La clé technique du corps (`cleaning_unavailable`, `warming_up`,
      // `no_bubbles_detected`…) : un même 503 peut vouloir dire « aucun
      // moteur » ou « le moteur charge encore », et l'écran doit le dire.
      if (typeof errorData?.error === 'string') {
        error.code = errorData.error;
      }
      // 503 {state} : le serveur manga dort, démarre, ou est en panne. Même
      // précédent que `maintenance` ci-dessus — un champ métier du corps,
      // remonté tel quel pour que l'appelant décide quoi en faire.
      if (typeof errorData?.state === 'string') {
        error.state = errorData.state;
      }
      const retryAfter = Number(response.headers.get('Retry-After'));
      if (Number.isFinite(retryAfter) && retryAfter > 0) {
        error.retryAfter = retryAfter;
      }
      throw error;
    }

    // Gérer les retours 204 No Content
    if (response.status === 204) return null as unknown as T;

    if (responseType === 'blob') {
      return response.blob() as unknown as T;
    }

    const data = await response.json();

    // Personalization Interceptor
    const visualConfig = data?.meta?.visual_config;
    if (visualConfig) {
      usePersonalizationStore.getState().updateConfig(visualConfig);
    }

    // Un appel facturé a réussi : le solde de la barre doit suivre. Dix-huit
    // vues prélèvent des Bx côté serveur et quatre pages seulement
    // rafraîchissaient l'utilisateur (mesuré en prod le 2026-09-18 : 20 Bx
    // partis, la barre inchangée). Le store d'auth écoute cet événement — pas
    // d'import ici, `authStore` importe déjà ce client.
    if (CHARGED_ROUTE.test(url) && (fetchOptions.method ?? 'GET') !== 'GET') {
      window.dispatchEvent(new CustomEvent('animetix:charged'));
    }

    return data;
  } catch (error) {
    const err = error as Error;
    if (err.name === 'TypeError') {
      // Erreur de réseau (API injoignable, CORS, etc.)
      if (!skipToast) {
        useToastStore
          .getState()
          .addToast('Serveur injoignable. Vérifiez votre connexion.', 'error');
      }
    }
    throw error;
  }
};
