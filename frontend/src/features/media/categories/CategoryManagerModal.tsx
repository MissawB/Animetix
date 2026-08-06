import React, { useId, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Modal } from '../../../components/ui/Modal';
import { Button } from '../../../components/ui/Button';
import { useCategories } from './useCategories';
import type { Category } from './categoryService';

interface CategoryManagerModalProps {
  isOpen: boolean;
  onClose: () => void;
}

/** Modale de gestion des catégories de bibliothèque : création, renommage,
 *  réordonnancement et suppression (avec confirmation en ligne). N'est jamais
 *  montée pour un visiteur anonyme — c'est `MangaLibraryPage` qui décide de
 *  l'ouvrir, seulement derrière `isAuthenticated`. On ne fait ici que porter
 *  l'activation de la requête sur `isOpen`, pour ne rien fetcher tant que la
 *  modale n'est pas affichée. */
export const CategoryManagerModal: React.FC<CategoryManagerModalProps> = ({ isOpen, onClose }) => {
  const { t } = useTranslation();
  const { categories, create, rename, remove, reorder } = useCategories(isOpen);
  const newNameInputId = useId();

  const [newName, setNewName] = useState('');
  const [createError, setCreateError] = useState<string | null>(null);

  const [renamingId, setRenamingId] = useState<number | null>(null);
  const [renameValue, setRenameValue] = useState('');
  const [renameError, setRenameError] = useState<string | null>(null);

  const [confirmingDeleteId, setConfirmingDeleteId] = useState<number | null>(null);

  const sorted = [...categories].sort((a, b) => a.position - b.position);

  const handleCreate = async () => {
    const name = newName.trim();
    if (!name) return;
    setCreateError(null);
    try {
      await create.mutateAsync(name);
      setNewName('');
    } catch (err) {
      setCreateError((err as Error).message);
    }
  };

  const handleMove = (index: number, direction: -1 | 1) => {
    const target = index + direction;
    if (target < 0 || target >= sorted.length) return;
    const next = [...sorted];
    [next[index], next[target]] = [next[target], next[index]];
    reorder.mutate(next.map((category) => category.id));
  };

  const startRename = (category: Category) => {
    setRenamingId(category.id);
    setRenameValue(category.name);
    setRenameError(null);
  };

  const cancelRename = () => {
    setRenamingId(null);
    setRenameError(null);
  };

  const submitRename = async (id: number) => {
    const name = renameValue.trim();
    if (!name) return;
    setRenameError(null);
    try {
      await rename.mutateAsync({ id, name });
      setRenamingId(null);
    } catch (err) {
      setRenameError((err as Error).message);
    }
  };

  const handleDelete = (id: number) => {
    remove.mutate(id);
    setConfirmingDeleteId(null);
  };

  return (
    <Modal
      isOpen={isOpen}
      onClose={onClose}
      title={t('library.category_manager_title', 'Gérer les catégories')}
      size="md"
    >
      <div className="space-y-6">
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

        {sorted.length === 0 ? (
          <p className="text-xs text-surface-muted">
            {t('library.category_picker_empty', 'Aucune catégorie pour le moment.')}
          </p>
        ) : (
          <ul className="space-y-2">
            {sorted.map((category, index) => (
              <li
                key={category.id}
                className="rounded-xl border border-surface-text/5 bg-surface-text/5 p-3"
              >
                {renamingId === category.id ? (
                  <div className="space-y-2">
                    <input
                      aria-label={t('library.category_rename_label', 'Renommer {{name}}', {
                        name: category.name,
                      })}
                      value={renameValue}
                      onChange={(e) => setRenameValue(e.target.value)}
                      onKeyDown={(e) => {
                        if (e.key === 'Enter') void submitRename(category.id);
                      }}
                      className="w-full rounded-xl border border-surface-text/10 bg-black/20 px-3 py-2 text-sm text-surface-text"
                    />
                    {renameError && <p className="text-xs text-red-400">{renameError}</p>}
                    <div className="flex gap-2">
                      <Button
                        size="sm"
                        aria-label={t(
                          'library.category_rename_confirm_label',
                          'Confirmer le renommage de {{name}}',
                          { name: category.name },
                        )}
                        onClick={() => void submitRename(category.id)}
                      >
                        {t('library.category_confirm', 'Confirmer')}
                      </Button>
                      <Button size="sm" variant="outline" onClick={cancelRename}>
                        {t('common.cancel', 'Annuler')}
                      </Button>
                    </div>
                  </div>
                ) : (
                  <div className="flex items-center justify-between gap-3">
                    <div className="min-w-0">
                      <span className="text-sm font-bold text-surface-text">{category.name}</span>
                      <span className="ml-2 text-xs text-surface-muted">
                        {category.manga_count ?? 0}
                      </span>
                    </div>
                    <div className="flex items-center gap-1.5">
                      {index > 0 && (
                        <button
                          type="button"
                          aria-label={t('library.category_move_up', 'Monter {{name}}', {
                            name: category.name,
                          })}
                          onClick={() => handleMove(index, -1)}
                          className="rounded-lg border border-surface-text/10 p-1.5 text-surface-muted hover:text-surface-text"
                        >
                          ↑
                        </button>
                      )}
                      {index < sorted.length - 1 && (
                        <button
                          type="button"
                          aria-label={t('library.category_move_down', 'Descendre {{name}}', {
                            name: category.name,
                          })}
                          onClick={() => handleMove(index, 1)}
                          className="rounded-lg border border-surface-text/10 p-1.5 text-surface-muted hover:text-surface-text"
                        >
                          ↓
                        </button>
                      )}
                      <button
                        type="button"
                        aria-label={t('library.category_rename_label', 'Renommer {{name}}', {
                          name: category.name,
                        })}
                        onClick={() => startRename(category)}
                        className="rounded-lg border border-surface-text/10 px-2 py-1.5 text-xs font-bold uppercase text-surface-muted hover:text-surface-text"
                      >
                        {t('library.category_rename', 'Renommer')}
                      </button>
                      {confirmingDeleteId === category.id ? (
                        <>
                          <button
                            type="button"
                            aria-label={t(
                              'library.category_delete_confirm_label',
                              'Confirmer la suppression de {{name}}',
                              { name: category.name },
                            )}
                            onClick={() => handleDelete(category.id)}
                            className="rounded-lg border border-red-500/40 px-2 py-1.5 text-xs font-bold uppercase text-red-300 hover:text-red-200"
                          >
                            {t('library.category_confirm', 'Confirmer')}
                          </button>
                          <button
                            type="button"
                            aria-label={t(
                              'library.category_delete_cancel_label',
                              'Annuler la suppression de {{name}}',
                              { name: category.name },
                            )}
                            onClick={() => setConfirmingDeleteId(null)}
                            className="rounded-lg border border-surface-text/10 px-2 py-1.5 text-xs font-bold uppercase text-surface-muted hover:text-surface-text"
                          >
                            {t('common.cancel', 'Annuler')}
                          </button>
                        </>
                      ) : (
                        <button
                          type="button"
                          aria-label={t('library.category_delete_label', 'Supprimer {{name}}', {
                            name: category.name,
                          })}
                          onClick={() => setConfirmingDeleteId(category.id)}
                          className="rounded-lg border border-red-500/20 px-2 py-1.5 text-xs font-bold uppercase text-red-400 hover:text-red-300"
                        >
                          {t('library.category_delete', 'Supprimer')}
                        </button>
                      )}
                    </div>
                  </div>
                )}
              </li>
            ))}
          </ul>
        )}
      </div>
    </Modal>
  );
};
