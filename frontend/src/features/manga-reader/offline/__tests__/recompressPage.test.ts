import { describe, it, expect, vi, afterEach } from 'vitest';
import { recompressPage } from '../recompressPage';

/** 1000 octets : chaque test compare la taille du résultat à celle-ci. */
const ORIGINAL = new Blob(['x'.repeat(1000)], { type: 'image/jpeg' });

function stubDecode(width: number, height: number) {
  vi.stubGlobal(
    'createImageBitmap',
    vi.fn(async () => ({ width, height, close: vi.fn() })),
  );
}

/** Faux encodeur. `drawn` reçoit les dimensions du canvas créé : c'est la
 *  seule preuve observable du redimensionnement, l'appel à `drawImage` étant
 *  interne.
 *
 *  `getImageData` : omis par défaut (le code doit alors se contenter du
 *  plancher de taille). `pixelAlpha` le fournit — 0 simule le canvas non
 *  alloué de WebKit, 255 une page opaque correctement dessinée. */
function stubEncode(
  outputBytes: number,
  drawn: { w?: number; h?: number } = {},
  pixelAlpha?: number | 'throws',
) {
  const getImageData =
    pixelAlpha === undefined
      ? undefined
      : pixelAlpha === 'throws'
        ? () => {
            throw new Error('canvas tainted');
          }
        : () => ({ data: new Uint8ClampedArray([0, 0, 0, pixelAlpha]) });
  class FakeOffscreenCanvas {
    constructor(
      public width: number,
      public height: number,
    ) {
      drawn.w = width;
      drawn.h = height;
    }
    getContext() {
      return getImageData ? { drawImage: vi.fn(), getImageData } : { drawImage: vi.fn() };
    }
    async convertToBlob() {
      return new Blob(['y'.repeat(outputBytes)], { type: 'image/webp' });
    }
  }
  vi.stubGlobal('OffscreenCanvas', FakeOffscreenCanvas);
}

