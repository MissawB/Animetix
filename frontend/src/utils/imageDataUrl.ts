/**
 * Construit une data URL en DÉDUISANT le type de l'image, au lieu de le
 * déclarer en dur.
 *
 * Trois appels posaient `data:image/png;base64,${...}` alors que tous les
 * producteurs backend mesurés enregistrent en **JPEG** (`image_gen_mixin.py`
 * fait `image.save(buffered, format="JPEG")` sur ses trois chemins). Ça
 * s'affiche quand même — les navigateurs reniflent le contenu — mais le type
 * déclaré est faux, et il sert ailleurs : un « enregistrer l'image sous »
 * produit un `.png` contenant du JPEG, et tout consommateur qui fait confiance
 * à l'en-tête est induit en erreur.
 *
 * La signature est lue sur le base64 lui-même : ses premiers caractères
 * encodent les premiers octets du fichier, donc aucun décodage n'est
 * nécessaire.
 */

/** Préfixes base64 des entêtes de fichiers, du plus spécifique au plus court. */
const SIGNATURES: ReadonlyArray<readonly [string, string]> = [
  ['iVBORw0KGgo', 'image/png'], // 89 50 4E 47 0D 0A 1A 0A
  ['/9j/', 'image/jpeg'], // FF D8 FF
  ['UklGR', 'image/webp'], // "RIFF"
  ['R0lGOD', 'image/gif'], // "GIF8"
];

/**
 * Type par défaut quand la signature n'est pas reconnue.
 *
 * JPEG et non PNG, délibérément : c'est le seul format que la production
 * produit réellement. Retomber sur PNG reproduirait exactement le défaut que
 * ce module corrige.
 */
const DEFAUT = 'image/jpeg';

export const imageDataUrl = (base64: string): string => {
  // Une charge utile vide donnerait `data:image/jpeg;base64,` — une image
  // cassée affichée comme si elle était valide.
  if (!base64) return '';

  // Certains adaptateurs rendent déjà une data URL complète. La repréfixer
  // produirait `data:image/png;base64,data:image/jpeg;base64,...`, le défaut
  // corrigé côté backend le 2026-09-08.
  if (base64.startsWith('data:')) return base64;

  const type = SIGNATURES.find(([prefixe]) => base64.startsWith(prefixe))?.[1] ?? DEFAUT;
  return `data:${type};base64,${base64}`;
};
