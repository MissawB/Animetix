import React from 'react';
import { useNavigate, Link } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { BookOpen, Bookmark, CheckCircle2, Tag, Trash2 } from 'lucide-react';
import { FavoriteManga } from '../../../types';

type FavoriteStatus = 'reading' | 'plan_to_read' | 'completed';

interface LibraryFavoriteCardProps {
  fav: FavoriteManga;
  isAuthenticated: boolean;
  isAuthLoading: boolean;
  onOpenCategories: (mediaId: string) => void;
  onUpdateStatus: (mediaId: string, status: string | null) => void;
}

/** Carte d'un favori dans la grille de la bibliothèque : badges non-lu et
 * statut, progression de lecture, sélecteur de statut, retrait, déclencheur
 * du sélecteur de catégories. */
export const LibraryFavoriteCard: React.FC<LibraryFavoriteCardProps> = ({
  fav,
  isAuthenticated,
  isAuthLoading,
  onOpenCategories,
  onUpdateStatus,
}) => {
  const { t } = useTranslation();
  const navigate = useNavigate();

  const getStatusIcon = (status: FavoriteStatus) => {
    switch (status) {
      case 'reading':
        return <BookOpen className="w-3.5 h-3.5" />;
      case 'plan_to_read':
        return <Bookmark className="w-3.5 h-3.5" />;
      case 'completed':
        return <CheckCircle2 className="w-3.5 h-3.5" />;
    }
  };

  const getStatusLabel = (status: FavoriteStatus) => {
    switch (status) {
      case 'reading':
        return t('library.status_reading', 'En cours');
      case 'plan_to_read':
        return t('library.status_plan', 'À lire');
      case 'completed':
        return t('library.status_completed', 'Terminé');
    }
  };

  return (
    <div className="bg-surface-text/5 border border-surface-text/5 hover:border-surface-text/10 backdrop-blur-xl rounded-3xl overflow-hidden flex flex-col justify-between transition-all duration-300 group hover:scale-[1.02] hover:bg-white/[0.07]">
      <div className="relative aspect-[3/4] overflow-hidden bg-gray-900">
        <img
          src={fav.manga.image || '/assets/manga-placeholder.png'}
          alt={fav.manga.title}
          className="w-full h-full object-cover group-hover:scale-105 transition-transform duration-500"
          loading="lazy"
          decoding="async"
        />

        {/* Category picker trigger. Monté dès que l'authentification est
            établie OU encore en cours de résolution, puis désactivé tant
            qu'elle n'est pas tranchée. `isAuthenticated` seul le faisait
            apparaître APRÈS Firebase : les cartes, elles, viennent du cache
            persisté 24 h et sont peintes tout de suite, si bien que l'icône
            surgissait sur une grille déjà affichée. Le rendre cliquable
            pendant ce laps ouvrirait le sélecteur sans session — d'où
            `disabled`, qui empêche aussi le sélecteur lui-même d'être monté
            (il l'est via cet état). */}
        {(isAuthenticated || isAuthLoading) && (
          <button
            onClick={() => onOpenCategories(fav.manga.id)}
            disabled={isAuthLoading}
            aria-label={t('library.card_categories', 'Catégories de {{title}}', {
              title: fav.manga.title,
            })}
            className="absolute top-4 left-4 p-1.5 bg-black/60 hover:bg-black/80 backdrop-blur-md text-surface-text/80 hover:text-yellow-400 rounded-full border border-surface-text/10 transition-colors disabled:cursor-default disabled:opacity-40 disabled:hover:bg-black/60 disabled:hover:text-surface-text/80"
          >
            <Tag className="w-3.5 h-3.5" />
          </button>
        )}

        {/* Unread badge */}
        {fav.unread_chapters_count > 0 && (
          <div className="absolute top-4 right-4 bg-red-600 text-white text-[10px] font-black uppercase px-2.5 py-1 rounded-full shadow-[0_0_15px_rgba(220,38,38,0.5)] border border-red-500 animate-pulse">
            +{fav.unread_chapters_count}
          </div>
        )}

        {/* Status badge */}
        <div className="absolute bottom-4 left-4 bg-black/60 backdrop-blur-md text-[9px] font-bold tracking-wider text-surface-text px-2.5 py-1 rounded-full border border-surface-text/10 flex items-center gap-1.5 uppercase">
          {getStatusIcon(fav.status)}
          {getStatusLabel(fav.status)}
        </div>
      </div>

      <div className="p-5 flex-grow flex flex-col justify-between">
        <div>
          <h4 className="text-sm font-black italic manga-font uppercase tracking-tight text-surface-text line-clamp-1 group-hover:text-yellow-400 transition-colors">
            {fav.manga.title}
          </h4>
          {fav.manga.author && (
            <p className="text-[10px] font-bold text-surface-muted uppercase tracking-widest mt-1">
              {fav.manga.author}
            </p>
          )}

          <div className="mt-3 text-[10px] font-bold text-surface-muted bg-surface-text/5 p-2.5 rounded-xl border border-surface-text/5">
            <div className="flex justify-between items-center">
              <span>{t('library.last_read', 'Lu')}</span>
              <span className="text-surface-text font-black">Ch. {fav.last_read_chapter}</span>
            </div>
            <div className="mt-2 flex items-center justify-between gap-2 pt-2 border-t border-surface-text/5">
              <span className="tabular-nums text-surface-muted">
                {fav.read_count}/{fav.total_chapters} {t('library.chapters_read', 'lus')}
              </span>
              {/* « Lecture commencée mais pas finie » — et non « au moins un
                  chapitre terminé » : quelqu'un au milieu du chapitre 1 a
                  read_count === 0, et la fiche œuvre comme la popup lui
                  proposent bien de reprendre. */}
              {fav.has_started && fav.read_count < fav.total_chapters && (
                <Link
                  to={`/media/${fav.manga.media_type}/${fav.manga.id}/`}
                  className="font-black uppercase tracking-wider text-yellow-400 hover:text-yellow-300 no-underline"
                >
                  {t('library.btn_resume', 'Reprendre')}
                </Link>
              )}
            </div>
          </div>
        </div>

        <div className="mt-5 flex flex-col gap-2">
          <button
            onClick={() => navigate(`/media/manga/${fav.manga.id}/${fav.last_read_chapter + 1}/`)}
            className="flex items-center justify-center gap-2 py-2.5 bg-yellow-400 hover:bg-yellow-300 text-black text-[10px] font-black uppercase tracking-widest rounded-xl transition-all shadow-md active:scale-95"
          >
            <BookOpen className="w-3.5 h-3.5" />
            {t('library.btn_continue', 'Continuer')}
          </button>

          <div className="flex gap-2">
            {/* Status update selector dropdown styled as premium button */}
            <div className="relative flex-grow">
              <select
                value={fav.status}
                onChange={(e) => onUpdateStatus(fav.manga.id, e.target.value)}
                className="w-full text-center py-2 bg-surface-text/5 hover:bg-surface-text/10 text-surface-text/80 text-[9px] font-black uppercase tracking-wider rounded-xl border border-surface-text/5 outline-none cursor-pointer appearance-none"
              >
                <option value="reading" className="bg-surface-bg text-surface-text">
                  {t('library.status_reading', 'En cours')}
                </option>
                <option value="plan_to_read" className="bg-surface-bg text-surface-text">
                  {t('library.status_plan', 'À lire')}
                </option>
                <option value="completed" className="bg-surface-bg text-surface-text">
                  {t('library.status_completed', 'Terminé')}
                </option>
              </select>
            </div>

            {/* Remove button */}
            <button
              onClick={() => onUpdateStatus(fav.manga.id, null)}
              className="p-2 bg-red-600/10 hover:bg-red-600/20 text-red-500 rounded-xl transition-colors border border-red-500/10 hover:border-red-500/20 active:scale-95"
              title={t('library.remove_favorite', 'Retirer des favoris')}
            >
              <Trash2 className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};
