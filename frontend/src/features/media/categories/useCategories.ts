import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  fetchCategories,
  createCategory,
  renameCategory,
  deleteCategory,
  reorderCategories,
} from './categoryService';
import { mangaFavoritesKey } from '../../manga-reader/progress/useMangaProgress';
import type { Category } from './categoryService';

export const categoriesKey = ['library', 'categories'];

/** Famille de clés des catégories d'UNE œuvre (fiche œuvre). Préfixe dédié,
 *  et non `['manga', <id>, 'categories']` : une invalidation par préfixe sur
 *  `mangaCategoriesRootKey` atteint alors toutes les fiches déjà visitées d'un
 *  coup, sans toucher aux autres requêtes d'une œuvre (progression, trackers)
 *  qui partagent le préfixe `['manga', …]`. */
export const mangaCategoriesRootKey = ['manga-categories'];
export const mangaCategoriesKey = (mediaId: string) => [...mangaCategoriesRootKey, mediaId];

// Référence stable : `query.data ?? []` créerait un nouveau tableau à chaque
// rendu tant que la requête est désactivée/en cours, ce qui casse toute
// comparaison par identité faite par un appelant (ex. détecter un changement
// de `categories` pendant le rendu dans MangaLibraryPage).
const EMPTY_CATEGORIES: Category[] = [];

/** `enabled` porte l'état de connexion : un visiteur anonyme n'émet aucun appel.
 *
 *  Les quatre mutations invalident cette clé, `mangaFavoritesKey` ET la famille
 *  `mangaCategoriesRootKey` : les favoris portent `category_ids`, dont dépendent
 *  les compteurs des pastilles de la bibliothèque, et chaque fiche œuvre déjà
 *  visitée garde son propre instantané des catégories de l'œuvre. Sans le
 *  troisième, renommer ou supprimer une catégorie laisserait ces fiches
 *  afficher l'ancien nom ou une catégorie disparue — et le cache React Query
 *  est persisté 24 h en IndexedDB, donc l'état périmé survit au rechargement. */
export function useCategories(enabled: boolean) {
  const queryClient = useQueryClient();

  const query = useQuery({
    queryKey: categoriesKey,
    queryFn: fetchCategories,
    enabled,
  });

  const invalidate = () => {
    queryClient.invalidateQueries({ queryKey: categoriesKey });
    queryClient.invalidateQueries({ queryKey: mangaFavoritesKey });
    queryClient.invalidateQueries({ queryKey: mangaCategoriesRootKey });
  };

  const create = useMutation({
    mutationFn: (name: string) => createCategory(name),
    onSuccess: invalidate,
  });

  const rename = useMutation({
    mutationFn: ({ id, name }: { id: number; name: string }) => renameCategory(id, name),
    onSuccess: invalidate,
  });

  const remove = useMutation({
    mutationFn: (id: number) => deleteCategory(id),
    onSuccess: invalidate,
  });

  const reorder = useMutation({
    mutationFn: (orderedIds: number[]) => reorderCategories(orderedIds),
    onSuccess: invalidate,
  });

  return {
    categories: query.data ?? EMPTY_CATEGORIES,
    isLoading: query.isLoading,
    create,
    rename,
    remove,
    reorder,
  };
}
