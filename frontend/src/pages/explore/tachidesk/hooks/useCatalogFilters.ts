import { useCallback } from 'react';
import { countActiveFilters, encodeFilters, sourceHasSort } from '../filters/filterService';
import { useFilterSelection, useSourceFilters } from '../filters/useSourceFilters';

/** Filtres de source (Task 5-9), composés à part pour garder
 *  `useTachideskExplorer` sous le plafond de lignes du repo (voir
 *  `eslint.config.js`). L'arbre est lu dès qu'une source est choisie — pas
 *  seulement à l'ouverture du panneau — car c'est lui qui dit si la barre
 *  alphabétique a un sens. `setPage` vient de l'appelant : appliquer une
 *  sélection repart toujours page 1. */
export function useCatalogFilters(selectedSource: string, setPage: (page: number) => void) {
  const filterSelection = useFilterSelection(selectedSource);
  const {
    nodes: filterNodes,
    isLoading: filtersLoading,
    isError: filtersUnavailable,
  } = useSourceFilters(selectedSource, Boolean(selectedSource));

  // Vide si rien n'est sélectionné : requête et clé de cache côté serveur
  // inchangées, exactement celles d'aujourd'hui.
  const appliedFiltersParam = encodeFilters(filterSelection.applied);
  const activeFilterCount = countActiveFilters(filterSelection.applied);
  // Décidé sur la FORME de l'arbre, jamais le nom d'un filtre : `seek-letter`
  // suppose un ordre alphabétique qu'un tri déclaré (ex. MangaDex, dont le
  // défaut est « Relevance ») rend faux.
  //
  // Tant que l'arbre n'est pas connu, on NE REND PAS la barre alphabétique.
  // Échouer ouvert serait le pire choix : sa recherche binaire suppose un ordre
  // alphabétique, et l'afficher sans savoir si la source trie autrement revient
  // à proposer un contrôle qui renvoie une page arbitraire sans le dire.
  const showAlphabet = !filtersLoading && !filtersUnavailable && !sourceHasSort(filterNodes);

  const onFiltersApplied = useCallback(() => setPage(1), [setPage]);

  const withFilters = useCallback(
    (url: string) =>
      appliedFiltersParam ? `${url}&filters=${encodeURIComponent(appliedFiltersParam)}` : url,
    [appliedFiltersParam],
  );

  return {
    filterSelection,
    appliedFiltersParam,
    activeFilterCount,
    showAlphabet,
    // Remonte jusqu'à `CatalogToolbar` : le bouton « Filtres » doit se
    // désactiver et dire pourquoi quand `/filters/` est injoignable, pas
    // seulement la modale (qui, elle, affichait déjà le message d'erreur).
    filtersUnavailable,
    onFiltersApplied,
    withFilters,
  };
}
