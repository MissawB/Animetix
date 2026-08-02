// frontend/src/features/manga-reader/offline/recompressPage.ts
import { QUALITY_PRESETS, type QualityPreset } from './qualityPresets';

const OUTPUT_TYPE = 'image/webp';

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
    return canvas.convertToBlob({ type: OUTPUT_TYPE, quality });
  }

  const canvas = document.createElement('canvas');
  canvas.width = width;
  canvas.height = height;
  const context = canvas.getContext('2d');
  if (!context) throw new Error('contexte 2d indisponible');
  context.drawImage(bitmap, 0, 0, width, height);
  return new Promise<Blob>((resolve, reject) => {
    canvas.toBlob(
      (blob) => (blob ? resolve(blob) : reject(new Error('toBlob a rendu null'))),
      OUTPUT_TYPE,
      quality,
    );
  });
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