describe('recompressPage', () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  // Le preset par défaut ne doit rien COÛTER, pas seulement ne rien perdre :
  // décoder puis jeter le résultat serait invisible aux yeux d'un test qui ne
  // regarderait que la valeur rendue.
  it('returns the very same blob and never decodes for the original preset', async () => {
    const decode = vi.fn();
    vi.stubGlobal('createImageBitmap', decode);

    const result = await recompressPage(ORIGINAL, 'original');

    expect(result).toBe(ORIGINAL);
    expect(decode).not.toHaveBeenCalled();
  });

  it('re-encodes to webp when the result is smaller', async () => {
    stubDecode(800, 1000);
    stubEncode(200);

    const result = await recompressPage(ORIGINAL, 'balanced');

    expect(result.size).toBe(200);
    expect(result.type).toBe('image/webp');
  });

  it('caps the width and keeps the aspect ratio', async () => {
    stubDecode(2400, 1200);
    const drawn: { w?: number; h?: number } = {};
    stubEncode(100, drawn);

    await recompressPage(ORIGINAL, 'compact'); // plafond 1200 px

    expect(drawn.w).toBe(1200);
    expect(drawn.h).toBe(600);
  });

  it('never enlarges a page narrower than the cap', async () => {
    stubDecode(800, 1000);
    const drawn: { w?: number; h?: number } = {};
    stubEncode(100, drawn);

    await recompressPage(ORIGINAL, 'compact');

    expect(drawn.w).toBe(800);
    expect(drawn.h).toBe(1000);
  });

  // Certaines pages regrossissent en ré-encodant. La fonctionnalité ne doit
  // jamais COÛTER de la place.
  it('keeps the original when the re-encoded page is larger', async () => {
    stubDecode(800, 1000);
    stubEncode(5000);

    const result = await recompressPage(ORIGINAL, 'compact');

    expect(result).toBe(ORIGINAL);
  });

  it('keeps the original when the page cannot be decoded', async () => {
    vi.stubGlobal(
      'createImageBitmap',
      vi.fn(async () => {
        throw new Error('format non géré');
      }),
    );

    const result = await recompressPage(ORIGINAL, 'compact');

    expect(result).toBe(ORIGINAL);
  });

  it('falls back to a DOM canvas when OffscreenCanvas is unavailable', async () => {
    stubDecode(800, 1000);
    vi.stubGlobal('OffscreenCanvas', undefined);
    const toBlob = vi.fn((callback: (blob: Blob) => void) =>
      callback(new Blob(['z'.repeat(50)], { type: 'image/webp' })),
    );
    vi.spyOn(document, 'createElement').mockReturnValue({
      width: 0,
      height: 0,
      getContext: () => ({ drawImage: vi.fn() }),
      toBlob,
    } as unknown as HTMLCanvasElement);

    const result = await recompressPage(ORIGINAL, 'compact');

    expect(toBlob).toHaveBeenCalled();
    expect(result.size).toBe(50);
  });

  // Le contrat est « ne jette JAMAIS » : même un nettoyage (close()) qui
  // jette ne doit pas faire rejeter la promesse rendue à l'appelant.
  it('still resolves with a blob when bitmap.close() throws', async () => {
    vi.stubGlobal(
      'createImageBitmap',
      vi.fn(async () => ({
        width: 800,
        height: 1000,
        close: vi.fn(() => {
          throw new Error('bitmap déjà fermé');
        }),
      })),
    );
    stubEncode(200);

    const result = await recompressPage(ORIGINAL, 'compact');

    expect(result.size).toBe(200);
    expect(result.type).toBe('image/webp');
  });

  // Safari < 16.4 expose `OffscreenCanvas` mais sans `convertToBlob` sur son
  // prototype : une condition réduite à `typeof OffscreenCanvas !==
  // 'undefined'` emprunterait à tort la voie OffscreenCanvas et jetterait.
  it('falls back to a DOM canvas when OffscreenCanvas lacks convertToBlob', async () => {
    stubDecode(800, 1000);
    class OffscreenCanvasWithoutConvertToBlob {
      constructor(
        public width: number,
        public height: number,
      ) {}
      getContext() {
        return { drawImage: vi.fn() };
      }
    }
    vi.stubGlobal('OffscreenCanvas', OffscreenCanvasWithoutConvertToBlob);
    const toBlob = vi.fn((callback: (blob: Blob) => void) =>
      callback(new Blob(['w'.repeat(60)], { type: 'image/webp' })),
    );
    vi.spyOn(document, 'createElement').mockReturnValue({
      width: 0,
      height: 0,
      getContext: () => ({ drawImage: vi.fn() }),
      toBlob,
    } as unknown as HTMLCanvasElement);

    const result = await recompressPage(ORIGINAL, 'compact');

    expect(toBlob).toHaveBeenCalled();
    expect(result.size).toBe(60);
  });

  // Le scénario qui a motivé le garde-fou : bande verticale de 1442 × 16254
  // (23,4 Mpx) sur iOS. WebKit n'alloue pas le backing store, `drawImage` ne
  // dessine rien SANS jeter, et l'encodeur rend du transparent — plus petit
  // que l'original, donc retenu, alors que l'original vient d'être supprimé.
  // La sortie fait ici 300 octets (30 % de l'original) : seule la détection
  // d'alpha nul peut la refuser, le plancher de taille ne se déclenche pas.
  it('keeps the original when the canvas came back blank (nothing was drawn)', async () => {
    stubDecode(1442, 16254);
    stubEncode(300, {}, 0);

    const result = await recompressPage(ORIGINAL, 'balanced');

    expect(result).toBe(ORIGINAL);
  });

  // Second filet, indépendant du premier : ici le dessin a bien eu lieu
  // (alpha 255) mais la sortie ne pèse que 2 % de l'original. Aucune page ne
  // se ré-encode aussi bas ; on préfère perdre l'économie que la page.
  it('keeps the original when the result is implausibly small', async () => {
    stubDecode(800, 1000);
    stubEncode(20, {}, 255);

    const result = await recompressPage(ORIGINAL, 'compact');

    expect(result).toBe(ORIGINAL);
  });

  // `getImageData` jette sur un canvas « tainted ». Le contrat « ne jette
  // JAMAIS » tient, mais surtout : un doute ne doit pas désactiver la
  // compression sur une plateforme qui, elle, sait la faire.
  it('still recompresses when the drawing check cannot run', async () => {
    stubDecode(800, 1000);
    stubEncode(200, {}, 'throws');

    const result = await recompressPage(ORIGINAL, 'compact');

    expect(result.size).toBe(200);
    expect(result.type).toBe('image/webp');
  });

  // Un canvas du DOM garde son backing store (~94 Mo pour une bande verticale)
  // tant que ses dimensions ne sont pas remises à zéro ; plusieurs pages
  // s'enchaînent sans respirer. Le chemin d'erreur fuit autant que le nominal.
  it('releases the fallback DOM canvas on both the happy and the failing path', async () => {
    stubDecode(800, 1000);
    vi.stubGlobal('OffscreenCanvas', undefined);
    const makeCanvas = (toBlob: unknown) =>
      ({
        width: 0,
        height: 0,
        getContext: () => ({ drawImage: vi.fn() }),
        toBlob,
      }) as unknown as HTMLCanvasElement;

    const ok = makeCanvas((callback: (blob: Blob) => void) =>
      callback(new Blob(['z'.repeat(500)], { type: 'image/webp' })),
    );
    vi.spyOn(document, 'createElement').mockReturnValue(ok);
    await recompressPage(ORIGINAL, 'compact');
    expect([ok.width, ok.height]).toEqual([0, 0]);

    const broken = makeCanvas(() => {
      throw new Error('toBlob a explosé');
    });
    vi.spyOn(document, 'createElement').mockReturnValue(broken);
    // 800 px de large : le canvas est bien créé aux dimensions de la page,
    // donc des zéros à l'arrivée ne peuvent venir que de la libération.
    expect(await recompressPage(ORIGINAL, 'compact')).toBe(ORIGINAL);
    expect([broken.width, broken.height]).toEqual([0, 0]);
  });
});
