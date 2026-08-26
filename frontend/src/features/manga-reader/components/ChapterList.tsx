import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { apiClient } from '../../../utils/apiClient';
import { useAuthStore } from '../../../store/authStore';
import { SectionHeader } from '../../../pages/media/components/SectionHeader';
import { ChapterBookmarkButton } from './ChapterBookmarkButton';
import { ChapterDownloadButton, type ApiChapter } from './ChapterDownloadButton';
import { ChapterReadBadge } from './ChapterReadBadge';
import { ChapterSelection } from './ChapterSelection';
import { withGaps } from './chapterRuns';
import { decouperTitre } from './chapterTitle';
import { useDownloadQueue } from '../offline/useDownloadQueue';
import { useServerEnqueue } from '../offline/useServerEnqueue';
import { useMangaProgress, mangaProgressKey } from '../progress/useMangaProgress';
import { markChaptersRead, putChapterBookmark } from '../progress/progressService';

const ETAT = 'text-xs uppercase tracking-widest italic text-surface-muted';

const FOCUS =
  'focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent-ink';

/** La barre d'un trou dans la série.
 *
 *  Elle porte le seul renseignement qu'une liste plate ne peut pas donner :
 *  cette source s'arrête, puis reprend beaucoup plus loin. */
function GapRule({ manquants }: { manquants: number }) {
  return (
    <li className="flex items-center gap-3 py-2 pl-3 pr-2" aria-hidden="true">
      <span className="h-px flex-1 bg-warning-ink/25" />
      <span className="flex-none font-manga text-[10px] font-black uppercase tracking-[0.12em] text-warning-ink">
        <span className="tabular-nums">{manquants}</span>{' '}
        {manquants > 1 ? 'chapitres absents' : 'chapitre absent'}
      </span>
      <span className="h-px flex-1 bg-warning-ink/25" />
    </li>
  );
}

