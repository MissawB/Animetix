/** Le bouton « Scanner » et la soumission au clavier (Entrée) NE bloquent PAS
 *  aux mêmes moments, et c'est volontaire — voir le détail par décision plus
 *  bas. Une première unification les avait fait bloquer identiquement sur
 *  `loadingMangas` (le chargement du catalogue MONO-source), ce qui a réglé
 *  un bug (le bouton perdait des clics en multi-source) en en créant un autre,
 *  en miroir : Entrée en mono-source, pendant les ~3,4 s de chargement du
 *  catalogue au montage, ne lançait plus rien — et rien ne le rejouait,
 *  puisqu'aucun état de chargement ne « rappelle » la soumission clavier une
 *  fois le catalogue prêt. Avant la branche qui a introduit ce fichier, la
 *  soumission clavier mono-source ne connaissait AUCUN garde ; c'est ce
 *  comportement qu'il faut préserver.
 *
 *  Un seul endroit décide donc de la règle MULTI-source (`isGlobalSearchBlocked`
 *  ci-dessous) : lancer l'éventail sur une liste de sources vide ou encore en
 *  chargement ne peuplerait aucune section, et rien ne le relancerait à
 *  l'arrivée des sources — c'est elle, et seulement elle, que les deux
 *  décisions ci-dessous partagent, pour ne pas revivre la première
 *  divergence (bouton et soumission qui réécrivaient chacun leur copie de
 *  cette même condition).
 */
export interface SearchSubmitState {
  globalSearch: boolean;
  loadingSources: boolean;
  sourceCount: number;
  loadingMangas: boolean;
}

function isGlobalSearchBlocked({
  loadingSources,
  sourceCount,
}: Pick<SearchSubmitState, 'loadingSources' | 'sourceCount'>): boolean {
  return loadingSources || sourceCount === 0;
}

/** Ce qui désactive le bouton « Scanner ». En mono-source, `loadingMangas` :
 *  c'était déjà son comportement avant l'unification, et son spinner (voir
 *  CatalogToolbar) rend le signal honnête — un clic pendant le chargement du
 *  catalogue serait de toute façon redondant avec la requête déjà en vol. En
 *  multi-source, la règle partagée ci-dessus.
 */
export function isSearchButtonDisabled(state: SearchSubmitState): boolean {
  if (state.globalSearch) return isGlobalSearchBlocked(state);
  return state.loadingMangas;
}

/** Ce qui bloque la soumission au clavier (Entrée dans le champ). En
 *  mono-source : RIEN, volontairement — `loadingMangas` n'y décrit qu'un
 *  chargement DÉJÀ en vol (celui du montage ou d'une recherche précédente),
 *  pas une raison d'interdire d'en lancer une nouvelle ; `fetchMangas` sait
 *  très bien remplacer une réponse en attente par la suivante. Bloquer ici
 *  reproduirait, en miroir, le bug d'origine : plus de requête ET plus aucun
 *  moyen de la rejouer, cette fois pour l'utilisateur qui tape au clavier
 *  plutôt que pour celui qui clique. En multi-source, la même règle partagée
 *  que le bouton : lancer l'éventail avant que la liste de sources soit
 *  prête reste la même impasse, quel que soit le geste qui la déclenche.
 */
export function isSearchSubmitBlocked(state: SearchSubmitState): boolean {
  if (state.globalSearch) return isGlobalSearchBlocked(state);
  return false;
}
