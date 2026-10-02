import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { apiClient } from '../apiClient';
import { useToastStore } from '../../store/toastStore';
import { usePersonalizationStore } from '../../store/personalizationStore';
import { auth } from '../firebase';

// firebase.ts runs real Firebase init at module load; replace it with a stub
// `auth` object whose currentUser we control per-test.
vi.mock('../firebase', () => ({
  auth: { currentUser: null as { getIdToken: () => Promise<string> } | null },
}));

const addToast = vi.fn();
vi.mock('../../store/toastStore', () => ({
  useToastStore: { getState: vi.fn(() => ({ addToast })) },
}));

const updateConfig = vi.fn();
vi.mock('../../store/personalizationStore', () => ({
  usePersonalizationStore: { getState: vi.fn(() => ({ updateConfig })) },
}));

type FetchResponse = {
  ok: boolean;
  status: number;
  json: () => Promise<unknown>;
  /** En-têtes de la réponse. Optionnel côté appelant, mais TOUJOURS présent
   *  sur l'objet passé à `fetch` : une vraie `Response` en a systématiquement.
   *  Un double qui les omettait faisait échouer `apiClient` sur un TypeError
   *  que la production n'aurait jamais rencontré. */
  headers?: Headers;
};

const mockFetch = (response: FetchResponse) => {
  const faithful = { headers: new Headers(), ...response };
  const fn = vi.fn().mockResolvedValue(faithful as unknown as Response);
  global.fetch = fn as unknown as typeof fetch;
  return fn;
};

describe('apiClient', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    (auth as { currentUser: unknown }).currentUser = null;
    // Reset cookies between tests.
    Object.defineProperty(document, 'cookie', {
      writable: true,
      configurable: true,
      value: '',
    });
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("annonce la langue de l'interface au serveur (Accept-Language)", async () => {
    // L'indice « Description » du mode classique se choisit côté serveur selon
    // cette langue (demande du 2026-10-02).
    const i18next = (await import('i18next')).default;
    const previous = i18next.language;
    (i18next as { language: string }).language = 'en';
    try {
      const fetchSpy = mockFetch({ ok: true, status: 200, json: async () => ({}) });
      await apiClient('/api/thing');
      const init = fetchSpy.mock.calls[0][1] as RequestInit;
      expect((init.headers as Record<string, string>)['Accept-Language']).toBe('en');
    } finally {
      (i18next as { language: string }).language = previous;
    }
  });

  it('returns parsed JSON on a successful response', async () => {
    mockFetch({ ok: true, status: 200, json: async () => ({ id: 7 }) });
    const data = await apiClient('/api/thing');
    expect(data).toEqual({ id: 7 });
  });

  it('returns null for a 204 No Content response without parsing JSON', async () => {
    const json = vi.fn();
    mockFetch({ ok: true, status: 204, json });
    const data = await apiClient('/api/thing', { method: 'DELETE' });
    expect(data).toBeNull();
    expect(json).not.toHaveBeenCalled();
  });

  it('throws an Error with .status set and toasts on a non-ok response', async () => {
    mockFetch({
      ok: false,
      status: 403,
      json: async () => ({ message: 'Forbidden' }),
    });

    await expect(apiClient('/api/secret')).rejects.toMatchObject({
      message: 'Forbidden',
      status: 403,
    });
    expect(addToast).toHaveBeenCalledWith('Forbidden', 'error');
  });

  it('falls back to a generic message when error body has no message', async () => {
    mockFetch({ ok: false, status: 500, json: async () => null });

    await expect(apiClient('/api/boom')).rejects.toMatchObject({ status: 500 });
    expect(addToast).toHaveBeenCalledWith(
      'Erreur 500: Impossible de récupérer les données.',
      'error',
    );
  });

  it('does not toast on a non-ok response when skipToast is set', async () => {
    mockFetch({
      ok: false,
      status: 404,
      json: async () => ({ message: 'Not found' }),
    });

    await expect(apiClient('/api/missing', { skipToast: true })).rejects.toMatchObject({
      status: 404,
    });
    expect(addToast).not.toHaveBeenCalled();
  });

  it('toasts and rethrows on a network TypeError', async () => {
    const netErr = new TypeError('Failed to fetch');
    global.fetch = vi.fn().mockRejectedValue(netErr) as unknown as typeof fetch;

    await expect(apiClient('/api/thing')).rejects.toBe(netErr);
    expect(addToast).toHaveBeenCalledWith(
      'Serveur injoignable. Vérifiez votre connexion.',
      'error',
    );
  });

  it('does not toast a network TypeError when skipToast is set', async () => {
    const netErr = new TypeError('Failed to fetch');
    global.fetch = vi.fn().mockRejectedValue(netErr) as unknown as typeof fetch;

    await expect(apiClient('/api/thing', { skipToast: true })).rejects.toBe(netErr);
    expect(addToast).not.toHaveBeenCalled();
  });

  it('sends the CSRF token from document.cookie as X-CSRFToken header', async () => {
    Object.defineProperty(document, 'cookie', {
      writable: true,
      configurable: true,
      value: 'foo=bar; csrftoken=abc123; baz=qux',
    });
    const fetchFn = mockFetch({ ok: true, status: 200, json: async () => ({}) });

    await apiClient('/api/thing');

    const headers = (fetchFn.mock.calls[0][1] as RequestInit).headers as Record<string, string>;
    expect(headers['X-CSRFToken']).toBe('abc123');
  });

  it('sets Content-Type application/json by default but not for FormData', async () => {
    const fetchFn = mockFetch({ ok: true, status: 200, json: async () => ({}) });

    await apiClient('/api/a');
    let headers = (fetchFn.mock.calls[0][1] as RequestInit).headers as Record<string, string>;
    expect(headers['Content-Type']).toBe('application/json');

    await apiClient('/api/b', { isFormData: true });
    headers = (fetchFn.mock.calls[1][1] as RequestInit).headers as Record<string, string>;
    expect(headers['Content-Type']).toBeUndefined();
  });

  it('attaches a Firebase bearer token when a user is signed in', async () => {
    (auth as { currentUser: unknown }).currentUser = {
      getIdToken: vi.fn().mockResolvedValue('fb-token'),
    };
    const fetchFn = mockFetch({ ok: true, status: 200, json: async () => ({}) });

    await apiClient('/api/thing');

    const headers = (fetchFn.mock.calls[0][1] as RequestInit).headers as Record<string, string>;
    expect(headers['Authorization']).toBe('Bearer fb-token');
  });

  it('applies personalization visual_config from the response meta', async () => {
    const visualConfig = { theme: 'dark' };
    mockFetch({
      ok: true,
      status: 200,
      json: async () => ({ meta: { visual_config: visualConfig } }),
    });

    await apiClient('/api/thing');

    expect(usePersonalizationStore.getState().updateConfig).toHaveBeenCalledWith(visualConfig);
  });

  it('does not call updateConfig when no visual_config is present', async () => {
    mockFetch({ ok: true, status: 200, json: async () => ({ data: 1 }) });
    await apiClient('/api/thing');
    expect(useToastStore.getState().addToast).not.toHaveBeenCalled();
    expect(updateConfig).not.toHaveBeenCalled();
  });
});

