/** Le préfixe « Vol.11 Ch.93 - » que beaucoup de sources collent au titre.
 *
 *  Rendu tel quel, il répète la colonne de numéros à chaque ligne : « 93 |
 *  Vol.11 Ch.93 - Films pourris et toi ». Le tome, lui, n'est affiché nulle
 *  part ailleurs — c'est le seul renseignement neuf du préfixe.
 */

export interface TitreChapitre {
  /** Le tome, s'il a été lu de façon certaine. Sinon `null`. */
  volume: string | null;
  /** Le titre débarrassé du préfixe, ou le titre d'origine intact. */
  titre: string;
}

const PREFIXE = /^\s*(?:vol\.?\s*([\d.]+)\s+)?ch(?:apter|apitre)?\.?\s*([\d.]+)\s*[-–—:]\s*(.+)$/i;

/** Tolérance de comparaison : les numéros sont des flottants (chapitres .5). */
const EPSILON = 0.01;

/**
 * Sépare le tome du titre, SANS JAMAIS perdre de texte.
 *
 * Le préfixe n'est retiré que si le numéro qu'il annonce est bien celui de la
 * ligne. Les 106 sources n'écrivent pas toutes pareil : au moindre doute on
 * rend le titre d'origine, quitte à le laisser redondant. Masquer du texte sur
 * une lecture approximative coûterait plus cher que la répétition.
 */
export function decouperTitre(titre: string, numero: number): TitreChapitre {
  const trouve = PREFIXE.exec(titre ?? '');
  if (!trouve) return { volume: null, titre };

  const [, tome, numeroLu, reste] = trouve;
  const annonce = Number.parseFloat(numeroLu);
  if (!Number.isFinite(annonce) || Math.abs(annonce - numero) > EPSILON) {
    return { volume: null, titre };
  }

  const propre = reste.trim();
  if (!propre) return { volume: null, titre };

  return { volume: tome ? `T.${tome}` : null, titre: propre };
}
