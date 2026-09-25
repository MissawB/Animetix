import React, { useCallback, useMemo, useState } from 'react';
import { Modal } from '../../../../components/ui/Modal';
import { Loader2, ChevronRight, ChevronDown, Heart, ArrowUp, ArrowDown } from 'lucide-react';
import type { Manga, Chapter, MangaDetails } from '../types';
import type { ChapterProgress } from '../../../../features/manga-reader/progress/progressService';
import { ChapterReadBadge } from '../../../../features/manga-reader/components/ChapterReadBadge';
import { ChapterSelection } from '../../../../features/manga-reader/components/ChapterSelection';
import { useDownloadQueue } from '../../../../features/manga-reader/offline/useDownloadQueue';
import { useAuthStore } from '../../../../store/authStore';
import { useServerEnqueue } from '../../../../features/manga-reader/offline/useServerEnqueue';
import { exploreService } from '../../../../features/explore/services/exploreService';
import { SourceHealthNotice } from '../../../../features/media/library/SourceHealthNotice';

interface MangaDetailModalProps {
  isOpen: boolean;
  selectedManga: Manga | null;
  mangaDetails: MangaDetails | null;
  chapters: Chapter[];
  loadingDetails: boolean;
  importStatus: string | null;
  importingChapter: string | null;
  onClose: () => void;
  onReadChapter: (chapter: Chapter) => void;
  getProxiedImageUrl: (url: string) => string;
  isFavorited?: boolean;
  favoriteStatus?: 'reading' | 'completed' | 'plan_to_read' | null;
  togglingFavorite?: boolean;
  onToggleFavorite?: () => void;
  onUpdateFavoriteStatus?: (status: 'reading' | 'completed' | 'plan_to_read') => void;
  progressByChapter?: Map<number, ChapterProgress>;
  progressSummary?: {
    resume: { chapter_number: number } | null;
    read_count: number;
    total_count: number;
  } | null;
  onToggleChapterRead?: (chapterNumber: number, next: boolean) => void;
  /** Clé composite `suwayomi:<source>:<id>` calculée par `useTachideskExplorer`
   *  (même valeur que celle qui alimente le suivi de lecture ci-dessus).
   *  `undefined` tant qu'aucune œuvre n'est sélectionnée. */
  progressMediaId?: string;
  /** Id de la source de l'ŒUVRE OUVERTE — pas celle du sélecteur, dont elle
   *  diffère dès que la carte vient d'une section multi-source. Nécessaire pour
   *  importer l'œuvre dans le catalogue local avant de mettre des chapitres en
   *  file (voir `onConfirm` plus bas : sans cet import, `GET .../chapters/<n>/`
   *  rend 404), et l'import doit se faire au nom de la BONNE source. */
  mangaSource?: string;
}

const STATUS_LABEL: Record<string, string> = {
  ONGOING: 'En cours',
  COMPLETED: 'Terminé',
  LICENSED: 'Licencié',
  PUBLISHING_FINISHED: 'Publication terminée',
  CANCELLED: 'Annulé',
  ON_HIATUS: 'En pause',
  UNKNOWN: '',
};

