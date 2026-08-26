import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { BookOpen } from 'lucide-react';
import { apiClient } from '../../../utils/apiClient';
import { useAuthStore } from '../../../store/authStore';
import { ChapterBookmarkButton } from './ChapterBookmarkButton';
import { ChapterDownloadButton, type ApiChapter } from './ChapterDownloadButton';
import { ChapterReadBadge } from './ChapterReadBadge';
import { ChapterSelection } from './ChapterSelection';
import { useDownloadQueue } from '../offline/useDownloadQueue';
import { useServerEnqueue } from '../offline/useServerEnqueue';
import { useMangaProgress, mangaProgressKey } from '../progress/useMangaProgress';
import { markChaptersRead, putChapterBookmark } from '../progress/progressService';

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
    return (
      <p className="text-xs opacity-30 uppercase tracking-widest italic">
        Chargement des chapitres...
      </p>
    );
  }
  if (isError) {
    return (
      <p className="text-xs opacity-30 uppercase tracking-widest italic">
        Erreur lors du chargement des chapitres.
      </p>
    );
  }
  if (!data || data.length === 0) {
    return (
      <p className="text-xs opacity-30 uppercase tracking-widest italic">
        Aucun chapitre disponible.
      </p>
    );
  }

  // La liste filtrée est la SEULE que voient et le rendu et `ChapterSelection` :
  // sinon « Tous » sélectionnerait des chapitres invisibles, et le maj-clic
  // calculerait sa plage sur un ordre qui n'est pas celui affiché.
  const visible =
    bookmarksOnly && isAuthenticated
      ? data.filter((c) => byChapter.get(c.number)?.is_bookmarked)
      : data;

  return (
    <section>
      <h3 className="text-xs font-black uppercase opacity-40 mb-6 tracking-widest flex items-center gap-2">
        <BookOpen className="w-4 h-4 text-anime-accent" /> Chapitres
      </h3>
      {progressData?.resume && (
        <Link
          to={`/media/manga/${mediaId}/${progressData.resume.chapter_number}/`}
          className="mb-4 flex items-center justify-between rounded-2xl border border-anime-accent/30 bg-anime-accent/10 px-4 py-3 text-xs font-black uppercase tracking-widest text-anime-accent no-underline"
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
          className={`mb-4 rounded-xl border px-3 py-2 text-[10px] font-black uppercase tracking-[0.2em] transition-colors ${
            bookmarksOnly
              ? 'border-warning-ink/50 bg-[#FDB913]/10 text-warning-ink'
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
          <div className="space-y-2">
            {visible.length === 0 && (
              <p className="text-xs italic opacity-40">Aucun chapitre marqué.</p>
            )}
            {visible.map((chapter) => {
              // La source active ne rend PAS ce chapitre : ses pages en cache
              // appartiennent à l'ancienne source. Le laisser cliquable, c'est
              // lire Scan VF sous une fiche qui annonce « Mangakawaii ● active ».
              const indisponible = chapter.is_available === false;
              const motif = indisponible
                ? "Ce chapitre n'existe pas sur la source active. Rebasculez sur la source d'avant pour le lire."
                : undefined;
              return (
                <div
                  key={chapter.id}
                  className={`flex items-center justify-between p-4 bg-gray-900/50 rounded-2xl border border-surface-text/5 transition-colors ${
                    indisponible ? 'opacity-40' : 'hover:border-surface-text/10'
                  }`}
                >
                  {isSelecting && (
                    <input
                      type="checkbox"
                      aria-label={`Sélectionner le chapitre ${chapter.number}`}
                      checked={isSelected(chapter.number)}
                      readOnly
                      onClick={(e) => toggle(chapter.number, e.shiftKey)}
                      className="mr-3 h-4 w-4 rounded border-surface-text/25 accent-[#FDB913]"
                    />
                  )}
                  {indisponible ? (
                    <span
                      className="flex-1 cursor-not-allowed"
                      title={motif}
                      aria-disabled="true"
                      data-testid={`chapitre-indisponible-${chapter.number}`}
                    >
                      <span className="text-[10px] font-black opacity-30 uppercase mr-3">
                        #{chapter.number}
                      </span>
                      <span className="font-bold italic text-sm line-through">
                        {chapter.title || `Chapitre ${chapter.number}`}
                      </span>
                      <span className="ml-2 text-[10px] font-black uppercase tracking-widest text-warning-ink">
                        Absent de la source active
                      </span>
                    </span>
                  ) : (
                    <Link
                      to={`/media/manga/${mediaId}/${chapter.number}/`}
                      className="flex-1 no-underline text-current group"
                    >
                      <span className="text-[10px] font-black opacity-30 uppercase mr-3">
                        #{chapter.number}
                      </span>
                      <span className="font-bold italic text-sm group-hover:text-anime-accent transition-colors">
                        {chapter.title || `Chapitre ${chapter.number}`}
                      </span>
                    </Link>
                  )}
                  <div className="flex items-center gap-3">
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
                </div>
              );
            })}
          </div>
        )}
      </ChapterSelection>
    </section>
  );
};
