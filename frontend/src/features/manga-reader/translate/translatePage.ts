import { apiClient } from '../../../utils/apiClient';

/** La capacité `translate_manga_page` n'est servie que par le brain GPU. Son
 *  absence n'est pas une panne de l'application, et l'écran doit le dire
 *  autrement qu'une erreur générique — d'où un type d'erreur distinct. */
export class TranslationUnavailableError extends Error {
  constructor() {
    super('translation-unavailable');
    this.name = 'TranslationUnavailableError';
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
    // 503 : la capacité n'est pas servie. Les autres codes sont de vraies
    // pannes, et `apiClient` en a déjà le message.
    if ((error as { status?: number })?.status === 503) {
      throw new TranslationUnavailableError();
    }
    throw error;
  }

  if (!payload?.image) {
    throw new Error('translation returned no image');
  }
  return `data:image/png;base64,${payload.image}`;
}
