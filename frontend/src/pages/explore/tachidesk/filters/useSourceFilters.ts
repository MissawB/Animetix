import { useCallback, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { fetchSourceFilters, type FilterChange, type FilterNode } from './filterService';

export const sourceFiltersKey = (sourceId: string) => ['suwayomi', 'filters', sourceId];

// Référence stable : `data ?? []` fabriquerait un tableau neuf à chaque rendu,
// ce qui casserait toute comparaison par identité chez l'appelant.
const NO_NODES: FilterNode[] = [];
const NO_CHANGES: FilterChange[] = [];

/** L'arbre déclaré par une source. `enabled` porte l'ouverture du panneau : on
 *  ne va chercher l'arbre que lorsqu'il va être affiché. */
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
  // dans MangaLibraryPage — et non dans un effet : sinon le rendu intermédiaire
  // émettrait une requête portant les filtres de la source précédente.
  //
  // Si un `setState` conditionnel change réellement l'état, React rejoue ce
  // rendu depuis le début une fois la mise à jour prise en compte : le
  // PREMIER passage (celui d'avant la mise à jour) s'exécute quand même et
  // son résultat, s'il provenait directement de `appliedState`/`draftState`,
  // renverrait encore l'ancienne sélection avant d'être écrasé. En dérivant
  // `applied`/`draft` en variables locales dès CE passage — au lieu de lire
  // les variables d'état telles quelles — aucun passage, y compris celui
  // rejoué en interne par React, n'expose l'ancienne sélection.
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
    isDirty: JSON.stringify(draft) !== JSON.stringify(applied),
  };
}