describe('apiClient — un corps FormData ne doit jamais partir en application/json', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    (auth as unknown as { currentUser: null }).currentUser = null;
  });

  // Cinq appels de labs envoyaient un `FormData` avec `headers: {}` mais sans
  // `isFormData: true` : `VideoLabPage:43`, `SpatialLabPage:54` et `:73`,
  // `SoundscapeLabPage:33`, `MangaVoicePage:90`. `apiClient` posait alors
  // `Content-Type: application/json`, ce qui EMPÊCHE le navigateur d'ajouter la
  // frontière multipart — Django reçoit un fichier vide et rend 400. Ce sont
  // précisément des labs que le README classe « not currently functional in
  // the browser ».
  //
  // Le drapeau est conservé pour les appels qui le posent, mais il ne doit plus
  // être la SEULE protection : l'oublier est une faute silencieuse, et elle a
  // été commise cinq fois sur six.
  it('omet Content-Type quand le corps est un FormData, même sans le drapeau', async () => {
    mockFetch({ ok: true, status: 200, json: async () => ({}) });
    const body = new FormData();
    body.append('video_file', new Blob(['x']), 'v.mp4');

    await apiClient('/api/v1/labs/video/', { method: 'POST', body, headers: {} });

    const headers = (global.fetch as unknown as ReturnType<typeof vi.fn>).mock.calls[0][1]
      .headers as Record<string, string>;
    expect(headers['Content-Type']).toBeUndefined();
  });

  it('pose toujours Content-Type: application/json pour un corps JSON', async () => {
    mockFetch({ ok: true, status: 200, json: async () => ({}) });

    await apiClient('/api/thing', { method: 'POST', body: JSON.stringify({ a: 1 }) });

    const headers = (global.fetch as unknown as ReturnType<typeof vi.fn>).mock.calls[0][1]
      .headers as Record<string, string>;
    expect(headers['Content-Type']).toBe('application/json');
  });
  it('expose la clé technique du corps en `error.code`', async () => {
    mockFetch({ ok: false, status: 503, json: async () => ({ error: 'warming_up' }) });

    await expect(
      apiClient('/api/v1/labs/manga-lab/clean/', { skipToast: true }),
    ).rejects.toMatchObject({ status: 503, code: 'warming_up' });
  });

  it('émet `animetix:charged` après un appel facturé réussi, et seulement là', async () => {
    // Le solde de la barre suit : 18 vues prélèvent des Bx, 4 pages seulement
    // rafraîchissaient l'utilisateur (mesuré en prod le 2026-09-18).
    const charged = vi.fn();
    window.addEventListener('animetix:charged', charged);
    try {
      mockFetch({ ok: true, status: 200, json: async () => ({ status: 'success' }) });
      await apiClient('/api/v1/labs/manga-lab/clean/', { method: 'POST' });
      expect(charged).toHaveBeenCalledTimes(1);

      await apiClient('/api/v1/labs/availability/'); // GET : ne facture pas
      await apiClient('/api/v1/explore/', { method: 'POST' }); // hors des routes facturées
      expect(charged).toHaveBeenCalledTimes(1);
    } finally {
      window.removeEventListener('animetix:charged', charged);
    }
  });

  describe('appel long en flux (`long: true`)', () => {
    // Le serveur (`@long_call`) répond en SSE : `: open`, des battements, puis
    // UN événement `result` qui porte le statut et le corps de la vue. Le
    // domaine coupe une requête muette à 125 s ; un flux qui bat passe.
    const stream = (chunks: string[]) =>
      new ReadableStream<Uint8Array>({
        start(controller) {
          for (const c of chunks) controller.enqueue(new TextEncoder().encode(c));
          controller.close();
        },
      });
    const mockStream = (chunks: string[]) =>
      mockFetch({
        ok: true,
        status: 200,
        json: async () => null,
        headers: new Headers({ 'Content-Type': 'text/event-stream' }),
        body: stream(chunks),
      } as FetchResponse);

    it('annonce le flux ET le JSON, et rend le corps du résultat', async () => {
      const fetchFn = mockStream([
        ': open\n\n',
        ': keepalive\n\n',
        'event: result\ndata: {"status": 200, "body": {"image": "AAA="}}\n\n',
      ]);
      const data = await apiClient('/api/v1/labs/manga-lab/clean/', {
        method: 'POST',
        long: true,
      });
      expect(data).toEqual({ image: 'AAA=' });
      const headers = fetchFn.mock.calls[0][1].headers as Record<string, string>;
      expect(headers['Accept']).toBe('text/event-stream, application/json;q=0.9');
    });

    it('rejoint le chemin ordinaire : `animetix:charged` sur un succès facturé', async () => {
      const charged = vi.fn();
      window.addEventListener('animetix:charged', charged);
      try {
        mockStream(['event: result\ndata: {"status": 200, "body": {"ok": true}}\n\n']);
        await apiClient('/api/v1/labs/spatial/depth/', { method: 'POST', long: true });
        expect(charged).toHaveBeenCalledTimes(1);
      } finally {
        window.removeEventListener('animetix:charged', charged);
      }
    });

    it("une erreur dans l'événement final garde statut, code, message et toast", async () => {
      mockStream([
        ': open\n\n',
        'event: result\ndata: {"status": 503, "body": {"error": "budget_exceeded", "message": "Trop long. Rien débité."}}\n\n',
      ]);
      await expect(
        apiClient('/api/v1/labs/tot/', { method: 'POST', long: true }),
      ).rejects.toMatchObject({
        status: 503,
        code: 'budget_exceeded',
        message: 'Trop long. Rien débité.',
      });
      expect(useToastStore.getState().addToast).toHaveBeenCalledWith(
        'Trop long. Rien débité.',
        'error',
      );
    });

    it('un événement `result` coupé en deux morceaux est recollé', async () => {
      mockStream(['event: result\ndata: {"status": 200, "bo', 'dy": {"n": 1}}\n\n']);
      await expect(apiClient('/api/v1/labs/tot/', { method: 'POST', long: true })).resolves.toEqual(
        { n: 1 },
      );
    });

    it('un flux qui se termine sans résultat est une erreur réseau, pas un succès vide', async () => {
      mockStream([': open\n\n', ': keepalive\n\n']);
      await expect(
        apiClient('/api/v1/labs/tot/', { method: 'POST', long: true, skipToast: true }),
      ).rejects.toBeInstanceOf(TypeError);
    });

    it("une réponse qui n'est pas un flux (401, 402 avant la vue) suit le chemin normal", async () => {
      mockFetch({ ok: false, status: 402, json: async () => ({ error: 'insufficient_funds' }) });
      await expect(
        apiClient('/api/v1/labs/tot/', { method: 'POST', long: true, skipToast: true }),
      ).rejects.toMatchObject({ status: 402, code: 'insufficient_funds' });
    });
  });
});
