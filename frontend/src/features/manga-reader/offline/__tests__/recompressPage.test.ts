import { describe, it, expect, vi, afterEach } from 'vitest';
import { recompressPage } from '../recompressPage';

/** 1 Mo : l'ordre de grandeur d'une vraie page de manga. Les fixtures ne
 *  peuvent plus être symboliques depuis que le plancher de vraisemblance se
 *  compte en octets PAR PIXEL DE SORTIE : une sortie de 200 octets pour un
 *  canvas de 800 × 1000 est du transparent, pas une compression. Tailles et
 *  dimensions doivent donc rester cohérentes entre elles. */
const ORIGINAL = new Blob(['x'.repeat(1_000_000)], { type: 'image/jpeg' });

/** Sortie « crédible » par défaut : 200 Ko, soit 0,25 o/px sur 800 × 1000 —
 *  du même ordre que les 0,12 à 0,18 o/px mesurés sur le corpus réel. */
const ENCODED_BYTES = 200_000;

function stubDecode(width: number, height: number) {
  vi.stubGlobal(
    'createImageBitmap',
    vi.fn(async () => ({ width, height, close: vi.fn() })),
  );
}

/** Alpha rendu par la sonde : une constante, ou une FONCTION du point sondé —
 *  sans quoi la logique multi-sondes de `looksDrawn` resterait intestable —,
 *  ou `'throws'` pour simuler un canvas « tainted ». */
type ProbeAlpha = number | 'throws' | ((x: number, y: number) => number);

interface FakeContext {
  drawImage: () => void;
  getImageData?: (x: number, y: number) => { data: ArrayLike<number> };
}

/** Faux contexte 2d dont la sonde dépend du point lu.
 *
 *  Deux détails sont porteurs, ne pas les « simplifier » :
 *  - les canaux R, G, B valent 0 (du noir opaque) : une lecture de `data[0]`
 *    au lieu de `data[3]` verrait donc « rien de dessiné » et se ferait
 *    prendre par le test nominal ;
 *  - `getImageData` est une MÉTHODE d'objet, pas une fonction fléchée, et
 *    vérifie son receveur : détachée, elle jette « Illegal invocation »
 *    exactement comme la méthode native. C'est ce qui rend observable la
 *    disparition du `.bind(context)` côté source — sans elle, le `catch`
 *    répondrait « dessiné » et le garde-fou serait inerte en production
 *    pendant que la suite reste verte. */
function makeContext(pixelAlpha: ProbeAlpha): FakeContext {
  const context: FakeContext = {
    drawImage: vi.fn(),
    getImageData(x, y) {
      if (this !== context) throw new Error('Illegal invocation');
      if (pixelAlpha === 'throws') throw new Error('canvas tainted');
      const alpha = typeof pixelAlpha === 'function' ? pixelAlpha(x, y) : pixelAlpha;
      return { data: new Uint8ClampedArray([0, 0, 0, alpha]) };
    },
  };
  return context;
}

/** Faux encodeur. `drawn` reçoit les dimensions du canvas créé : c'est la
 *  seule preuve observable du redimensionnement, l'appel à `drawImage` étant
 *  interne.
 *
 *  `getImageData` : omis par défaut (le code doit alors se contenter du
 *  plancher de taille). `pixelAlpha` le fournit — 0 simule le canvas non
 *  alloué de WebKit, 255 une page opaque correctement dessinée, une fonction
 *  un alpha variable selon le point sondé (cf. `makeContext`). */
