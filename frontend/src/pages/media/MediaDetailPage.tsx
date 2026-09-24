import React from 'react';
import { useParams, Link, Navigate } from 'react-router-dom';
import { Search, Star } from 'lucide-react';
import { useMediaDetail } from '../../features/media/hooks/useMediaDetail';
import { useMediaCharacters } from '../../features/media/hooks/useMediaCharacters';
import { Button } from '../../components/ui/Button';
import { AnimatedPage } from '../../components/ui/AnimatedPage';
import { CardSkeleton } from '../../components/ui/Skeleton';
import { ChapterList } from '../../features/manga-reader/components/ChapterList';
import { SourceBindingsSection } from '../../features/media/sources/SourceBindingsSection';
import { TrackerLinkCard } from '../../features/media/trackers/TrackerLinkCard';
import { useTranslation } from 'react-i18next';
import { DetailHero } from './components/DetailHero';
import { SectionHeader } from './components/SectionHeader';
import { SeiyuuGrid } from './components/SeiyuuGrid';
import { CharacterGrid } from './components/CharacterGrid';
import { CharacterGraph } from './components/CharacterGraph';
import { RelatedCarousel } from './components/RelatedCarousel';
import { MediaDetail } from '../../types';
import { MediaMeta } from '../../seo/MediaMeta';

/** Bande technique façon achevé d'imprimer : le registre factuel de l'œuvre. */
const Colophon: React.FC<{ item: MediaDetail }> = ({ item }) => {
  const { t } = useTranslation();
  const studio = [...new Set(item.studios ?? [])][0];
  const cells: Array<{ label: string; value: React.ReactNode }> = [];

  if (item.rating != null) {
    cells.push({
      label: t('media.detail.rating', 'Note'),
      value: (
        <span className="flex items-center gap-1.5 font-manga text-lg font-black italic text-warning-ink">
          <Star className="h-4 w-4" fill="currentColor" aria-hidden="true" />
          {item.rating.toFixed(1)}
          <span className="text-[10px] font-bold not-italic tracking-widest text-surface-muted">
            / 100
          </span>
        </span>
      ),
    });
  }
  if (item.year) {
    cells.push({ label: t('media.detail.year', 'Année'), value: item.year });
  }
  if (studio) {
    cells.push({ label: 'Studio', value: studio });
  }
  if (item.author) {
    cells.push({ label: t('media.detail.author', 'Auteur'), value: item.author });
  }
  if (item.popularity != null) {
    cells.push({
      label: t('media.detail.popularity', 'Popularité'),
      value: item.popularity.toLocaleString('fr-FR'),
    });
  }

  if (cells.length === 0) return null;

  return (
    <dl
      className="grid gap-px overflow-hidden rounded-xl border border-surface-text/10 bg-surface-text/10"
      style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(160px, 1fr))' }}
    >
      {cells.map(({ label, value }) => (
        <div key={label} className="bg-surface-card px-5 py-4">
          <dt className="text-[9px] font-black uppercase tracking-[0.25em] text-surface-muted">
            {label}
          </dt>
          <dd className="mt-1 text-sm font-bold text-surface-text">{value}</dd>
        </div>
      ))}
    </dl>
  );
};

const CHARACTERS_PAGE_SIZE = 18;
// Même plafond que `MAX_THEMES` dans `backend/api/animetix/seo/media.py` : le
// serveur pré-rend exactement ce que la page affiche.
const MAX_THEMES = 10;

const normalize = (s: string) => s.toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '');