const MangaDetailModalComponent: React.FC<MangaDetailModalProps> = ({
  isOpen,
  selectedManga,
  mangaDetails,
  chapters,
  loadingDetails,
  importStatus,
  importingChapter,
  onClose,
  onReadChapter,
  getProxiedImageUrl,
  isFavorited = false,
  favoriteStatus = null,
  togglingFavorite = false,
  onToggleFavorite,
  onUpdateFavoriteStatus,
  progressByChapter,
  progressSummary,
  onToggleChapterRead,
  progressMediaId,
  mangaSource,
}) => {
  // Le suivi de lecture n'est branché (par le hook appelant) que pour un
  // utilisateur connecté : son absence EST le signal « visiteur anonyme ».
  const progressTrackingEnabled = !!onToggleChapterRead;
  // Tri des chapitres : croissant (1→N) par défaut, ou décroissant.
  const [sortDesc, setSortDesc] = useState(false);
  const addToQueue = useDownloadQueue((s) => s.add);

  // `progressTrackingEnabled` sert de signal « session valide » : c'est
  // `useTachideskExplorer` qui le calcule depuis `useAuthStore` et le fait
  // taire en `undefined` pour un visiteur anonyme — une seconde souscription
  // au store ici serait redondante. `active: isOpen` parce que ce composant
  // reste monté en permanence sur la page explorer (seul `Modal` conditionne
  // le rendu DOM, pas les Hooks au-dessus).
  // Souscription au store distincte de `progressTrackingEnabled` : celui-ci
  // encode l'authentification, pas le statut propriétaire, qui n'est encodé
  // nulle part ailleurs. Elle n'est donc pas redondante.
  const isServerOwner = useAuthStore((s) => Boolean(s.user?.is_staff));
  const server = useServerEnqueue(progressMediaId || '', {
    isAuthenticated: Boolean(progressTrackingEnabled),
    // La file du serveur est partagée par tout le site (Suwayomi est
    // mono-utilisateur) : le backend la réserve au propriétaire.
    isOwner: isServerOwner,
    active: isOpen,
  });

  const titles = useMemo(() => {
    const list = [selectedManga?.title, mangaDetails?.title].filter(Boolean) as string[];
    return Array.from(new Set(list.map((t) => t.trim())));
  }, [selectedManga?.title, mangaDetails?.title]);

  const sortedChapters = useMemo(() => {
    const arr = [...chapters];
    arr.sort((a, b) =>
      sortDesc ? b.chapterNumber - a.chapterNumber : a.chapterNumber - b.chapterNumber,
    );
    return arr;
  }, [chapters, sortDesc]);

  // Le chemin de LECTURE importe l'œuvre au catalogue local avant de naviguer
  // (voir `handleReadChapter` dans `useTachideskExplorer`) : l'exécutant de la
  // file demande `GET /api/v1/media/Manga/<extId>/chapters/<n>/`, qui rend 404
  // tant que l'œuvre n'y est pas. Empiler des chapitres d'un manga jamais lu
  // sans cet import produit donc un échec par chapitre — 37 échecs annoncés
  // pour 37 chapitres. Le même import, appelé UNE fois ici, évite ça ; s'il
  // échoue, on ne met rien en file (le toast d'erreur vient de `apiClient`,
  // qui ne reçoit pas `skipToast` sur cet appel).
  const handleConfirmQueue = useCallback(
    async (numbers: number[]) => {
      if (!selectedManga || !mangaSource) return;
      try {
        await exploreService.importSuwayomiManga({
          sourceId: mangaSource,
          suwayomiMangaId: selectedManga.id,
        });
      } catch {
        // `apiClient` (pas de `skipToast` sur cet appel) affiche déjà l'échec :
        // ne rien empiler suffit ici, pas de toast redondant.
        return;
      }

      await addToQueue(
        numbers.map((n) => ({
          // Le composite, pas l'id Suwayomi brut : c'est l'`external_id`
          // que le backend connaît ET le `mediaId` de la route du lecteur.
          // Sous l'id brut, les chapitres seraient rangés à une clé que le
          // lecteur ne consulte jamais — téléchargés et invisibles.
          mediaId: progressMediaId || '',
          mediaTitle: titles[0] || selectedManga.title || '',
          chapterNumber: n,
          chapterTitle: sortedChapters.find((c) => c.chapterNumber === n)?.name || `Chapitre ${n}`,
        })),
      );
    },
    [addToQueue, progressMediaId, selectedManga, mangaSource, sortedChapters, titles],
  );

  const rawStatus = mangaDetails?.status || '';
  const status = rawStatus ? (STATUS_LABEL[rawStatus] ?? rawStatus) : '';
  const genres = mangaDetails?.genre ?? [];

  return (
    <Modal
      isOpen={isOpen}
      onClose={onClose}
      size="xl"
      title={
        <span className="font-manga uppercase italic tracking-tight">
          {titles[0] || selectedManga?.title || 'Œuvre'}
        </span>
      }
      ariaDescription="Détails de l'œuvre : titre, description et liste des chapitres."
      contentClassName="!bg-surface-card !border-surface-text/10"
    >
      <div className="space-y-6">
        {/* Affiche + informations */}
        <div className="flex flex-col gap-6 sm:flex-row">
          <div className="mx-auto w-40 flex-shrink-0 self-start overflow-hidden rounded-xl border border-surface-text/10 bg-surface-bg sm:mx-0">
            <img
              src={getProxiedImageUrl(selectedManga?.thumbnailUrl || '')}
              alt={titles[0] || ''}
              className="block h-auto w-full"
              loading="lazy"
              decoding="async"
            />
          </div>

          <div className="min-w-0 flex-1 space-y-3">
            {/* Titre(s) */}
            <div className="space-y-0.5">
              {titles.map((t, i) => (
                <h3
                  key={t}
                  className={
                    i === 0
                      ? 'font-manga text-xl font-black uppercase italic leading-tight text-surface-text'
                      : 'text-sm font-bold italic text-surface-muted'
                  }
                >
                  {t}
                </h3>
              ))}
            </div>

            {/* Méta */}
            <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-surface-muted">
              {mangaDetails?.author && (
                <span>
                  <span className="text-surface-muted">Auteur : </span>
                  <span className="text-surface-text/90">{mangaDetails.author}</span>
                </span>
              )}
              {status && (
                <span>
                  <span className="text-surface-muted">Statut : </span>
                  <span className="text-surface-text/90">{status}</span>
                </span>
              )}
              <span>
                <span className="text-surface-muted">Chapitres : </span>
                <span className="tabular-nums text-surface-text/90">{chapters.length}</span>
              </span>
            </div>

            {/* Genres */}
            {genres.length > 0 && (
              <div className="flex flex-wrap gap-1.5">
                {genres.slice(0, 14).map((g) => (
                  <span
                    key={g}
                    className="rounded-full border border-surface-text/10 bg-surface-text/[0.04] px-2.5 py-0.5 text-[10px] font-bold text-surface-muted"
                  >
                    {g}
                  </span>
                ))}
              </div>
            )}

            {/* Suivi (favori) */}
            <div className="flex flex-wrap items-center gap-2 pt-1">
              {onToggleFavorite && (
                <button
                  type="button"
                  onClick={onToggleFavorite}
                  disabled={togglingFavorite}
                  className={`flex items-center gap-1.5 rounded-xl border px-3 py-1.5 text-[10px] font-black uppercase italic tracking-wider transition-colors ${
                    isFavorited
                      ? 'border-warning-ink/40 bg-kin/10 text-warning-ink hover:bg-kin/20'
                      : 'border-surface-text/15 bg-surface-text/[0.04] text-surface-muted hover:text-surface-text'
                  }`}
                >
                  {togglingFavorite ? (
                    <Loader2 className="h-3 w-3 animate-spin" />
                  ) : (
                    <Heart
                      className={`h-3 w-3 ${isFavorited ? 'fill-current text-warning-ink' : ''}`}
                    />
                  )}
                  {isFavorited ? 'Suivi' : 'Suivre'}
                </button>
              )}
              {isFavorited && onUpdateFavoriteStatus && (
                <div className="relative">
                  <select
                    value={favoriteStatus || 'plan_to_read'}
                    disabled={togglingFavorite}
                    onChange={(e) =>
                      onUpdateFavoriteStatus(
                        e.target.value as 'reading' | 'completed' | 'plan_to_read',
                      )
                    }
                    className="cursor-pointer appearance-none rounded-xl border border-surface-text/10 bg-surface-text/[0.04] py-1.5 pl-3 pr-8 text-[10px] font-black uppercase tracking-wider text-surface-text/80 outline-none transition-colors hover:bg-surface-text/[0.08]"
                  >
                    <option value="reading" className="bg-surface-card text-surface-text">
                      En cours
                    </option>
                    <option value="plan_to_read" className="bg-surface-card text-surface-text">
                      À lire
                    </option>
                    <option value="completed" className="bg-surface-card text-surface-text">
                      Terminé
                    </option>
                  </select>
                  <ChevronDown className="pointer-events-none absolute right-2.5 top-1/2 h-3 w-3 -translate-y-1/2 text-surface-muted" />
                </div>
              )}
            </div>
          </div>
        </div>

        {/* Description */}
        <div>
          <h4 className="mb-2 flex items-center gap-2 font-manga text-xs font-black uppercase tracking-widest text-surface-muted">
            <span className="h-3 w-1 flex-none bg-shu" aria-hidden />
            Description
          </h4>
          {mangaDetails?.description ? (
            <p className="whitespace-pre-line text-sm leading-relaxed text-surface-text/75">
              {mangaDetails.description}
            </p>
          ) : loadingDetails ? (
            <p className="text-sm text-surface-muted">Chargement de la description…</p>
          ) : (
            <p className="text-sm italic text-surface-muted">Aucune description disponible.</p>
          )}
        </div>

        {importStatus && (
          <div className="flex items-center gap-3 rounded-xl border border-warning-ink/25 bg-kin/10 p-3.5 text-xs font-semibold text-warning-ink">
            <Loader2 className="h-4 w-4 flex-shrink-0 animate-spin" />
            <div>{importStatus}</div>
          </div>
        )}

        {/* Chapitres */}
        <div>
          <div className="mb-3 flex items-center justify-between gap-3">
            <h4 className="flex items-center gap-2 font-manga text-xs font-black uppercase tracking-widest text-surface-muted">
              <span className="h-3 w-1 flex-none bg-shu" aria-hidden />
              Chapitres
              <span className="rounded-full bg-surface-text/5 px-2 py-0.5 text-[10px] tabular-nums text-surface-muted">
                {chapters.length}
              </span>
              {progressTrackingEnabled && progressSummary && (
                <span className="rounded-full bg-kin/10 px-2 py-0.5 text-[10px] tabular-nums text-warning-ink">
                  {progressSummary.read_count}/{progressSummary.total_count} lus
                </span>
              )}
            </h4>
            <button
              type="button"
              onClick={() => setSortDesc((v) => !v)}
              disabled={chapters.length === 0}
              title="Inverser l'ordre des chapitres"
              className="inline-flex items-center gap-1.5 rounded-lg border border-surface-text/15 px-3 py-1.5 text-[10px] font-black uppercase tracking-wider text-surface-muted transition-colors hover:border-warning-ink hover:text-surface-text disabled:opacity-40"
            >
              {sortDesc ? (
                <ArrowDown className="h-3.5 w-3.5" />
              ) : (
                <ArrowUp className="h-3.5 w-3.5" />
              )}
              {sortDesc ? 'Décroissant' : 'Croissant'}
            </button>
          </div>

          {!progressTrackingEnabled && (
            <span className="mb-3 block text-[10px] font-medium normal-case text-surface-muted">
              Connecte-toi pour suivre ta lecture
            </span>
          )}

          {progressTrackingEnabled && progressSummary?.resume && (
            <button
              type="button"
              onClick={() => {
                const target = chapters.find(
                  (c) => c.chapterNumber === progressSummary.resume?.chapter_number,
                );
                if (target) onReadChapter(target);
              }}
              className="mb-3 flex w-full items-center justify-between rounded-2xl border border-warning-ink/30 bg-kin/10 px-4 py-3 text-left text-xs font-black uppercase tracking-widest text-warning-ink transition-colors hover:bg-kin/15"
            >
              Reprendre au chapitre {progressSummary.resume.chapter_number}
              <span className="opacity-60">
                {progressSummary.read_count}/{progressSummary.total_count} lus
              </span>
            </button>
          )}

          {loadingDetails ? (
            <div className="flex flex-col items-center justify-center gap-3 py-12 text-surface-muted">
              <Loader2 className="h-6 w-6 animate-spin text-warning-ink" />
              <p className="text-xs font-medium">Récupération des chapitres…</p>
            </div>
          ) : chapters.length === 0 ? (
            <div className="rounded-2xl border border-dashed border-surface-text/10 py-12 text-center text-xs font-semibold text-surface-muted">
              Aucun chapitre indexé pour ce manga.
              {/* Œuvre SUIVIE sans chapitre : sa source la sert-elle encore ?
                  La sonde est bornée aux œuvres de la bibliothèque côté API. */}
              {isFavorited && progressMediaId && mangaSource && selectedManga && (
                <SourceHealthNotice
                  externalId={progressMediaId}
                  title={selectedManga.title}
                  sourceId={mangaSource}
                  onMigrated={onClose}
                />
              )}
            </div>
          ) : (
            <ChapterSelection
              chapters={sortedChapters.map((c) => ({ number: c.chapterNumber, title: c.name }))}
              // `progressTrackingEnabled` porte déjà le gating anonyme (posé par
              // `useTachideskExplorer`, cf. plus haut) : la popup affiche bien des
              // pastilles de lecture pour un utilisateur connecté, donc le
              // raccourci « Non lus » doit suivre la même règle, pas rester figé
              // à `undefined` comme si la popup n'avait jamais de progression.
              isReadByNumber={
                progressTrackingEnabled
                  ? (n) => Boolean(progressByChapter?.get(n)?.is_read)
                  : undefined
              }
              onConfirm={(numbers) => void handleConfirmQueue(numbers)}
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
                <div className="max-h-[45vh] space-y-2 overflow-y-auto pr-1">
                  {sortedChapters.map((ch) => (
                    <div
                      key={ch.id}
                      className="group flex items-center justify-between rounded-xl border border-surface-text/5 bg-surface-bg p-3 transition-colors hover:border-surface-text/15"
                    >
                      {isSelecting && (
                        <input
                          type="checkbox"
                          aria-label={`Sélectionner le chapitre ${ch.chapterNumber}`}
                          checked={isSelected(ch.chapterNumber)}
                          readOnly
                          onClick={(e) => toggle(ch.chapterNumber, e.shiftKey)}
                          className="mr-3 h-4 w-4 flex-shrink-0 rounded border-surface-text/25 accent-kin"
                        />
                      )}
                      <div className="flex min-w-0 flex-col pr-4">
                        <span className="line-clamp-1 text-xs font-bold text-surface-text/90 transition-colors group-hover:text-warning-ink">
                          {ch.name}
                        </span>
                        <span className="text-[9px] font-medium tabular-nums text-surface-muted">
                          Numéro {ch.chapterNumber}
                        </span>
                      </div>
                      <div className="flex flex-shrink-0 items-center gap-2">
                        {progressTrackingEnabled && (
                          <ChapterReadBadge
                            progress={progressByChapter?.get(ch.chapterNumber)}
                            onToggleRead={(next) => onToggleChapterRead?.(ch.chapterNumber, next)}
                          />
                        )}
                        <button
                          type="button"
                          onClick={() => onReadChapter(ch)}
                          disabled={!!importingChapter}
                          className="flex items-center gap-1 rounded-lg border border-warning-ink/25 bg-kin/10 px-3 py-1.5 text-[10px] font-black uppercase italic tracking-wider text-warning-ink transition-colors hover:bg-kin hover:text-on-accent disabled:opacity-50"
                        >
                          {importingChapter === ch.id ? (
                            <Loader2 className="h-3 w-3 animate-spin" />
                          ) : (
                            <>
                              Lire <ChevronRight className="h-3 w-3" />
                            </>
                          )}
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </ChapterSelection>
          )}
        </div>
      </div>
    </Modal>
  );
};

export const MangaDetailModal = React.memo(MangaDetailModalComponent);