function stubEncode(
  outputBytes: number,
  drawn: { w?: number; h?: number } = {},
  pixelAlpha?: ProbeAlpha,
) {
  const context: FakeContext =
    pixelAlpha === undefined ? { drawImage: vi.fn() } : makeContext(pixelAlpha);
  class FakeOffscreenCanvas {
    constructor(
      public width: number,
      public height: number,
    ) {
      drawn.w = width;
      drawn.h = height;
    }
    getContext() {
      return context;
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
    stubEncode(ENCODED_BYTES);

    const result = await recompressPage(ORIGINAL, 'balanced');

    expect(result.size).toBe(ENCODED_BYTES);
    expect(result.type).toBe('image/webp');
  });

  it('caps the width and keeps the aspect ratio', async () => {
    stubDecode(2400, 1200);
    const drawn: { w?: number; h?: number } = {};
    stubEncode(ENCODED_BYTES, drawn);

    await recompressPage(ORIGINAL, 'compact'); // plafond 1200 px

    expect(drawn.w).toBe(1200);
    expect(drawn.h).toBe(600);
  });

  it('never enlarges a page narrower than the cap', async () => {
    stubDecode(800, 1000);
    const drawn: { w?: number; h?: number } = {};
    stubEncode(ENCODED_BYTES, drawn);

    await recompressPage(ORIGINAL, 'compact');

    expect(drawn.w).toBe(800);
    expect(drawn.h).toBe(1000);
  });

  // Certaines pages regrossissent en ré-encodant. La fonctionnalité ne doit
  // jamais COÛTER de la place.
  it('keeps the original when the re-encoded page is larger', async () => {
    stubDecode(800, 1000);
    stubEncode(1_500_000);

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
      callback(new Blob(['z'.repeat(120_000)], { type: 'image/webp' })),
    );
    vi.spyOn(document, 'createElement').mockReturnValue({
      width: 0,
      height: 0,
      getContext: () => ({ drawImage: vi.fn() }),
      toBlob,
    } as unknown as HTMLCanvasElement);

    const result = await recompressPage(ORIGINAL, 'compact');

    expect(toBlob).toHaveBeenCalled();
    expect(result.size).toBe(120_000);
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
    stubEncode(ENCODED_BYTES);

    const result = await recompressPage(ORIGINAL, 'compact');

    expect(result.size).toBe(ENCODED_BYTES);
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
      callback(new Blob(['w'.repeat(90_000)], { type: 'image/webp' })),
    );
    vi.spyOn(document, 'createElement').mockReturnValue({
      width: 0,
      height: 0,
      getContext: () => ({ drawImage: vi.fn() }),
      toBlob,
    } as unknown as HTMLCanvasElement);

    const result = await recompressPage(ORIGINAL, 'compact');

    expect(toBlob).toHaveBeenCalled();
    expect(result.size).toBe(90_000);
  });

  // Le scénario qui a motivé le garde-fou : bande verticale de 1442 × 16254
  // (23,4 Mpx) sur iOS. WebKit n'alloue pas le backing store, `drawImage` ne
  // dessine rien SANS jeter, et l'encodeur rend du transparent — plus petit
  // que l'original, donc retenu, alors que l'original vient d'être supprimé.
  // La sortie fait ici 600 Ko, soit 0,026 o/px : au-dessus du plancher de
  // 0,01 o/px (2,5×) et sous l'original (1,7×). Seule la détection d'alpha
  // nul peut la refuser, le plancher de taille ne se déclenche pas.
  it('keeps the original when the canvas came back blank (nothing was drawn)', async () => {
    stubDecode(1442, 16254);
    stubEncode(600_000, {}, 0);

    const result = await recompressPage(ORIGINAL, 'balanced');

    expect(result).toBe(ORIGINAL);
  });

  // Cas nominal du garde-fou, et il en faut un : sans lui, `looksDrawn` peut
  // rendre `false` en dur (compression désactivée sur TOUT navigateur exposant
  // `getImageData`, Chrome compris) ou lire `data[0]` — le canal rouge, nul
  // ici — au lieu de `data[3]`, sans qu'aucun test ne bronche.
  it('keeps the re-encoded page when the canvas was really drawn', async () => {
    stubDecode(800, 1000);
    stubEncode(ENCODED_BYTES, {}, 255);

    const result = await recompressPage(ORIGINAL, 'compact');

    expect(result.size).toBe(ENCODED_BYTES);
    expect(result.type).toBe('image/webp');
  });

  // La justification même du design multi-sondes : sur une bande verticale, une
  // sonde isolée peut tomber dans une gouttière blanche. Trois sondes sont
  // lues (moitié, quart et trois quarts de la hauteur) et UNE SEULE opaque
  // suffit à conclure « dessiné ». Ici x = 400 et seule y = 750 est opaque :
  // un `.every`, ou une sonde unique au centre, rejetterait la page.
  it('keeps the page when a single probe out of three is opaque', async () => {
    stubDecode(800, 1000);
    stubEncode(ENCODED_BYTES, {}, (_x, y) => (y === 750 ? 255 : 0));

    const result = await recompressPage(ORIGINAL, 'compact');

    expect(result.size).toBe(ENCODED_BYTES);
    expect(result.type).toBe('image/webp');
  });

  // Second filet, indépendant du premier : ici le dessin a bien eu lieu
  // (alpha 255) mais la sortie ne pèse que 2 Ko pour 800 000 pixels, soit
  // 0,0025 o/px — l'ordre de grandeur du transparent, quatre fois sous le
  // plancher. On préfère perdre l'économie que la page.
  it('keeps the original when the result is implausibly small', async () => {
    stubDecode(800, 1000);
    stubEncode(2_000, {}, 255);

    const result = await recompressPage(ORIGINAL, 'compact');

    expect(result).toBe(ORIGINAL);
  });

  // Le pendant du test précédent, et la raison pour laquelle le plancher se
  // compte en octets par pixel et non en pourcentage de l'original : une page
  // PNG de 2400 × 3600 ramenée à 1200 px rend couramment 100 Ko, soit 3 % du
  // fichier de départ. Un plancher à 5 % rejetterait cette compression-là,
  // c'est-à-dire exactement la plus rentable du corpus.
  it('keeps a legitimate compression down to 3% of the original', async () => {
    const heavyPng = new Blob(['x'.repeat(3_000_000)], { type: 'image/png' });
    stubDecode(2400, 3600); // 'compact' → 1200 × 1800, soit 2,16 Mpx
    stubEncode(100_000, {}, 255); // 0,046 o/px : crédible, mais 3,3 % du PNG

    const result = await recompressPage(heavyPng, 'compact');

    expect(result.size).toBe(100_000);
    expect(result.type).toBe('image/webp');
  });

  // Le budget se mesure sur la surface de SORTIE, pas sur celle de la source :
  // c'est la première qui est encodée. Ici la source fait 24 Mpx et la sortie
  // 2,16 Mpx après plafonnement — un plancher calculé sur la source exigerait
  // 240 Ko et rejetterait une sortie de 60 Ko pourtant crédible (0,028 o/px).
  it('measures the plausibility floor on the output surface, not the source one', async () => {
    stubDecode(4000, 6000); // 'compact' → 1200 × 1800
    stubEncode(60_000, {}, 255);

    const result = await recompressPage(ORIGINAL, 'compact');

    expect(result.size).toBe(60_000);
    expect(result.type).toBe('image/webp');
  });

  // `getImageData` jette sur un canvas « tainted ». Le contrat « ne jette
  // JAMAIS » tient, mais surtout : un doute ne doit pas désactiver la
  // compression sur une plateforme qui, elle, sait la faire.
  it('still recompresses when the drawing check cannot run', async () => {
    stubDecode(800, 1000);
    stubEncode(ENCODED_BYTES, {}, 'throws');

    const result = await recompressPage(ORIGINAL, 'compact');

    expect(result.size).toBe(ENCODED_BYTES);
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
      callback(new Blob(['z'.repeat(ENCODED_BYTES)], { type: 'image/webp' })),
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
