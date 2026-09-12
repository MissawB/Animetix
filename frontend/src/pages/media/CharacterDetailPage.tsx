import React from 'react';
import { useParams, Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { apiClient } from '../../utils/apiClient';
import { MediaMeta } from '../../seo/MediaMeta';
import type { MediaDetail } from '../../types';
import { AnimatedPage } from '../../components/ui/AnimatedPage';
import { CardSkeleton } from '../../components/ui/Skeleton';
import { useMediaCharacters } from '../../features/media/hooks/useMediaCharacters';
import { PersonHero } from './components/PersonHero';
import { SectionHeader } from './components/SectionHeader';
import { CharacterGrid } from './components/CharacterGrid';

/**
 * Fiche d'un personnage. Ce que la base porte, et rien d'autre : le nom, le
 * portrait, la biographie AniList (en anglais, servie telle quelle comme le
 * synopsis des œuvres), les favoris, et les œuvres résolues depuis
 * `metadata.origin` (`appears_in`, côté serveur). « Du même univers » est la
 * grille de personnages de la première de ces œuvres, l'endpoint qu'affiche
 * déjà la fiche d'œuvre. Les anciens « Archétype », « Alignement », « Calcul
 * des relations en cours » étaient des valeurs codées en dur.
 */

const SAME_UNIVERSE = 12;

const CharacterDetailPage: React.FC = () => {
  const { t } = useTranslation();
  const { characterId } = useParams<{ characterId: string }>();

  const {
    data: character,
    isLoading,
    isError,
  } = useQuery<MediaDetail>({
    queryKey: ['character-detail', characterId],
    queryFn: () => apiClient(`/api/v1/media/Character/${characterId}/`),
  });

  const works = character?.appears_in ?? [];
  const first = works[0];
  const { data: neighbours } = useMediaCharacters(first?.media_type, first?.id, SAME_UNIVERSE + 1);
  const sameUniverse = (neighbours?.characters ?? [])
    .filter((c) => String(c.id) !== String(characterId))
    .slice(0, SAME_UNIVERSE);

  // Echec DEFINITIF (chargement termine, toujours pas de fiche), par
  // opposition au chargement transitoire d'une navigation fiche -> fiche :
  // c'est ce que `MediaMeta` lit pour retenir ou lacher la derniere fiche.
  const notFound = !isLoading && (isError || !character);
  // Hisse au-dessus des trois branches (voir `MediaDetailPage`) : place dans
  // une branche, il serait demonte a chaque refetch.
  const meta = <MediaMeta item={character} notFound={notFound} />;

  if (isLoading)
    return (
      <>
        {meta}
        <div className="mx-auto max-w-7xl px-6 py-16">
          <CardSkeleton />
        </div>
      </>
    );

  if (isError || !character)
    return (
      <>
        {meta}
        <div className="mx-auto max-w-7xl px-6 py-32 text-center">
          <h2 className="mb-6 font-manga text-4xl font-black uppercase italic text-accent-ink">
            {t('media.person.character_not_found', 'Personnage introuvable')}
          </h2>
          <p className="mx-auto mb-12 max-w-[50ch] text-[17px] leading-[1.65] text-surface-text">
            {t(
              'media.person.character_not_found_desc',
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

  return (
    <>
      {meta}
      <AnimatedPage>
        <PersonHero
          kind="character"
          name={character.title}
          nativeName={character.title_native}
          image={character.image}
          origin={
            first ? { title: first.title, to: `/media/${first.media_type}/${first.id}/` } : null
          }
          facts={
            character.popularity != null && character.popularity > 0 ? (
              <span>
                {t('media.person.favourites', '{{n}} favoris sur AniList', {
                  n: character.popularity.toLocaleString('fr-FR'),
                })}
              </span>
            ) : undefined
          }
        />

        <div className="relative z-10 mx-auto max-w-7xl space-y-12 px-4 pb-24 pt-10 sm:px-6">
          <section>
            <SectionHeader title={t('media.person.portrait', 'Portrait')} />
            <p className="max-w-3xl text-[17px] leading-[1.65] text-surface-text">
              {character.description ||
                t(
                  'media.person.no_portrait',
                  'La base ne porte aucune biographie pour ce personnage.',
                )}
            </p>
          </section>

          <section>
            <SectionHeader title={t('media.person.appears_in', 'Apparaît dans')} />
            {works.length === 0 ? (
              <p className="max-w-3xl text-[17px] leading-[1.65] text-surface-muted">
                {t(
                  'media.person.no_work',
                  'La base ne rattache ce personnage à aucune œuvre du catalogue.',
                )}
              </p>
            ) : (
              <ul className="grid grid-cols-2 gap-x-5 gap-y-8 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-6">
                {works.map((w) => (
                  <li key={`${w.media_type}-${w.id}`}>
                    <Link
                      to={`/media/${w.media_type}/${w.id}/`}
                      className="group block no-underline focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-warning-ink"
                    >
                      <span className="block aspect-[2/3] overflow-hidden rounded-[4px] bg-surface-text/5 ring-1 ring-surface-text/10 transition-all group-hover:-translate-y-1 group-hover:ring-warning-ink/60">
                        {w.image ? (
                          <img
                            src={w.image}
                            alt=""
                            loading="lazy"
                            decoding="async"
                            className="h-full w-full object-cover"
                          />
                        ) : (
                          <span className="flex h-full w-full items-center justify-center text-4xl text-surface-text/20">
                            本
                          </span>
                        )}
                      </span>
                      <span className="mt-2 block text-[15px] font-semibold leading-snug text-surface-text line-clamp-2 group-hover:text-accent-ink">
                        {w.title}
                      </span>
                      <span className="mt-0.5 block text-[13px] text-surface-muted">
                        {[
                          w.media_type === 'Anime'
                            ? t('media.person.type_anime', 'anime')
                            : w.media_type === 'Manga'
                              ? t('media.person.type_manga', 'manga')
                              : t('media.person.type_movie', 'film'),
                          w.year,
                        ]
                          .filter(Boolean)
                          .join(', ')}
                      </span>
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </section>

          {first && sameUniverse.length > 0 && (
            <section>
              <SectionHeader title={t('media.person.same_universe', 'Du même univers')} />
              <CharacterGrid characters={sameUniverse} />
              <p className="mt-6 text-[15px] text-surface-muted">
                <Link
                  to={`/media/${first.media_type}/${first.id}/`}
                  className="text-accent-ink underline decoration-1 underline-offset-4"
                >
                  {t('media.person.all_characters', 'Tous les personnages de {{title}}', {
                    title: first.title,
                  })}
                </Link>
              </p>
            </section>
          )}
        </div>
      </AnimatedPage>
    </>
  );
};

export default CharacterDetailPage;
