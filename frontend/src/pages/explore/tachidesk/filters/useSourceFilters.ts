import { useCallback, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { fetchSourceFilters, type FilterChange, type FilterNode } from './filterService';

export const sourceFiltersKey = (sourceId: string) => ['suwayomi', 'filters', sourceId];

// Référence stable : `data ?? []` fabriquerait un tableau neuf à chaque rendu,
// ce qui casserait toute comparaison par identité chez l'appelant.
const NO_NODES: FilterNode[] = [];
const NO_CHANGES: FilterChange[] = [];

/** L'arbre déclaré par une source. Le seul appelant de production (
 *  `useCatalogFilters`) passe `enabled = Boolean(selectedSource)` : l'arbre est
 *  donc chargé dès qu'une source est choisie, panneau de filtres ouvert ou
 *  non — et c'est voulu, puisque c'est cet arbre qui dit si la barre
 *  alphabétique a un sens. */
export function useSourceFilters(sourceId: string | undefined, enabled: boolean) {
  const query = useQuery({
    queryKey: sourceFiltersKey(sourceId ?? ''),
    queryFn: () => fetchSourceFilters(sourceId as string),
    enabled: Boolean(sourceId) && enabled,
    // L'arbre d'une source ne change qu'à une mise à jour d'extension.
    staleTime: 1000 * 60 * 30,
  });

  return {
    nodes: query.data ?? NO_NODES,
    isLoading: query.isLoading,
    isError: query.isError,
  };
}

/** Brouillon (ce que la modale édite) et appliqué (ce que les requêtes
 *  utilisent). Une seule règle : rien ne prend effet sans `apply()`. */
export function useFilterSelection(sourceId: string | undefined) {
  const [appliedState, setApplied] = useState<FilterChange[]>(NO_CHANGES);
  const [draftState, setDraft] = useState<FilterChange[]>(NO_CHANGES);

  // Changer de source purge TOUT : les positions sont propres à chaque source,
  // les réutiliser appliquerait silencieusement d'autres filtres que ceux
  // affichés. Dérivé PENDANT le rendu — même motif que le retour sur « Toutes »
  // dans MangaLibraryPage — et non dans un `useEffect` : avec un effet, le
  // rendu COMMITÉ qui suit le changement de source laisserait passer
  // l'ancienne sélection pendant un tick, et un appelant qui la lit pour
  // bâtir une URL ou une `queryKey` partirait avec des positions désignant
  // d'autres filtres que ceux affichés.
  //
  // `applied`/`draft` sont en plus recalculés en variables locales dès ce
  // passage, plutôt que lus tels quels depuis `appliedState`/`draftState` :
  // ceinture et bretelles, pour que l'invariant reste vrai même dans la passe
  // que React rejette et rejoue en interne quand un `setState` change l'état
  // pendant le rendu (cette passe rejetée n'est de toute façon jamais
  // commitée et ne déclenche aucun effet ni requête).
  const [lastSource, setLastSource] = useState(sourceId);
  let applied = appliedState;
  let draft = draftState;
  if (sourceId !== lastSource) {
    setLastSource(sourceId);
    applied = NO_CHANGES;
    draft = NO_CHANGES;
    setApplied(NO_CHANGES);
    setDraft(NO_CHANGES);
  }

  const seedDraft = useCallback(() => setDraft(applied), [applied]);
  const apply = useCallback(() => setApplied(draft), [draft]);
  const reset = useCallback(() => setDraft(NO_CHANGES), []);

  return {
    applied,
    draft,
    setDraft,
    seedDraft,
    apply,
    reset,
    // Comparaison par sérialisation : fiable seulement parce que
    // `setRootChange`/`setChildChange` (filterService) normalisent l'ordre des
    // entrées. Un appelant qui passerait à `setDraft` un tableau non trié
    // casserait `isDirty` en silence (deux sélections égales mais dans un
    // ordre différent seraient jugées différentes).
    isDirty: JSON.stringify(draft) !== JSON.stringify(applied),
  };
}
