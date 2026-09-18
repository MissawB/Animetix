import { useToastStore } from '../store/toastStore';
import { usePersonalizationStore } from '../store/personalizationStore';
import { auth } from './firebase';

/** Les routes qui prélèvent des Berrix (`deduct_berrix` côté serveur) : les
 *  labs, les jeux à IA, le lecteur, le compagnon, la forge. Un préfixe suffit —
 *  un rafraîchissement de trop coûte un GET, un de moins laisse un faux solde. */
const CHARGED_ROUTE =
  /\/api\/v1\/(labs|singularity-lab|cognition|manga|companion|forge|game\/(vsbattle|sketchix|world-boss)|multiverse)\//;

// eslint-disable-next-line @typescript-eslint/no-explicit-any
export const apiClient = async <T = any>(
  url: string,
  options: RequestInit & {
    skipToast?: boolean;
    isFormData?: boolean;
    responseType?: 'json' | 'blob';
  } = {},
): Promise<T> => {
  const { skipToast, isFormData, responseType = 'json', ...fetchOptions } = options;
  const defaultHeaders: Record<string, string> = {
    'X-Requested-With': 'XMLHttpRequest',
  };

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
    const response = await fetch(url, config);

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
