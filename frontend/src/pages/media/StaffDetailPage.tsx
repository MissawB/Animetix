import React from 'react';
import { useParams, Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { apiClient } from '../../utils/apiClient';
import { MediaMeta } from '../../seo/MediaMeta';
import type { MediaDetail } from '../../types';
import { AnimatedPage } from '../../components/ui/AnimatedPage';
import { CardSkeleton } from '../../components/ui/Skeleton';
import { PersonHero } from './components/PersonHero';
import { SectionHeader } from './components/SectionHeader';

/**
 * Fiche d'un acteur. Les 314 « Actor » du catalogue viennent de TMDB : des
 * acteurs en prises de vues réelles (pas des seiyuu), avec un portrait, une
 * biographie et des titres `known_for` qui ne correspondent à aucun film du
 * catalogue — donc des mots, pas des liens. « Origine : Japon »,
 * « Influence Nexus : High Tier », « Source certifiée Nexus » étaient des
 * valeurs codées en dur.
 */

const StaffDetailPage: React.FC = () => {
  const { staffId } = useParams<{ staffId: string }>();
  const { t } = useTranslation();

  const {
    data: staff,
    isLoading,
    isError,
  } = useQuery<MediaDetail>({
    queryKey: ['staff-detail', staffId],
    queryFn: () => apiClient(`/api/v1/media/Actor/${staffId}/`),
  });

  // Echec DEFINITIF (chargement termine, toujours pas de fiche) : c'est ce
  // que `MediaMeta` lit pour retenir ou lacher la derniere fiche connue.
  const notFound = !isLoading && (isError || !staff);
  const meta = <MediaMeta item={staff} notFound={notFound} />;

  if (isLoading)
    return (
      <>
        {meta}
        <div className="mx-auto max-w-7xl px-6 py-16">
          <CardSkeleton />
        </div>
      </>
    );

  if (isError || !staff)
    return (
      <>
        {meta}
        <div className="mx-auto max-w-7xl px-6 py-32 text-center">
          <h2 className="mb-6 font-manga text-4xl font-black uppercase italic text-accent-ink">
            {t('media.person.actor_not_found', 'Acteur introuvable')}
          </h2>
          <p className="mx-auto mb-12 max-w-[50ch] text-[17px] leading-[1.65] text-surface-text">
            {t(
              'media.person.actor_not_found_desc',
              'Aucune fiche ne porte cet identifiant. Le lien est peut-être périmé.',
            )}
          </p>
          <Link
            to="/explore/"
            className="inline-flex items-center justify-center rounded-[2px] bg-shu px-5 py-2.5 font-manga text-sm font-black uppercase italic text-on-accent no-underline hover:bg-shu-bright"
          >
            {t('media.person.back', 'Explorer')}
          </Link>
        </div>
      </>
    );

  const titles = staff.known_for ?? [];

  return (
    <>
      {meta}
      <AnimatedPage>
        <PersonHero
          kind="actor"
          name={staff.title}
          nativeName={staff.title_native}
          image={staff.image}
        />

        <div className="relative z-10 mx-auto max-w-7xl space-y-12 px-4 pb-24 pt-10 sm:px-6">
          <section>
            <SectionHeader title={t('media.person.portrait', 'Portrait')} />
            <p className="max-w-3xl text-[17px] leading-[1.65] text-surface-text">
              {staff.description ||
                t(
                  'media.person.no_biography',
                  'La base ne porte aucune biographie pour cet acteur.',
                )}
            </p>
          </section>

          <section>
            <SectionHeader title={t('media.person.known_for', 'Connu pour')} />
            {titles.length === 0 ? (
              <p className="max-w-3xl text-[17px] leading-[1.65] text-surface-muted">
                {t('media.person.no_known_for', 'Aucun titre n’est rattaché à cet acteur.')}
              </p>
            ) : (
              <>
                <ul className="max-w-3xl border-t-2 border-surface-text text-[15px] leading-snug">
                  {titles.map((title) => (
                    <li
                      key={title}
                      className="border-b border-dotted border-surface-text/40 py-2.5"
                    >
                      {title}
                    </li>
                  ))}
                </ul>
                <p className="mt-4 max-w-3xl text-[13px] text-surface-muted">
                  {t(
                    'media.person.known_for_note',
                    'Titres tels que TMDB les donne : ces films ne sont pas dans le catalogue.',
                  )}
                </p>
              </>
            )}
          </section>
        </div>
      </AnimatedPage>
    </>
  );
};

export default StaffDetailPage;
