import React from 'react';
import { useTranslation } from 'react-i18next';
import { Tags, Settings2 } from 'lucide-react';
import type { Category } from './categoryService';

export type ActiveCategory = number | 'all' | 'uncategorized';

interface CategoryFilterRowProps {
  categories: Category[];
  /** Requête en cours (premier chargement) : distinct de "aucune catégorie",
   *  sinon un utilisateur qui en a déjà voit l'invitation à en créer une le
   *  temps que la requête résolve (réseau lent). */
  isLoading: boolean;
  activeCategory: ActiveCategory;
  onSelectCategory: (category: ActiveCategory) => void;
  onManage: () => void;
  /** Compteur croisé avec l'onglet de statut actif, calculé côté appelant sur
   *  les favoris déjà chargés (aucune requête déclenchée ici). */
  countFor: (id: number | 'uncategorized') => number;
}

const pillClass = (active: boolean) =>
  `px-4 py-2 rounded-xl text-[10px] font-black uppercase tracking-wider transition-all ${
    active
      ? 'bg-yellow-400 text-black'
      : 'bg-surface-text/5 text-surface-muted hover:text-surface-text hover:bg-surface-text/10'
  }`;

const badgeClass = (active: boolean) =>
  `ml-2 px-1.5 py-0.5 rounded-md text-[9px] ${active ? 'bg-black/20 text-black' : 'bg-surface-text/10 text-surface-muted'}`;

/** Rangée de filtres par catégorie de bibliothèque, sous les onglets de
 *  statut. Le parent ne la monte que derrière `isAuthenticated` : un visiteur
 *  anonyme ne doit ni la voir, ni déclencher la requête de catégories. */
export const CategoryFilterRow: React.FC<CategoryFilterRowProps> = ({
  categories,
  isLoading,
  activeCategory,
  onSelectCategory,
  onManage,
  countFor,
}) => {
  const { t } = useTranslation();

  if (isLoading) return null;

  if (categories.length === 0) {
    return (
      <div className="flex flex-wrap items-center gap-2 mb-8 -mt-2">
        <button
          onClick={onManage}
          className="flex items-center gap-2 px-4 py-2 bg-surface-text/5 hover:bg-surface-text/10 border border-surface-text/5 hover:border-surface-text/10 text-surface-muted hover:text-surface-text text-[10px] font-black uppercase tracking-wider rounded-xl transition-all"
        >
          <Tags className="w-3.5 h-3.5" />
          {t(
            'library.category_create_prompt',
            'Créer une catégorie pour organiser votre bibliothèque',
          )}
        </button>
      </div>
    );
  }

  return (
    <div className="flex flex-wrap items-center gap-2 mb-8 -mt-2">
      <button
        onClick={() => onSelectCategory('all')}
        aria-label={t('library.category_all', 'Toutes')}
        className={pillClass(activeCategory === 'all')}
      >
        {t('library.category_all', 'Toutes')}
      </button>
      {/* Pas d'`aria-label` sur les pastilles porteuses d'un compteur : il
          écraserait le nom accessible et masquerait le compteur croisé aux
          lecteurs d'écran — or c'est la fonctionnalité phare de la rangée. Le
          texte visible (nom + compteur) fait office de nom accessible. */}
      {categories.map((category) => (
        <button
          key={category.id}
          onClick={() => onSelectCategory(category.id)}
          className={pillClass(activeCategory === category.id)}
        >
          {category.name}
          <span className={badgeClass(activeCategory === category.id)}>
            {countFor(category.id)}
          </span>
        </button>
      ))}
      <button
        onClick={() => onSelectCategory('uncategorized')}
        className={pillClass(activeCategory === 'uncategorized')}
      >
        {t('library.category_uncategorized', 'Sans catégorie')}
        <span className={badgeClass(activeCategory === 'uncategorized')}>
          {countFor('uncategorized')}
        </span>
      </button>
      <button
        onClick={onManage}
        aria-label={t('library.category_manage', 'Gérer les catégories')}
        className="flex items-center gap-1.5 px-4 py-2 bg-surface-text/5 hover:bg-surface-text/10 border border-surface-text/5 hover:border-surface-text/10 text-surface-muted hover:text-surface-text text-[10px] font-black uppercase tracking-wider rounded-xl transition-all ml-auto"
      >
        <Settings2 className="w-3.5 h-3.5" />
        {t('library.category_manage', 'Gérer')}
      </button>
    </div>
  );
};
