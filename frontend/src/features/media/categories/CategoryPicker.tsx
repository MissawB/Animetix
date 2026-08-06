import React, { useId, useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { Modal } from '../../../components/ui/Modal';
import { Button } from '../../../components/ui/Button';
import { useCategories, categoriesKey, mangaCategoriesKey } from './useCategories';
import { setMangaCategories } from './categoryService';
import type { Category } from './categoryService';
import { mangaFavoriteKey, mangaFavoritesKey } from '../../manga-reader/progress/useMangaProgress';

export interface CategoryPickerProps {
  mediaId: string;
  isOpen: boolean;
  onClose: () => void;
  /** Catégories déjà affectées quand le sélecteur s'ouvre. */
  selected: number[];
  /** Faux uniquement quand l'œuvre n'est pas encore dans la bibliothèque
   *  (fiche œuvre) : une carte de bibliothèque y est par définition. */
  isInLibrary: boolean;
}

/** Sélecteur partagé entre la carte de bibliothèque et la fiche œuvre :
 *  affecte un manga à un sous-ensemble de catégories en un seul appel. Envoie
 *  toujours l'ENSEMBLE sélectionné, jamais un delta — c'est ce que le PUT
 *  attend, et ce qui empêche les deux surfaces de se désynchroniser si l'une
 *  affiche un état périmé. */
export const CategoryPicker: React.FC<CategoryPickerProps> = ({
  mediaId,
  isOpen,
  onClose,
  selected,
  isInLibrary,
}) => {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const { categories, create } = useCategories(isOpen);
  const newNameInputId = useId();

  const [selectedIds, setSelectedIds] = useState<number[]>(selected);
  // Catégorie créée à la volée : le refetch déclenché par `create` ne la
  // renvoie pas forcément tout de suite, donc on la garde localement pour
  // qu'elle reste cochée et visible dans la liste.
  const [createdExtra, setCreatedExtra] = useState<Category[]>([]);
  const [newName, setNewName] = useState('');
  const [createError, setCreateError] = useState<string | null>(null);

  // Ne réinitialise l'état local qu'à l'ouverture : pas à chaque rendu, sinon
  // un re-render du parent pendant l'édition écraserait la sélection en
  // cours. Dérivé pendant le rendu (même pattern que le retour sur "Toutes"
  // dans MangaLibraryPage) plutôt qu'un effet, pour éviter un aller-retour de
  // rendu supplémentaire.
  const [wasOpen, setWasOpen] = useState(false);
  if (isOpen && !wasOpen) {
    setSelectedIds(selected);
    setCreatedExtra([]);
    setNewName('');
    setCreateError(null);
  }
  if (isOpen !== wasOpen) {
    setWasOpen(isOpen);
  }

  const allCategories = [
    ...categories,
    ...createdExtra.filter((extra) => !categories.some((c) => c.id === extra.id)),
  ];

  const toggle = (id: number) => {
    setSelectedIds((prev) =>
      prev.includes(id) ? prev.filter((existing) => existing !== id) : [...prev, id],
    );
  };

  // `createCategory` passe `skipToast: true` : sans ce try/catch, un nom déjà
  // pris produirait une rejection non gérée et zéro retour visuel, alors que
  // ce sélecteur liste exactement les mêmes noms que la modale de gestion.
  const handleCreate = async () => {
    const name = newName.trim();
    if (!name) return;
    setCreateError(null);
    try {
      const created = await create.mutateAsync(name);
      setCreatedExtra((prev) => [...prev, created]);
      setSelectedIds((prev) => [...prev, created.id]);
      setNewName('');
    } catch (err) {
      setCreateError((err as Error).message);
    }
  };

  const submit = useMutation({
    mutationFn: () => setMangaCategories(mediaId, selectedIds),
    // Quatre caches dépendent d'une affectation, et les quatre doivent être
    // invalidés — `manga-favorite` compris. Catégoriser une œuvre non suivie
    // l'ajoute à la bibliothèque : si le signet de la fiche œuvre garde son
    // état « absente », le clic suivant déclenche un toggle qui SUPPRIME le
    // favori tout juste créé, et avec lui l'affectation.
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: categoriesKey });
      queryClient.invalidateQueries({ queryKey: mangaFavoritesKey });
      queryClient.invalidateQueries({ queryKey: mangaCategoriesKey(mediaId) });
      queryClient.invalidateQueries({ queryKey: mangaFavoriteKey(mediaId) });
      onClose();
    },
  });

  return (
    <Modal
      isOpen={isOpen}
      onClose={onClose}
      title={t('library.category_picker_title', 'Catégories')}
      size="sm"
    >
      <div className="space-y-6">
        {!isInLibrary && (
          <p className="text-xs text-yellow-300">
            {t(
              'library.category_picker_warning',
              'Valider ajoutera cette œuvre à votre bibliothèque.',
            )}
          </p>
        )}

        {allCategories.length === 0 ? (
          <p className="text-xs text-surface-muted">
            {t('library.category_picker_empty', 'Aucune catégorie pour le moment.')}
          </p>
        ) : (
          <ul className="space-y-2">
            {allCategories.map((category) => (
              <li key={category.id} className="flex items-center gap-2">
                <input
                  type="checkbox"
                  aria-label={category.name}
                  checked={selectedIds.includes(category.id)}
                  onChange={() => toggle(category.id)}
                  className="h-4 w-4 rounded border-surface-text/20"
                />
                <span className="text-sm text-surface-text">{category.name}</span>
              </li>
            ))}
          </ul>
        )}

        <div className="space-y-2">
          <label
            htmlFor={newNameInputId}
            className="text-xs font-black uppercase tracking-wider opacity-60"
          >
            {t('library.new_category', 'Nouvelle catégorie')}
          </label>
          <div className="flex gap-2">
            <input
              id={newNameInputId}
              type="text"
              aria-label={t('library.new_category', 'Nouvelle catégorie')}
              value={newName}
              onChange={(e) => setNewName(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter') void handleCreate();
              }}
              className="flex-1 rounded-xl border border-surface-text/10 bg-black/20 px-3 py-2 text-sm text-surface-text"
            />
            <Button
              size="sm"
              onClick={() => void handleCreate()}
              disabled={!newName.trim() || create.isPending}
            >
              {t('library.create_category', 'Créer')}
            </Button>
          </div>
          {createError && <p className="text-xs text-red-400">{createError}</p>}
        </div>

        <div className="flex justify-end gap-2">
          <Button variant="outline" onClick={onClose}>
            {t('common.cancel', 'Annuler')}
          </Button>
          <Button onClick={() => submit.mutate()} disabled={submit.isPending}>
            {t('library.category_picker_validate', 'Valider')}
          </Button>
        </div>
      </div>
    </Modal>
  );
};
