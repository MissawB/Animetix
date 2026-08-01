import { apiClient } from '../../../utils/apiClient';

export interface Category {
  id: number;
  name: string;
  position: number;
  /** `null` hors de la liste globale : l'affectation ne renvoie pas de compteur. */
  manga_count: number | null;
}

export const fetchCategories = (): Promise<Category[]> => apiClient('/api/v1/library/categories/');

export const createCategory = (name: string): Promise<Category> =>
  apiClient('/api/v1/library/categories/', {
    method: 'POST',
    body: JSON.stringify({ name }),
    skipToast: true,
  });

export const renameCategory = (id: number, name: string): Promise<Category> =>
  apiClient(`/api/v1/library/categories/${id}/`, {
    method: 'PATCH',
    body: JSON.stringify({ name }),
    skipToast: true,
  });

export const deleteCategory = (id: number): Promise<{ success: boolean }> =>
  apiClient(`/api/v1/library/categories/${id}/`, { method: 'DELETE' });

export const reorderCategories = (orderedIds: number[]): Promise<Category[]> =>
  apiClient('/api/v1/library/categories/reorder/', {
    method: 'POST',
    body: JSON.stringify({ ordered_ids: orderedIds }),
  });

export const setMangaCategories = (
  mediaId: string,
  categoryIds: number[],
): Promise<{ categories: Category[]; added_to_library: boolean }> =>
  apiClient(`/api/v1/media/Manga/${mediaId}/categories/`, {
    method: 'PUT',
    body: JSON.stringify({ category_ids: categoryIds }),
  });