/** Grille des personnages : recherche + pagination, liste complète à la demande. */
const CharactersSection: React.FC<{ mediaType?: string; itemId?: string }> = ({
  mediaType,
  itemId,
}) => {
  const { t } = useTranslation();
  const [showAll, setShowAll] = React.useState(false);
  const [query, setQuery] = React.useState('');
  const [page, setPage] = React.useState(0);
  const [view, setView] = React.useState<'grid' | 'graph'>('grid');
  const { data } = useMediaCharacters(mediaType, itemId, showAll ? 500 : undefined);
  const characters = data?.characters ?? [];
  const total = data?.total ?? characters.length;

  if (characters.length === 0) return null;

  const filtered = query.trim()
    ? characters.filter((c) => normalize(c.name).includes(normalize(query)))
    : characters;
  const pageCount = Math.max(1, Math.ceil(filtered.length / CHARACTERS_PAGE_SIZE));
  const safePage = Math.min(page, pageCount - 1);
  const visible = filtered.slice(
    safePage * CHARACTERS_PAGE_SIZE,
    (safePage + 1) * CHARACTERS_PAGE_SIZE,
  );

  const onQueryChange = (value: string) => {
    setQuery(value);
    setPage(0);
    // chercher implique chercher parmi TOUS les personnages
    if (value.trim() && !showAll) setShowAll(true);
  };

  const pagerButton =
    'rounded-full border border-surface-text/15 px-4 py-2 text-xs font-black uppercase tracking-widest text-surface-muted transition-colors hover:border-surface-text/40 hover:text-surface-text disabled:cursor-not-allowed disabled:opacity-30 disabled:hover:border-surface-text/15 disabled:hover:text-surface-muted focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-warning-ink';

  return (
    <section>
      <SectionHeader title={t('media.detail.characters', 'Personnages')} />
      <div className="mb-6 flex flex-wrap items-center justify-between gap-4">
        <div className="flex flex-wrap items-center gap-4">
          <div
            role="group"
            aria-label={t('media.detail.characters_view', 'Affichage des personnages')}
            className="flex overflow-hidden rounded-full border border-surface-text/15"
          >
            {(
              [
                { key: 'grid', label: t('media.detail.view_grid', 'Grille') },
                { key: 'graph', label: t('media.detail.view_graph', 'Graphe') },
              ] as const
            ).map(({ key, label }) => (
              <button
                key={key}
                type="button"
                onClick={() => setView(key)}
                aria-pressed={view === key}
                className={`px-5 py-2 text-xs font-black uppercase tracking-widest transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-warning-ink ${
                  view === key
                    ? 'bg-shu text-on-accent'
                    : 'text-surface-muted hover:text-surface-text'
                }`}
              >
                {label}
              </button>
            ))}
          </div>
          {view === 'grid' && (
            <div className="flex items-center gap-2 border-b border-surface-text/20 px-1 py-2 transition-colors focus-within:border-warning-ink">
              <Search className="h-4 w-4 text-surface-muted" aria-hidden="true" />
              <input
                type="search"
                value={query}
                onChange={(e) => onQueryChange(e.target.value)}
                placeholder={t('media.detail.search_character', 'Rechercher un personnage…')}
                aria-label={t('media.detail.search_character_label', 'Rechercher un personnage')}
                className="w-52 bg-transparent text-sm text-surface-text outline-none placeholder:text-surface-muted"
              />
            </div>
          )}
        </div>
        {view === 'grid' && !showAll && total > characters.length && (
          <button
            type="button"
            onClick={() => setShowAll(true)}
            className="rounded-full border border-surface-text/15 px-6 py-2.5 text-xs font-black uppercase tracking-widest text-surface-muted transition-colors hover:border-warning-ink hover:text-surface-text focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-warning-ink"
          >
            {t('media.detail.show_all_characters', 'Voir les {{count}} personnages', {
              count: total,
            })}
          </button>
        )}
      </div>

      {view === 'graph' ? (
        <CharacterGraph mediaType={mediaType} itemId={itemId} />
      ) : visible.length > 0 ? (
        <CharacterGrid characters={visible} />
      ) : (
        <p className="py-12 text-center text-sm text-surface-muted">
          {t(
            'media.detail.no_character_match',
            'Aucun personnage ne correspond. Modifie ta recherche.',
          )}
        </p>
      )}

      {view === 'grid' && pageCount > 1 && (
        <nav
          aria-label={t('media.detail.characters_pagination', 'Pagination des personnages')}
          className="mt-6 flex items-center justify-center gap-4"
        >
          <button
            type="button"
            onClick={() => setPage(safePage - 1)}
            disabled={safePage === 0}
            aria-label={t('media.detail.previous_page', 'Page précédente')}
            className={pagerButton}
          >
            ←
          </button>
          <span className="text-xs font-black uppercase tracking-widest text-surface-muted">
            {safePage + 1} <span className="text-surface-muted">/ {pageCount}</span>
          </span>
          <button
            type="button"
            onClick={() => setPage(safePage + 1)}
            disabled={safePage >= pageCount - 1}
            aria-label={t('media.detail.next_page', 'Page suivante')}
            className={pagerButton}
          >
            →
          </button>
        </nav>
      )}
    </section>
  );
};

