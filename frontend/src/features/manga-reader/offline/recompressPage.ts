// frontend/src/features/manga-reader/offline/recompressPage.ts
import { QUALITY_PRESETS, type QualityPreset } from './qualityPresets';

const OUTPUT_TYPE = 'image/webp';

/** Un ré-encodage qui rend moins de 5 % de l'original n'est pas une
 *  compression : c'est une page perdue. Voir `recompressPage`. */
const MIN_PLAUSIBLE_RATIO = 0.05;

type AnyContext2D = CanvasRenderingContext2D | OffscreenCanvasRenderingContext2D;

/** Vérifie que `drawImage` a réellement peint quelque chose.
 *
 *  Ce qu'on cherche à empêcher : au-delà d'une certaine surface (~16,7 Mpx sur
 *  iOS), WebKit n'alloue pas le backing store du canvas. `drawImage` ne dessine
 *  alors RIEN et ne jette pas ; l'encodeur produit quelques Ko de transparent,
 *  qui battent la taille de l'original et l'écrasent en base — or l'original a
 *  déjà été supprimé par `downloadChapter`. Le chapitre paraît téléchargé et se
 *  lit en pages blanches. Un canvas non alloué se reconnaît à son alpha nul,
 *  alors qu'une page JPEG/PNG dessinée est opaque (alpha 255).
 *
 *  L'échantillonnage est volontairement clairsemé (centre + quart + trois
 *  quarts de la hauteur) : sur une bande verticale, une seule sonde pourrait
 *  tomber sur une gouttière blanche, et lire tout le buffer coûterait la
 *  mémoire qu'on essaie justement d'économiser. */
function looksDrawn(context: AnyContext2D, width: number, height: number): boolean {
  // `getImageData` jette sur un canvas « tainted » et peut manquer d'une
  // implémentation exotique : dans le doute on n'accuse pas, le plancher de
  // taille de `recompressPage` reste le second filet.
  const reader = context as {
    getImageData?: (x: number, y: number, w: number, h: number) => { data: ArrayLike<number> };
  };
  if (typeof reader.getImageData !== 'function') return true;
  // `bind` et non un appel direct : détachée de son contexte, la méthode native
  // jette « Illegal invocation », ce que le catch prendrait pour un doute.
  const readPixel = reader.getImageData.bind(context);
  try {
    const x = Math.min(width - 1, Math.floor(width / 2));
    const ys = [height / 2, height / 4, (height * 3) / 4].map((y) =>
      Math.min(height - 1, Math.max(0, Math.floor(y))),
    );
    return ys.some((y) => readPixel(x, y, 1, 1).data[3] !== 0);
  } catch {
    return true;
  }
}

/** Jette si le canvas est resté vide, pour que `recompressPage` reprenne sa
 *  sortie « rendre le blob d'origine ». */
function assertDrawn(context: AnyContext2D, width: number, height: number): void {
  if (!looksDrawn(context, width, height)) {
    throw new Error('canvas non alloué : le dessin est resté transparent');
  }
}

/** Encode un bitmap aux dimensions demandées. `OffscreenCanvas.convertToBlob`
 *  est absent avant Safari 16.4 ; le repli passe par un canvas du DOM. */
async function encode(
  bitmap: ImageBitmap,
  width: number,
  height: number,
  quality: number,
): Promise<Blob> {
  if (typeof OffscreenCanvas !== 'undefined' && 'convertToBlob' in OffscreenCanvas.prototype) {
    const canvas = new OffscreenCanvas(width, height);
    const context = canvas.getContext('2d');
    if (!context) throw new Error('contexte 2d indisponible');
    context.drawImage(bitmap, 0, 0, width, height);
    assertDrawn(context, width, height);
    return canvas.convertToBlob({ type: OUTPUT_TYPE, quality });
  }

  const canvas = document.createElement('canvas');
  try {
    canvas.width = width;
    canvas.height = height;
    const context = canvas.getContext('2d');
    if (!context) throw new Error('contexte 2d indisponible');
    context.drawImage(bitmap, 0, 0, width, height);
    assertDrawn(context, width, height);
    return await new Promise<Blob>((resolve, reject) => {
      canvas.toBlob(
        (blob) => (blob ? resolve(blob) : reject(new Error('toBlob a rendu null'))),
        OUTPUT_TYPE,
        quality,
      );
    });
  } finally {
    // Un canvas du DOM n'est pas collecté avec sa variable : il retient son
    // backing store (~94 Mo pour une bande de 1442 × 16254) tant que le GC ne
    // l'a pas vu, et plusieurs pages s'enchaînent sans respirer. Sur WebKit,
    // remettre les dimensions à zéro est le seul moyen fiable de le rendre.
    // Dans le `finally` : un chemin d'erreur fuit autant qu'un chemin nominal.
    canvas.width = 0;
    canvas.height = 0;
  }
}

/** Rend la version d'une page à écrire dans IndexedDB.
 *
 *  Ne jette JAMAIS : un téléchargement ne doit pas échouer parce que la
 *  compression a échoué. Chaque sortie non nominale rend le blob d'origine,
 *  c'est-à-dire exactement le comportement d'avant cette fonctionnalité. */
export async function recompressPage(blob: Blob, preset: QualityPreset): Promise<Blob> {
  const recipe = QUALITY_PRESETS[preset]?.recipe;
  // Sortie AVANT tout décodage : le preset par défaut ne coûte rien du tout.
  if (!recipe) return blob;

  let bitmap: ImageBitmap | undefined;
  try {
    bitmap = await createImageBitmap(blob);
    // Un plafond ne réduit que : une page plus étroite garde sa taille.
    const scale = bitmap.width > recipe.maxWidth ? recipe.maxWidth / bitmap.width : 1;
    const width = Math.max(1, Math.round(bitmap.width * scale));
    const height = Math.max(1, Math.round(bitmap.height * scale));
    const encoded = await encode(bitmap, width, height, recipe.quality);
    // Ce qu'on empêche ici : qu'une sortie quasi vide gagne la comparaison de
    // taille et remplace définitivement la page (l'original n'existe plus, cf.
    // `looksDrawn`). Aucune page de manga ne se ré-encode sous 5 % de son
    // poids ; un canvas non alloué, si. L'asymétrie décide : un faux positif
    // ne coûte que l'économie, un faux négatif détruit du contenu.
    if (encoded.size < blob.size * MIN_PLAUSIBLE_RATIO) return blob;
    return encoded.size < blob.size ? encoded : blob;
  } catch {
    return blob;
  } finally {
    // `close()` peut jeter (bitmap déjà fermé, implémentation exotique) ; une
    // exception ici ne doit pas remplacer la valeur déjà décidée par le
    // try/catch, sans quoi « ne jette JAMAIS » ne tiendrait plus.
    try {
      bitmap?.close();
    } catch {
      // Volontairement ignoré : la fermeture est un nettoyage, pas un résultat.
    }
  }
}
