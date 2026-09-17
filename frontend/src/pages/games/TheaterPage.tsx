import React from 'react';
import { Link } from 'react-router-dom';
import { Film, Play, Clock, Heart, ChevronRight, BookOpen, Library } from 'lucide-react';
import { useQuery } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { apiClient } from '../../utils/apiClient';
import { Button } from '../../components/ui/Button';
import { AnimatedPage } from '../../components/ui/AnimatedPage';
import { CardSkeleton } from '../../components/ui/Skeleton';
import type { CreativeFusion } from '../../types';

const TheaterPage: React.FC = () => {
  const { t } = useTranslation();

  const { data: vns, isLoading } = useQuery<CreativeFusion[]>({
    queryKey: ['theater-list'],
    queryFn: () => apiClient('/api/v1/archetypist/theater/'),
  });

  if (isLoading)
    return (
      <div className="min-h-screen bg-surface-bg">
        <div className="max-w-7xl mx-auto px-6 py-16">
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-8">
            <CardSkeleton />
            <CardSkeleton />
            <CardSkeleton />
          </div>
        </div>
      </div>
    );

  return (
    <AnimatedPage>
      <div className="min-h-screen bg-surface-bg text-surface-text">
        <div className="max-w-7xl mx-auto px-6 py-16">
          <header className="relative mb-16 flex flex-col md:flex-row justify-between items-end gap-8">
            <div
              className="explore-halftone pointer-events-none absolute -inset-x-6 -top-12 h-48"
              aria-hidden
            />
            <div className="relative">
              <div className="flex items-center gap-3 mb-4">
                <span className="explore-stamp -rotate-2" aria-hidden>
                  幕
                </span>
                <span className="text-[10px] font-black uppercase tracking-[0.3em] text-accent-ink">
                  <Library className="inline w-3 h-3 mr-1 -mt-0.5" /> Narrative Archive
                </span>
              </div>
              <h1 className="font-manga text-6xl md:text-7xl font-black italic tracking-tighter uppercase mb-2 leading-none text-surface-text">
                AI <span className="text-accent-ink">THEATER</span>
              </h1>
              <p className="text-base leading-relaxed text-surface-muted max-w-2xl">
                {t(
                  'games.theater.subtitle',
                  'Explorez la bibliothèque des Visual Novels générés par la Forge.',
                )}
              </p>
            </div>

            <div className="relative flex gap-4">
              <Button
                as={Link}
                to="/forge/"
                variant="primary"
                className="!bg-shu hover:!bg-shu-bright !text-on-accent border-none py-6 px-10 rounded-xl transition-colors"
              >
                {t('games.theater.generate_story', 'GÉNÉRER MON HISTOIRE')}
              </Button>
            </div>
          </header>

          {!vns || vns.length === 0 ? (
            <div className="text-center py-32 rounded-2xl border border-dashed border-surface-text/15">
              <Film className="w-24 h-24 mx-auto mb-6 text-surface-muted/40" />
              <p className="font-manga text-2xl font-black italic uppercase text-surface-muted">
                {t('games.theater.empty', 'Aucun Visual Novel archivé pour le moment')}
              </p>
            </div>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-10">
              {vns.map((vn) => (
                <article
                  key={vn.id}
                  className="group overflow-hidden rounded-2xl border border-surface-text/10 bg-surface-card transition-all duration-500 hover:-translate-y-2 hover:border-shu/40 flex flex-col"
                >
                  <div className="aspect-[16/10] relative overflow-hidden bg-surface-bg">
                    {vn.image_url ? (
                      <img
                        src={vn.image_url}
                        className="w-full h-full object-cover transition-transform duration-1000 group-hover:scale-110"
                        alt={vn.title_a}
                        loading="lazy"
                        decoding="async"
                      />
                    ) : (
                      <div className="w-full h-full flex items-center justify-center">
                        <Film className="w-16 h-16 text-surface-muted" />
                      </div>
                    )}
                    <div className="absolute inset-0 bg-gradient-to-t from-[#0B0C10] via-transparent to-transparent opacity-70 group-hover:opacity-90 transition-opacity"></div>

                    {/* Bouton de lecture en survol */}
                    <Link
                      to={`/forge/vn/${vn.id}/`}
                      className="absolute inset-0 flex items-center justify-center opacity-0 group-hover:opacity-100 transition-all scale-75 group-hover:scale-100 no-underline"
                    >
                      <div className="w-20 h-20 bg-shu rounded-full flex items-center justify-center">
                        <Play className="w-8 h-8 text-surface-text fill-current" />
                      </div>
                    </Link>

                    <span className="absolute top-4 right-4 rounded-[2px] border-2 border-shu bg-surface-bg/70 px-2 py-0.5 text-[8px] font-black uppercase tracking-widest text-accent-ink backdrop-blur-md">
                      VISUAL NOVEL
                    </span>
                  </div>

                  <div className="p-8 space-y-6 flex-grow flex flex-col justify-between">
                    <div>
                      <div className="flex items-center gap-2 mb-3">
                        <div className="w-5 h-5 rounded-full border border-surface-text/15 flex items-center justify-center text-[8px] font-black text-surface-muted">
                          {vn.creator_name?.[0].toUpperCase() || '?'}
                        </div>
                        <span className="text-[9px] font-black text-surface-muted uppercase tracking-widest">
                          {vn.creator_name || t('games.theater.anonymous', 'Anonyme')}
                        </span>
                      </div>
                      <h3 className="font-manga font-black italic text-2xl leading-tight mb-4 uppercase text-surface-text group-hover:text-accent-ink transition-colors">
                        {vn.title_a} <span className="text-accent-ink">×</span> {vn.title_b}
                      </h3>
                      <p className="text-[11px] leading-relaxed text-surface-muted line-clamp-3 italic">
                        "{vn.scenario_text?.substring(0, 120)}..."
                      </p>
                    </div>

                    <div className="pt-6 border-t border-surface-text/10 flex items-center justify-between">
                      <div className="flex items-center gap-4 text-surface-muted">
                        <div className="flex items-center gap-1">
                          <Heart className="w-4 h-4" />
                          <span className="text-[10px] font-black text-warning-ink">
                            {vn.likes_count || 0}
                          </span>
                        </div>
                        <div className="flex items-center gap-1">
                          <Clock className="w-4 h-4" />
                          <span className="text-[10px] font-black">5 min</span>
                        </div>
                      </div>
                      <Link to={`/forge/vn/${vn.id}/`} className="no-underline">
                        <div className="flex items-center gap-2 text-[10px] font-black uppercase tracking-widest text-accent-ink group-hover:gap-3 transition-all">
                          {t('games.theater.play', 'Jouer')} <ChevronRight className="w-3 h-3" />
                        </div>
                      </Link>
                    </div>
                  </div>
                </article>
              ))}
            </div>
          )}

          {/* Notice de l'atelier */}
          <div className="relative mt-32 p-10 md:p-12 rounded-2xl border border-surface-text/10 bg-surface-card flex flex-col md:flex-row items-center gap-12 text-center md:text-left overflow-hidden">
            <span
              className="font-manga pointer-events-none absolute -bottom-14 -right-4 text-[11rem] font-black italic leading-none text-accent-ink/[0.05]"
              aria-hidden
            >
              幕
            </span>
            <div className="relative flex-none">
              <div className="w-24 h-24 rounded-xl border border-shu/30 bg-shu/10 flex items-center justify-center -rotate-6">
                <BookOpen className="w-12 h-12 text-accent-ink" />
              </div>
            </div>
            <div className="relative">
              <h4 className="font-manga text-3xl font-black italic uppercase mb-4 tracking-tighter text-surface-text">
                Director's Cut v4.2
              </h4>
              <p className="text-sm leading-relaxed text-surface-muted max-w-3xl italic text-justify">
                {t(
                  'games.theater.legend_text',
                  "Chaque Visual Novel est une création unique générée par des réseaux de neurones récurrents. Ils s'adaptent dynamiquement à vos choix et peuvent être remixés par la communauté pour explorer des embranchements narratifs alternatifs.",
                )}
              </p>
            </div>
          </div>
        </div>
      </div>
    </AnimatedPage>
  );
};

export default TheaterPage;