// Une personne n'est pas une œuvre : `/media/Character/422/` et
// `/media/Actor/18897/` (vieux liens, résultats déjà en cache) renvoient vers
// la fiche de personne, sans charger l'œuvre qu'ils ne sont pas.
const PERSON_ROUTES: Record<string, string> = { Character: '/character/', Actor: '/staff/' };

const MediaDetailPage: React.FC = () => {
  const { t } = useTranslation();
  const { mediaType, itemId } = useParams<{ mediaType: string; itemId: string }>();
  const personRoute = mediaType ? PERSON_ROUTES[mediaType] : undefined;
  const {
    data: item,
    isLoading,
    isError,
  } = useMediaDetail(personRoute ? undefined : mediaType || 'Anime', itemId || '') as {
    data: MediaDetail | undefined;
    isLoading: boolean;
    isError: boolean;
  };

  // Echec DEFINITIF (chargement termine, toujours pas d'oeuvre) par
  // opposition au chargement transitoire d'une navigation fiche -> fiche
  // (ou `item` repasse aussi par `undefined`, mais `isLoading` reste vrai).
  // Voir `MediaMeta` (`seo/MediaMeta.tsx`) : c'est cette distinction qui lui
  // permet de savoir s'il doit retenir la derniere oeuvre connue ou
  // l'abandonner au profit d'un titre « introuvable ».
  const notFound = !isLoading && (isError || !item);

  if (personRoute && itemId) {
    return <Navigate to={`${personRoute}${itemId}/`} replace />;
  }

  let content: React.ReactNode;
  if (isLoading) {
    content = (
      <div className="mx-auto max-w-7xl px-6 py-16">
        <CardSkeleton />
      </div>
    );
  } else if (isError || !item) {
    content = (
      <div className="mx-auto max-w-7xl px-6 py-32 text-center">
        <h2 className="mb-6 font-manga text-4xl font-black uppercase italic text-accent-ink">
          {t('media.detail.not_found', 'Œuvre introuvable')}
        </h2>
        <p className="mb-12 font-bold uppercase tracking-widest text-surface-muted">
          {t('media.detail.not_found_desc', 'Le Nexus s’est peut-être effondré…')}
        </p>
        <Button as={Link} to="/explore/" variant="outline">
          {t('media.detail.back_nexus', 'RETOURNER AU NEXUS')}
        </Button>
      </div>
    );
  } else {
    content = (
      <AnimatedPage>
        <DetailHero item={item} mediaType={mediaType || 'Anime'} itemId={itemId || ''} />

        <div className="relative z-10 mx-auto max-w-7xl space-y-12 px-4 pb-24 sm:px-6">
          <section className="pt-8">
            <Colophon item={item} />
          </section>

          <section>
            <SectionHeader title="Synopsis" />
            <p className="max-w-3xl text-sm font-medium leading-relaxed">
              {item.description ||
                t('media.detail.no_synopsis', 'Aucun synopsis disponible dans le Nexus.')}
            </p>
          </section>

          <CharactersSection key={`${mediaType}-${itemId}`} mediaType={mediaType} itemId={itemId} />

          {mediaType?.toLowerCase() === 'manga' && itemId && (
            <>
              {/* AVANT la liste de chapitres : c'est la source active qui
                  décide de ce que cette liste affiche. */}
              <SourceBindingsSection mediaId={itemId} mangaTitle={item.title} />
              <ChapterList mediaId={itemId} mediaTitle={item.title} />
              <TrackerLinkCard mediaId={itemId} />
            </>
          )}

          {item.seiyuu && item.seiyuu.length > 0 && (
            <section>
              <SectionHeader title={t('media.detail.seiyuu', 'Seiyuu')} />
              <SeiyuuGrid seiyuu={item.seiyuu} />
            </section>
          )}

          {item.tags && item.tags.length > 0 && (
            <section>
              <SectionHeader title={t('media.detail.themes', 'Thèmes')} />
              <ul className="flex flex-wrap gap-2">
                {item.tags.slice(0, MAX_THEMES).map((tag: string) => (
                  <li
                    key={tag}
                    className="rounded-sm border border-surface-text/15 px-2.5 py-1 text-xs font-semibold text-surface-text"
                  >
                    {tag}
                  </li>
                ))}
              </ul>
            </section>
          )}

          {item.neighbours && item.neighbours.length > 0 && (
            <section>
              <SectionHeader title={t('media.detail.neighbours', 'Proches selon Animetix')} />
              <p className="mb-4 text-sm text-surface-muted">
                {t(
                  'media.detail.neighbours_hint',
                  'Les œuvres dont le synopsis est le plus proche de celui-ci dans notre espace vectoriel.',
                )}
              </p>
              <ul className="flex flex-wrap gap-2">
                {item.neighbours.map((n) => (
                  <li key={`${n.media_type}-${n.id}`}>
                    <Link
                      to={`/media/${n.media_type}/${n.id}/`}
                      className="inline-block rounded-sm border border-surface-text/15 px-3 py-1.5 text-sm font-semibold text-surface-text underline-offset-4 hover:underline"
                    >
                      {n.title}
                    </Link>
                  </li>
                ))}
              </ul>
            </section>
          )}

          {item.micro_tags && item.micro_tags.length > 0 && (
            <section>
              <SectionHeader title={t('media.detail.micro_tags', 'Micro-Tags IA')} />
              <div className="flex flex-wrap gap-2">
                {item.micro_tags.slice(0, 10).map((tag: string) => (
                  <span
                    key={tag}
                    className="rounded-sm border border-shu/40 px-2.5 py-1 text-[9px] font-bold uppercase tracking-widest text-accent-ink"
                  >
                    {tag}
                  </span>
                ))}
              </div>
            </section>
          )}

          {item.related_items && item.related_items.length > 0 && (
            <section className="!mt-20">
              <SectionHeader
                title={t('media.detail.related_works', 'Œuvres Liées dans le Graphe')}
              />
              <RelatedCarousel items={item.related_items} mediaType={mediaType || 'Anime'} />
            </section>
          )}
        </div>

        <style>{`
          .no-scrollbar::-webkit-scrollbar { display: none; }
          .no-scrollbar { -ms-overflow-style: none; scrollbar-width: none; }
        `}</style>
      </AnimatedPage>
    );
  }

  // `MediaMeta` est hisse au-dessus des trois branches de rendu (chargement,
  // erreur, succes) : c'est un frere fixe en tete du fragment, jamais dans
  // une branche conditionnelle, pour rester une instance continue sur toute
  // la vie de `mediaType`/`itemId`. Entre deux fiches, `useMediaDetail` fait
  // repasser `item` par `undefined` le temps du refetch (pas de
  // placeholderData/keepPreviousData) et la page rebascule sur le squelette
  // -- si `MediaMeta` n'existait que dans la branche succes (ou si sa racine
  // changeait de type entre les branches), ce changement le demonterait et
  // React retirerait les balises qu'il avait hissees pour l'oeuvre
  // precedente, alors que rien de nouveau n'est encore la pour les
  // remplacer. Rester monte ne suffit pas a lui seul (avec `item` undefined
  // il rendrait quand meme `null`) : c'est la retention interne de
  // `MediaMeta` (voir `seo/MediaMeta.tsx`) qui comble le reste en gardant
  // l'affichage de l'oeuvre precedente jusqu'a l'arrivee de la suivante.
  return (
    <>
      <MediaMeta item={item} notFound={notFound} />
      {content}
    </>
  );
};

export default MediaDetailPage;