export const ChapterList: React.FC<{ mediaId: string; mediaTitle: string }> = ({
  mediaId,
  mediaTitle,
}) => {
  const { data, isLoading, isError } = useQuery<ApiChapter[]>({
    queryKey: ['media', 'Manga', mediaId, 'chapters'],
    queryFn: () => apiClient(`/api/v1/media/Manga/${mediaId}/chapters/`),
  });

  const isAuthenticated = useAuthStore((s) => s.isAuthenticated);
  const { data: progressData, byChapter } = useMangaProgress(mediaId, isAuthenticated);
  const queryClient = useQueryClient();
  const addToQueue = useDownloadQueue((s) => s.add);

  // Disponibilité, motif d'indisponibilité et retour de succès : partagés avec
  // la popup Tachidesk (`useServerEnqueue`), pour que les deux points de
  // montage ne puissent pas diverger.
  // La file du serveur est partagée par tout le site (Suwayomi est
  // mono-utilisateur) : le backend la réserve au propriétaire.
  const isServerOwner = useAuthStore((s) => Boolean(s.user?.is_staff));
  const server = useServerEnqueue(mediaId, { isAuthenticated, isOwner: isServerOwner });

  const handleToggleRead = (chapterNumber: number, next: boolean) => {
    void markChaptersRead(mediaId, [chapterNumber], next).then(() =>
      queryClient.invalidateQueries({ queryKey: mangaProgressKey(mediaId) }),
    );
  };

  const [bookmarksOnly, setBookmarksOnly] = useState(false);

  const handleToggleBookmark = (chapterNumber: number, next: boolean) => {
    // Pas de mise à jour optimiste : on invalide et l'étoile reflète ce que le
    // serveur a réellement enregistré. Même motif que `handleToggleRead`.
    void putChapterBookmark(mediaId, chapterNumber, next).then(() =>
      queryClient.invalidateQueries({ queryKey: mangaProgressKey(mediaId) }),
    );
  };

  if (isLoading) {
    return <p className={ETAT}>Chargement des chapitres...</p>;
  }
  if (isError) {
    return <p className={ETAT}>Erreur lors du chargement des chapitres.</p>;
  }
  if (!data || data.length === 0) {
    return <p className={ETAT}>Aucun chapitre disponible.</p>;
  }

  // La liste filtrée est la SEULE que voient et le rendu et `ChapterSelection` :
  // sinon « Tous » sélectionnerait des chapitres invisibles, et le maj-clic
  // calculerait sa plage sur un ordre qui n'est pas celui affiché.
  const visible =
    bookmarksOnly && isAuthenticated
      ? data.filter((c) => byChapter.get(c.number)?.is_bookmarked)
      : data;

  // Les trous ne sont mesurables que sur la série ENTIÈRE. Filtrer sur les
  // signets en fabriquerait à chaque ligne : ils diraient alors quelque chose
  // du filtre, pas de la source.
  const rangs = withGaps(visible, (c) => c.number);
  const montrerLesTrous = !bookmarksOnly;

  return (
    <section>
      <SectionHeader title="Chapitres" />

      {progressData?.resume && (
        <Link
          to={`/media/manga/${mediaId}/${progressData.resume.chapter_number}/`}
          className={`mb-4 flex items-center justify-between rounded-xl border border-accent-ink/30 bg-accent-ink/10 px-4 py-3 font-manga text-[11px] font-black uppercase tabular-nums tracking-[0.12em] text-accent-ink no-underline transition-colors hover:bg-accent-ink/15 ${FOCUS}`}
        >
          Reprendre au chapitre {progressData.resume.chapter_number}
          <span className="opacity-60">
            {progressData.read_count}/{progressData.total_count} lus
          </span>
        </Link>
      )}
      {isAuthenticated && (
        <button
          type="button"
          aria-pressed={bookmarksOnly}
          onClick={() => setBookmarksOnly((on) => !on)}
          className={`mb-4 rounded-xl border px-3 py-2 font-manga text-[10px] font-black uppercase tracking-[0.12em] transition-colors ${FOCUS} ${
            bookmarksOnly
              ? 'border-warning-ink/50 bg-warning-ink/10 text-warning-ink'
              : 'border-surface-text/15 text-surface-muted hover:border-warning-ink hover:text-surface-text'
          }`}
        >
          Signets seulement
        </button>
      )}
      <ChapterSelection
        chapters={visible.map((c) => ({ number: c.number, title: c.title }))}
        // Anonyme : pas de raccourci « Non lus ». `byChapter` est vide sans
        // session, il prétendrait qu'aucun chapitre n'est lu.
        isReadByNumber={isAuthenticated ? (n) => Boolean(byChapter.get(n)?.is_read) : undefined}
        onConfirm={(numbers) =>
          void addToQueue(
            numbers.map((n) => ({
              mediaId,
              mediaTitle,
              chapterNumber: n,
              chapterTitle: data.find((c) => c.number === n)?.title || `Chapitre ${n}`,
            })),
          )
        }
        secondaryAction={
          server.canUse
            ? {
                label: 'Préparer sur le serveur',
                disabled: server.disabled,
                title: server.title,
                onConfirm: server.enqueue,
              }
            : undefined
        }
      >
        {({ isSelecting, isSelected, toggle }) => (
          <ul className="divide-y divide-surface-text/10 border-y border-surface-text/10">
            {visible.length === 0 && (
              <li className="py-4">
                <p className={ETAT}>Aucun chapitre marqué.</p>
              </li>
            )}
            {rangs.map(({ chapter, gapBefore }) => {
              // La source active ne rend PAS ce chapitre : ses pages en cache
              // appartiennent à l'ancienne source. Le laisser cliquable, c'est
              // lire Scan VF sous une fiche qui annonce « Mangakawaii ● active ».
              const indisponible = chapter.is_available === false;
              const motif = indisponible
                ? "Ce chapitre n'existe pas sur la source active. Rebasculez sur la source d'avant pour le lire."
                : undefined;
              const lu = Boolean(byChapter.get(chapter.number)?.is_read);
              // Le tome est le seul renseignement neuf du préfixe « Vol.11
              // Ch.93 - » ; le numéro, lui, est déjà dans sa colonne.
              const { volume, titre } = decouperTitre(chapter.title, chapter.number);
              const libelle = titre || `Chapitre ${chapter.number}`;
              const marqueTome = volume && (
                <span className="flex-none font-manga text-[10px] font-black uppercase tabular-nums tracking-[0.08em] text-surface-muted">
                  {volume}
                </span>
              );
              return (
                <React.Fragment key={chapter.id}>
                  {montrerLesTrous && gapBefore > 0 && <GapRule manquants={gapBefore} />}
                  <li
                    className={`group flex items-center gap-3 py-2.5 pl-1 pr-2 transition-colors ${
                      indisponible ? 'opacity-45' : 'hover:bg-surface-text/[0.04]'
                    }`}
                  >
                    {isSelecting && (
                      <input
                        type="checkbox"
                        aria-label={`Sélectionner le chapitre ${chapter.number}`}
                        checked={isSelected(chapter.number)}
                        readOnly
                        onClick={(e) => toggle(chapter.number, e.shiftKey)}
                        className={`ml-1 h-4 w-4 flex-none rounded border-surface-text/25 accent-accent-ink ${FOCUS}`}
                      />
                    )}
                    {/* Le numéro est suspendu dans sa propre colonne, en
                        chiffres tabulaires : une série de chapitres est une
                        colonne de nombres, pas une phrase. */}
                    <span
                      className={`w-12 flex-none text-right font-manga text-sm font-black italic tabular-nums transition-colors ${
                        indisponible
                          ? 'text-surface-muted line-through'
                          : lu
                            ? 'text-surface-muted'
                            : 'text-surface-text/45 group-hover:text-accent-ink'
                      }`}
                    >
                      {chapter.number}
                    </span>

                    {indisponible ? (
                      <span
                        className="flex min-w-0 flex-1 flex-wrap items-baseline gap-x-2"
                        title={motif}
                        aria-disabled="true"
                        data-testid={`chapitre-indisponible-${chapter.number}`}
                      >
                        {marqueTome}
                        <span className="truncate text-sm font-bold italic line-through">
                          {libelle}
                        </span>
                        <span className="flex-none font-manga text-[10px] font-black uppercase tracking-[0.12em] text-warning-ink">
                          Absent de la source active
                        </span>
                      </span>
                    ) : (
                      <>
                        {marqueTome}
                        <Link
                          to={`/media/manga/${mediaId}/${chapter.number}/`}
                          className={`min-w-0 flex-1 truncate text-sm font-bold italic no-underline transition-colors ${FOCUS} ${
                            lu ? 'text-surface-muted' : 'text-surface-text'
                          } hover:text-accent-ink`}
                        >
                          {libelle}
                        </Link>
                      </>
                    )}
                    <div className="flex flex-none items-center gap-2">
                      {isAuthenticated && (
                        <ChapterReadBadge
                          progress={byChapter.get(chapter.number)}
                          onToggleRead={(next) => handleToggleRead(chapter.number, next)}
                        />
                      )}
                      {isAuthenticated && (
                        <ChapterBookmarkButton
                          isBookmarked={Boolean(byChapter.get(chapter.number)?.is_bookmarked)}
                          onToggle={(next) => handleToggleBookmark(chapter.number, next)}
                        />
                      )}
                      {/* Télécharger un chapitre absent de la source active
                        rapporterait les pages de l'ANCIENNE source — même
                        mensonge que le lien, en pire : il se stocke. */}
                      {!indisponible && (
                        <ChapterDownloadButton
                          mediaId={mediaId}
                          mediaTitle={mediaTitle}
                          chapter={chapter}
                        />
                      )}
                    </div>
                  </li>
                </React.Fragment>
              );
            })}
          </ul>
        )}
      </ChapterSelection>
    </section>
  );
};
