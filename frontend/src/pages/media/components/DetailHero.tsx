import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowLeft, BookOpen, Star, TrendingUp, Tags } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { useQuery } from '@tanstack/react-query';
import { Button } from '../../../components/ui/Button';
import { WatchButton } from './WatchButton';
import { LibraryButton } from './LibraryButton';
import { ShareButton } from './ShareButton';
import { useAuthStore } from '../../../store/authStore';
import { fetchMangaCategories } from '../../../features/media/categories/categoryService';
import { CategoryPicker } from '../../../features/media/categories/CategoryPicker';
import { mangaCategoriesKey } from '../../../features/media/categories/useCategories';
import type { MediaDetail } from '../../../types';

const MEDIA_JP: Record<string, string> = {
  anime: 'アニメ',
  manga: 'マンガ',
  game: 'ゲーム',
  movie: '映画',
};

interface DetailHeroProps {
  item: MediaDetail;
  mediaType: string;
  itemId: string;
}

export const DetailHero: React.FC<DetailHeroProps> = ({ item, mediaType, itemId }) => {
  const { t } = useTranslation();
  const isManga = mediaType.toLowerCase() === 'manga';
  const subTitles = [item.title_native, item.title_english].filter(Boolean);
  const jp = MEDIA_JP[mediaType.toLowerCase()];

  const isAuthenticated = useAuthStore((s) => s.isAuthenticated);
  const [isCategoryPickerOpen, setIsCategoryPickerOpen] = useState(false);
  const categoriesEnabled = isManga && isAuthenticated;
  // `null` : le manga est absent du catalogue local (204) — la ligne ne doit
  // pas s'afficher, pas plus qu'un état vide.
  const { data: categoryData } = useQuery({
    queryKey: mangaCategoriesKey(itemId),
    queryFn: () => fetchMangaCategories(itemId),
    enabled: categoriesEnabled,
  });

  return (
    <header className="relative w-full overflow-hidden border-b border-surface-text/10 bg-surface-bg text-surface-text">
      <div className="pointer-events-none absolute inset-0">
        <img
          src={item.image}
          className="h-full w-full scale-110 object-cover opacity-20 blur-2xl"
          alt=""
          fetchPriority="high"
          decoding="async"
        />
        <div className="absolute inset-0 bg-gradient-to-b from-[#0B0C10]/60 via-[#0B0C10]/85 to-[#0B0C10]" />
        <div className="explore-halftone absolute inset-0" aria-hidden />
      </div>
      <div className="relative z-10 mx-auto flex min-h-[55vh] w-full max-w-7xl flex-col px-4 pt-10 sm:px-6">
        <Link
          to="/explore/"
          className="group inline-flex items-center gap-2 self-start text-[10px] font-black uppercase tracking-widest text-surface-muted no-underline transition-colors hover:text-surface-text focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-warning-ink"
        >
          <ArrowLeft className="h-3 w-3 transition-transform group-hover:-translate-x-1" />{' '}
          {t('media.detail.back_nexus_link', 'Retour au Nexus')}
        </Link>
        <div className="mt-auto flex flex-col items-start gap-8 pb-10 pt-12 md:flex-row md:items-end">
          <div className="relative flex-none">
            <span
              className="absolute -inset-1.5 translate-x-3 translate-y-3 rounded-sm border-2 border-shu/60"
              aria-hidden
            />
            <img
              src={item.image}
              className="relative aspect-[2/3] w-44 rounded-sm object-cover shadow-[0_24px_60px_-12px_rgba(0,0,0,0.8)] ring-1 ring-surface-text/15 md:w-52"
              alt={item.title}
              fetchPriority="high"
              decoding="async"
            />
            <span className="explore-stamp absolute -left-2 -top-2 -rotate-3 bg-surface-bg/90">
              {mediaType.toUpperCase()}
              {jp && (
                <span aria-hidden className="ml-1.5 font-normal">
                  {jp}
                </span>
              )}
            </span>
          </div>
          <div className="min-w-0 space-y-4">
            <div className="flex flex-wrap gap-2">
              {item.genres?.map((g: string) => (
                <span
                  key={g}
                  className="rounded-sm border border-surface-text/15 px-2.5 py-1 text-[9px] font-black uppercase tracking-widest text-surface-muted"
                >
                  {g}
                </span>
              ))}
            </div>
            <h1 className="font-manga text-4xl font-black uppercase italic leading-none tracking-tighter text-surface-text md:text-6xl">
              {item.title}
            </h1>
            {subTitles.length > 0 && (
              <p className="text-sm font-bold uppercase tracking-[0.2em] text-surface-muted md:text-base">
                {subTitles.join(' · ')}
              </p>
            )}
            <div className="flex flex-wrap items-center gap-6 text-sm font-bold">
              {item.rating != null && (
                <span className="flex items-center gap-1.5 text-lg font-black text-warning-ink">
                  <Star className="h-4 w-4" fill="currentColor" aria-hidden="true" />
                  {item.rating.toFixed(1)}
                  <span className="text-[10px] font-bold uppercase tracking-widest text-surface-muted">
                    / 100
                  </span>
                </span>
              )}
              <span className="text-surface-text/80">{item.year || 'TBA'}</span>
              {item.popularity != null && (
                <span
                  className="flex items-center gap-2 text-surface-muted"
                  title={t('media.detail.popularity', 'Popularité')}
                >
                  <TrendingUp className="h-4 w-4 text-accent-ink" aria-hidden="true" />
                  {item.popularity.toLocaleString('fr-FR')}
                </span>
              )}
            </div>
            <div className="flex flex-wrap gap-3 pt-2">
              {isManga ? (
                <>
                  <Button
                    as={Link}
                    to={`/media/manga/${itemId}/1/`}
                    variant="primary"
                    className="group border-none !bg-shu text-on-accent hover:!bg-shu-bright"
                  >
                    <BookOpen className="h-5 w-5" /> {t('media.detail.read_manga', 'LIRE LE MANGA')}
                  </Button>
                  <LibraryButton mediaId={itemId} />
                </>
              ) : (
                <WatchButton title={item.title} platforms={item.streaming_platforms ?? []} />
              )}
              <ShareButton title={item.title} />
            </div>
            {categoriesEnabled && categoryData && (
              <div className="flex flex-wrap items-center gap-2 pt-1 text-[10px] font-bold uppercase tracking-widest text-surface-muted">
                <span>
                  {t('media.detail.categories_label', 'Catégories :')}{' '}
                  {categoryData.categories.length > 0
                    ? categoryData.categories.map((c) => c.name).join(', ')
                    : t('media.detail.categories_none', 'aucune')}
                </span>
                <button
                  type="button"
                  onClick={() => setIsCategoryPickerOpen(true)}
                  aria-label={t(
                    'media.detail.categories_edit',
                    'Modifier les catégories de {{title}}',
                    { title: item.title },
                  )}
                  className="inline-flex items-center gap-1.5 rounded-sm border border-surface-text/15 px-2 py-1 text-surface-text/80 transition-colors hover:text-surface-text"
                >
                  <Tags className="h-3 w-3" />
                  {t('media.detail.categories_button', 'Modifier')}
                </button>
              </div>
            )}
          </div>
        </div>
      </div>
      {categoriesEnabled && categoryData && (
        <CategoryPicker
          mediaId={itemId}
          isOpen={isCategoryPickerOpen}
          onClose={() => setIsCategoryPickerOpen(false)}
          selected={categoryData.categories.map((c) => c.id)}
          isInLibrary={categoryData.in_library}
        />
      )}
    </header>
  );
};
