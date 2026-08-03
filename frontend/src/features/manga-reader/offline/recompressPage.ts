// frontend/src/features/manga-reader/offline/recompressPage.ts
import { QUALITY_PRESETS, type QualityPreset } from './qualityPresets';

const OUTPUT_TYPE = 'image/webp';

/** Plancher de vraisemblance, exprimé en OCTETS PAR PIXEL DE SORTIE.
 *
 *  Pourquoi un budget par pixel et NON un ratio de la taille d'origine : un
 *  ratio punit précisément les compressions les plus rentables. Une page PNG de
 *  2400 × 3600 (3 à 8 Mo) ramenée à 1200 px en WebP q0.6 tombe couramment vers
 *  100–250 Ko, soit ~3 % de l'original ; un plancher à 5 % la rejetterait, on
 *  garderait l'original et l'utilisateur perdrait 97 % d'économie sans aucun
 *  signal — l'inverse exact du but de la fonctionnalité.
 *
 *  Le poids d'un canvas non alloué, lui, ne dépend pas de l'original : c'est du
 *  transparent, quelques Ko QUELLE QUE SOIT la surface (~0,001 o/px). Une page
 *  réellement dessinée, elle, coûte un budget d'octets à peu près proportionnel
 *  à ses pixels. La grandeur qui sépare les deux est donc l'octet par pixel.
 *
 *  Calibrage sur le corpus réel :
 *    - bande verticale 1200 × 13527 (16,2 Mpx) → 1,98 Mo, soit 0,122 o/px
 *    - page normale    1200 ×   940 (1,13 Mpx) → 0,20 Mo, soit 0,177 o/px
 *  0,01 o/px se place dix fois sous le plus bas légitime mesuré et dix fois
 *  au-dessus du transparent : deux ordres de grandeur séparent les deux
 *  populations, le seuil n'a pas besoin d'être fin. Voir `recompressPage`. */
const MIN_BYTES_PER_OUTPUT_PIXEL = 0.01;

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
    // `looksDrawn`). Le budget se calcule sur les dimensions de SORTIE, après
    // plafonnement : c'est la surface réellement encodée qui dit combien
    // d'octets une page dessinée devrait peser. L'asymétrie décide du seuil :
    // un faux positif ne coûte que l'économie, un faux négatif détruit du
    // contenu — mais un seuil trop haut coûte l'économie sur TOUT le corpus,
    // d'où un plancher volontairement bas (cf. MIN_BYTES_PER_OUTPUT_PIXEL).
    if (encoded.size < width * height * MIN_BYTES_PER_OUTPUT_PIXEL) return blob;
    // Règle distincte, et toujours juste : la fonctionnalité ne doit jamais
    // COÛTER de la place. Certaines pages regrossissent en ré-encodant.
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
