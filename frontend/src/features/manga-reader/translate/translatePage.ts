import { apiClient } from '../../../utils/apiClient';
import { imageDataUrl } from '../../../utils/imageDataUrl';

/** La capacité `translate_manga_page` n'est servie que par le brain GPU. Son
 *  absence n'est pas une panne de l'application, et l'écran doit le dire
 *  autrement qu'une erreur générique — d'où un type d'erreur distinct. */
export class TranslationUnavailableError extends Error {
  constructor() {
    super('translation-unavailable');
    this.name = 'TranslationUnavailableError';
  }
}

/** 402 : `ensure_berrix` a refusé la demande avant tout travail. Distinct de
 *  `TranslationUnavailableError` -- ce n'est pas le brain qui manque, c'est
 *  le solde de l'utilisateur -- pour que l'écran puisse annoncer le vrai
 *  motif au lieu de « la traduction a échoué ». */
/** 401/403 : la route est `IsAuthenticated` et l'appelant ne l'est pas (ou
 *  plus). Distinct d'une panne : la cause est connue et l'action à proposer
 *  aussi — se connecter.
 *
 *  `TranslateMode` masque déjà le bouton pour un anonyme CONFIRMÉ, mais
 *  l'affiche pendant la résolution Firebase pour ne pas clignoter chez les
 *  connectés. Un clic dans cette fenêtre — ou après expiration de session —
 *  arrivait ici et tombait dans l'échec générique. */
export class AuthenticationRequiredError extends Error {
  constructor() {
    super('authentication required');
    this.name = 'AuthenticationRequiredError';
  }
}

export class InsufficientBalanceError extends Error {
  constructor() {
    super('insufficient-balance');
    this.name = 'InsufficientBalanceError';
  }
}

interface TranslateResponse {
  status?: string;
  image?: string;
}

export async function translatePage(pageUrl: string, targetLang = 'French'): Promise<string> {
  // Les deux sources de pages sont récupérables en octets : hors-ligne l'URL
  // est un `createObjectURL` sur un blob local, en ligne c'est le proxy
  // d'images de l'application — même origine dans les deux cas.
  const response = await fetch(pageUrl);
  if (!response.ok) {
    // On échoue avant tout appel réseau vers l'API : une page illisible ne
    // doit jamais déclencher (et donc jamais facturer) une traduction.
    throw new Error(`page unreadable: ${response.status}`);
  }
  const blob = await response.blob();

  const body = new FormData();
  body.append('image', blob, 'page.png');
  body.append('target_lang', targetLang);

  let payload: TranslateResponse;
  try {
    payload = await apiClient('/api/v1/labs/manga-lab/translate/', {
      long: true,
      method: 'POST',
      body,
      headers: {},
      // Sans ce drapeau, `apiClient` pose `Content-Type: application/json` sur
      // un corps `FormData` — ce qui empêche le navigateur d'ajouter la
      // frontière multipart. Django reçoit alors des octets illisibles pour
      // son parseur JSON et `request.FILES` reste vide à chaque appel.
      isFormData: true,
      skipToast: true,
    });
  } catch (error) {
    // 503 : la capacité n'est pas servie. 402 : `ensure_berrix` a refusé
    // faute de solde, avant tout travail -- ce n'est ni une panne ni une
    // indisponibilité, et TranslateMode doit pouvoir le dire distinctement.
    // Les autres codes restent de vraies pannes.
    const status = (error as { status?: number })?.status;
    if (status === 503) {
      throw new TranslationUnavailableError();
    }
    if (status === 402) {
      throw new InsufficientBalanceError();
    }
    if (status === 401 || status === 403) {
      throw new AuthenticationRequiredError();
    }
    throw error;
  }

  if (!payload?.image) {
    throw new Error('translation returned no image');
  }
  // Le type est déduit des octets : le backend enregistre en JPEG, ce que
  // `data:image/png` déclarait à tort (cf. `utils/imageDataUrl.ts`).
  return imageDataUrl(payload.image);
}
