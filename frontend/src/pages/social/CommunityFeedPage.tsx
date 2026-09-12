import React from 'react';
import { Link } from 'react-router-dom';
import { useMutation, useQuery } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { fusionService } from '../../features/social/services/fusionService';
import { AnimatedPage } from '../../components/ui/AnimatedPage';
import { CardSkeleton } from '../../components/ui/Skeleton';
import { queryClient } from '../../utils/queryClient';
import { CreativeFusion } from '../../types';

/**
 * Le fil (流) — les fusions que la forge a produites et que leurs auteurs ont
 * publiées. Ce qui existe : l'image, les deux œuvres croisées, l'auteur, le
 * scénario, et le cœur (`likes_count`, `is_liked`). Ce qui est parti : un
 * compteur de commentaires fixé à « 4 », deux boutons sans action, quatre
 * filtres « visual only » et un encart « Nexus Trends v2.0 » qui promettait
 * un graphe de lore que rien n'alimente.
 */

const prose = 'text-[17px] leading-[1.65] text-surface-text max-w-[62ch]';
const primaryButton =
  'inline-flex items-center justify-center rounded-[2px] bg-shu px-5 py-2.5 font-manga text-sm font-black uppercase italic text-on-accent no-underline hover:bg-shu-bright focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent-ink';

const CommunityFeedPage: React.FC = () => {
  const { t } = useTranslation();

  const { data: feed, isLoading } = useQuery<CreativeFusion[]>({
    queryKey: ['fusions-feed'],
    queryFn: fusionService.getFeed,
  });

  const like = useMutation({
    mutationFn: (id: number) => fusionService.likeFusion(id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['fusions-feed'] }),
  });

  const items = Array.isArray(feed) ? feed : [];

  return (
    <AnimatedPage>
      <div className="min-h-[calc(100vh-64px)] bg-surface-bg text-surface-text">
        <div className="max-w-5xl mx-auto px-6 py-14 md:py-20">
          <header className="mb-12">
            <div className="flex items-start gap-4">
              <span className="explore-stamp -rotate-2 mt-2 shrink-0" aria-hidden>
                流
              </span>
              <h1 className="font-manga font-black italic uppercase tracking-tighter text-4xl md:text-5xl lg:text-6xl leading-[0.95] max-w-[18ch] text-surface-text">
                {t('social.feed.title', 'Le fil.')}
              </h1>
            </div>
            <p
              className={`mt-6 ${prose} text-lg md:text-xl leading-[1.55] text-surface-muted font-medium`}
            >
              {t(
                'social.feed.subtitle',
                'Ce que la forge a produit et que ses auteurs ont publié : deux œuvres croisées, une image, un scénario.',
              )}
            </p>
            <p className="mt-6">
              <Link to="/forge/" className={primaryButton}>
                {t('social.feed.new_fusion', 'Fusionner deux œuvres')}
              </Link>
            </p>
          </header>

          {isLoading ? (
            <div className="grid grid-cols-1 gap-8 md:grid-cols-3">
              <CardSkeleton />
              <CardSkeleton />
              <CardSkeleton />
            </div>
          ) : items.length === 0 ? (
            <p className={prose}>
              {t(
                'social.feed.empty_feed',
                'Rien n’a encore été publié. La première fusion publiée s’affichera ici.',
              )}
            </p>
          ) : (
            <ul className="grid grid-cols-1 gap-x-6 gap-y-10 sm:grid-cols-2 lg:grid-cols-3">
              {items.map((fusion) => (
                <li key={fusion.id}>
                  <article className="flex h-full flex-col">
                    <div className="aspect-video overflow-hidden border border-surface-text/20 bg-surface-card">
                      {fusion.image_url ? (
                        <img
                          src={fusion.image_url}
                          className="h-full w-full object-cover"
                          alt=""
                          loading="lazy"
                          decoding="async"
                        />
                      ) : (
                        <span className="flex h-full w-full items-center justify-center font-manga text-5xl font-black text-surface-text/20">
                          ×
                        </span>
                      )}
                    </div>
                    <h2 className="mt-3 font-manga text-xl font-black uppercase italic leading-none tracking-tight text-surface-text">
                      {fusion.title_a} <span className="text-accent-ink">×</span> {fusion.title_b}
                    </h2>
                    <p className="mt-1 text-[13px] text-surface-muted">
                      {t('social.feed.by', 'par {{name}}', {
                        name: fusion.creator_name || t('social.feed.anonymous', 'quelqu’un'),
                      })}
                      {fusion.media_type_a && fusion.media_type_b
                        ? `, ${fusion.media_type_a.toLowerCase()} × ${fusion.media_type_b.toLowerCase()}`
                        : ''}
                    </p>
                    {fusion.scenario_text && (
                      <p className="mt-3 line-clamp-3 text-[15px] leading-snug text-surface-text">
                        {fusion.scenario_text}
                      </p>
                    )}
                    <p className="mt-auto pt-4">
                      <button
                        type="button"
                        aria-pressed={Boolean(fusion.is_liked)}
                        aria-label={t('social.feed.like', 'Aimer')}
                        onClick={() => like.mutate(fusion.id)}
                        className={`inline-flex items-center gap-2 text-[15px] font-semibold ${
                          fusion.is_liked
                            ? 'text-accent-ink'
                            : 'text-surface-muted hover:text-accent-ink'
                        }`}
                      >
                        <span aria-hidden>{fusion.is_liked ? '♥' : '♡'}</span>
                        <span className="tabular-nums">{fusion.likes_count ?? 0}</span>
                      </button>
                    </p>
                  </article>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </AnimatedPage>
  );
};

export default CommunityFeedPage;
