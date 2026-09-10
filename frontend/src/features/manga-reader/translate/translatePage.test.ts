import { describe, it, expect, vi, beforeEach } from 'vitest';
import {
  translatePage,
  TranslationUnavailableError,
  InsufficientBalanceError,
} from './translatePage';
import { apiClient } from '../../../utils/apiClient';

vi.mock('../../../utils/apiClient', () => ({ apiClient: vi.fn() }));

describe('translatePage', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    global.fetch = vi.fn().mockResolvedValue({
      ok: true,
      blob: async () => new Blob(['page-bytes'], { type: 'image/png' }),
    }) as unknown as typeof fetch;
  });

  it('envoie les octets de la page et rend une data URL affichable', async () => {
    // Charge utile realiste : '/9j/' est la signature base64 d'un JPEG, et
    // c'est ce que le backend produit vraiment (`image.save(..., "JPEG")`).
    // L'ancienne valeur 'QUJD' encodait « ABC », donc aucune image -- et le
    // test asservissait `data:image/png`, c'est-a-dire le defaut lui-meme.
    vi.mocked(apiClient).mockResolvedValue({ status: 'success', image: '/9j/4AAQSkZJRg' });

    const result = await translatePage('blob:page-1');

    expect(result).toBe('data:image/jpeg;base64,/9j/4AAQSkZJRg');
    const [url, options] = vi.mocked(apiClient).mock.calls[0];
    expect(url).toBe('/api/v1/labs/manga-lab/translate/');
    const body = options!.body as FormData;
    expect(body.get('image')).toBeInstanceOf(Blob);
    expect(body.get('target_lang')).toBe('French');
    // Sans ce drapeau, `apiClient` pose `Content-Type: application/json` sur
    // un corps `FormData` et le navigateur ne peut plus ajouter la frontière
    // multipart : la requête réelle échouerait à 400 à chaque appel. Le mock
    // rend ce contrat invérifiable en vol — c'est ici qu'il faut l'attraper.
    expect(options!.isFormData).toBe(true);
  });

  it('distingue la capacité absente d’une panne quelconque', async () => {
    /* `translate_manga_page` n’est servi que par le brain GPU. Son absence est
       l’état normal en développement : l’écran doit pouvoir le DIRE, donc la
       fonction doit rendre cette cause distinguable.
       La forme de l’erreur est celle qu’`apiClient` produit RÉELLEMENT — un
       `Error` portant `.status` (`utils/apiClient.ts`), pas un objet nu. */
    const rejection = Object.assign(new Error('Erreur 503'), { status: 503 });
    vi.mocked(apiClient).mockRejectedValue(rejection);

    await expect(translatePage('blob:page-1')).rejects.toBeInstanceOf(TranslationUnavailableError);
  });

  it('distingue un solde insuffisant (402) d’une indisponibilité ou d’une panne', async () => {
    /* `ensure_berrix` refuse en 402 avant tout travail : ni le brain qui
       manque (503), ni une vraie panne -- l'écran doit pouvoir annoncer le
       solde plutôt qu'un échec générique. */
    const rejection = Object.assign(new Error('Erreur 402'), { status: 402 });
    vi.mocked(apiClient).mockRejectedValue(rejection);

    await expect(translatePage('blob:page-1')).rejects.toBeInstanceOf(InsufficientBalanceError);
  });

  it('ne prend PAS une panne quelconque pour une indisponibilité', async () => {
    // Sans cette distinction, un vrai bug serait annoncé « indisponible » et
    // personne n’irait le chercher.
    const rejection = Object.assign(new Error('Erreur 500'), { status: 500 });
    vi.mocked(apiClient).mockRejectedValue(rejection);

    await expect(translatePage('blob:page-1')).rejects.not.toBeInstanceOf(
      TranslationUnavailableError,
    );
  });

  it('échoue clairement quand la page elle-même est illisible', async () => {
    // Blob révoqué, proxy en erreur : rien n’a été envoyé, rien n’a été facturé.
    // `blob()` reste défini (comme un vrai `Response` en échec) pour que la
    // preuve porte sur le garde `!response.ok`, pas sur une méthode manquante
    // du mock : sans le garde, l'exécution continuerait jusqu'à `apiClient`.
    global.fetch = vi.fn().mockResolvedValue({
      ok: false,
      status: 404,
      blob: async () => new Blob(['erreur'], { type: 'text/html' }),
    }) as unknown as typeof fetch;

    await expect(translatePage('blob:mort')).rejects.toThrow();
    expect(apiClient).not.toHaveBeenCalled();
  });

  it('ne rend pas une data URL quand la réponse n’a pas d’image', async () => {
    vi.mocked(apiClient).mockResolvedValue({ status: 'success' });

    await expect(translatePage('blob:page-1')).rejects.toThrow();
  });
});

// --- 401/403 : l'utilisateur n'est pas (ou plus) authentifie ----------------
//
// `TranslateMode` masque deja le bouton pour un anonyme CONFIRME. Reste une
// fenetre etroite mais reelle : pendant la resolution Firebase
// (`isAuthLoading`), le bouton EST affiche pour ne pas clignoter chez les
// connectes. Un clic dans cet intervalle -- ou apres une session expiree --
// part en 401/403, et tombait dans l'echec generique « quelque chose s'est
// mal passe ».
//
// C'est faux et inutile : la cause est connue et l'action a proposer aussi,
// se connecter. Le message existe deja (`reader.translate_login_required`),
// il n'etait simplement jamais atteint par ce chemin.

describe('translatePage — authentification', () => {
  for (const status of [401, 403]) {
    it(`traduit un ${status} en AuthenticationRequiredError`, async () => {
      const { AuthenticationRequiredError } = await import('./translatePage');
      const erreur = new Error('refus') as Error & { status?: number };
      erreur.status = status;
      vi.mocked(apiClient).mockRejectedValue(erreur);

      await expect(translatePage('blob:page')).rejects.toBeInstanceOf(AuthenticationRequiredError);
    });
  }

  it('laisse passer les autres codes comme de vraies pannes', async () => {
    // Garde de direction : sans lui, traduire TOUT en « connexion requise »
    // satisferait les deux tests ci-dessus et masquerait les vraies erreurs.
    const { AuthenticationRequiredError } = await import('./translatePage');
    const erreur = new Error('boum') as Error & { status?: number };
    erreur.status = 500;
    vi.mocked(apiClient).mockRejectedValue(erreur);

    await expect(translatePage('blob:page')).rejects.not.toBeInstanceOf(
      AuthenticationRequiredError,
    );
  });
});
