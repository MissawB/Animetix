/** Le bouton « Scanner » et la soumission au clavier doivent bloquer AUX MÊMES
 *  moments. Deux copies de la condition ont déjà divergé une fois : le bouton
 *  se désactivait aussi sur `loadingMangas`, la soumission non. Pendant les
 *  ~3,4 s de chargement du catalogue mono-source, cocher la case puis cliquer
 *  « Scanner » perdait donc le clic (bouton grisé, aucune requête, rien pour la
 *  rejouer) alors qu'Entrée, à la même seconde, lançait bien l'éventail — et le
 *  bouton affichait le spinner par-dessus, annonçant une recherche en cours qui
 *  n'existait pas. Un seul prédicat, importé des deux côtés, ferme la porte.
 */
export interface SearchSubmitState {
  globalSearch: boolean;
  loadingSources: boolean;
  sourceCount: number;
  loadingMangas: boolean;
}

export function isSearchSubmitBlocked({
  globalSearch,
  loadingSources,
  sourceCount,
  loadingMangas,
}: SearchSubmitState): boolean {
  // `loadingMangas` décrit le catalogue MONO-source en cours de chargement : il
  // n'a rien à bloquer en multi-source, où l'éventail ne le consomme pas.
  // Ce qui compte ici, c'est la liste des sources : lancer l'éventail sur un
  // tableau vide ne peuple jamais aucune section et rien ne le relance à
  // l'arrivée des sources — une impasse pour l'utilisateur.
  if (globalSearch) return loadingSources || sourceCount === 0;
  return loadingMangas;
}
