import React, { useCallback, useMemo, useState } from 'react';
import { useQuery as useServerQueueQuery } from '@tanstack/react-query';
import { Modal } from '../../../../components/ui/Modal';
import { Loader2, ChevronRight, ChevronDown, Heart, ArrowUp, ArrowDown } from 'lucide-react';
import type { Manga, Chapter, MangaDetails } from '../types';
import type { ChapterProgress } from '../../../../features/manga-reader/progress/progressService';
import { ChapterReadBadge } from '../../../../features/manga-reader/components/ChapterReadBadge';
import { ChapterSelection } from '../../../../features/manga-reader/components/ChapterSelection';
import { useDownloadQueue } from '../../../../features/manga-reader/offline/useDownloadQueue';
import {
  enqueueOnServer,
  fetchServerQueue,
  isSuwayomiMediaId,
  serverQueueKey,
} from '../../../../features/manga-reader/offline/serverDownloads';
import { exploreService } from '../../../../features/explore/services/exploreService';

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
  /** Id de la source Suwayomi sélectionnée, nécessaire pour importer l'œuvre
   *  dans le catalogue local avant de mettre des chapitres en file (voir
   *  `onConfirm` plus bas : sans cet import, `GET .../chapters/<n>/` rend 404). */
  selectedSource?: string;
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
  selectedSource,
}) => {
  // Le suivi de lecture n'est branché (par le hook appelant) que pour un
  // utilisateur connecté : son absence EST le signal « visiteur anonyme ».
  const progressTrackingEnabled = !!onToggleChapterRead;
  // Tri des chapitres : croissant (1→N) par défaut, ou décroissant.
  const [sortDesc, setSortDesc] = useState(false);
  const addToQueue = useDownloadQueue((s) => s.add);

  // Deux causes d'indisponibilité, pas une : Suwayomi injoignable, et
  // utilisateur anonyme. `progressTrackingEnabled` (ci-dessus) porte déjà ce
  // second signal — c'est `useTachideskExplorer` qui le calcule depuis
  // `useAuthStore` et le fait taire en `undefined` pour un visiteur anonyme,
  // donc une seconde souscription au store ici serait redondante.
  const canUseServer = isSuwayomiMediaId(progressMediaId || '');
  // `enabled` porte DEUX conditions, pas une : `canUseServer` (comme dans
  // ChapterList) ET `isOpen`. Sans `isOpen`, la requête partirait même popup
  // fermée — ce composant reste monté en permanence sur la page explorer
  // (seul `Modal` conditionne le rendu DOM sur `isOpen`, pas les Hooks
  // au-dessus, qui s'exécutent à chaque rendu du parent).
  const serverQueue = useServerQueueQuery({
    queryKey: serverQueueKey,
    queryFn: fetchServerQueue,
    enabled: canUseServer && isOpen,
    staleTime: 60_000,
    retry: false,
  });
  const serverDisabled = !progressTrackingEnabled || serverQueue.isError;
  const serverTitle = !progressTrackingEnabled
    ? 'Connecte-toi pour préparer des chapitres sur le serveur.'
    : serverQueue.isError
      ? 'Suwayomi est injoignable.'
      : undefined;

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
      if (!selectedManga || !selectedSource) return;
      try {
        await exploreService.importSuwayomiManga({
          sourceId: selectedSource,
          mangaUrl: selectedManga.id,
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
    [addToQueue, progressMediaId, selectedManga, selectedSource, sortedChapters, titles],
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
      contentClassName="!bg-[#0F1016] !border-[#F4F1E8]/10"
    >
      <div className="space-y-6">
        {/* Affiche + informations */}
        <div className="flex flex-col gap-6 sm:flex-row">
          <div className="mx-auto w-40 flex-shrink-0 self-start overflow-hidden rounded-xl border border-[#F4F1E8]/10 bg-[#0B0C10] sm:mx-0">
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
                      ? 'font-manga text-xl font-black uppercase italic leading-tight text-[#F4F1E8]'
                      : 'text-sm font-bold italic text-[#8F94A5]'
                  }
                >
                  {t}
                </h3>
              ))}
            </div>

            {/* Méta */}
            <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-[#8F94A5]">
              {mangaDetails?.author && (
                <span>
                  <span className="text-[#8F94A5]/60">Auteur : </span>
                  <span className="text-[#F4F1E8]/90">{mangaDetails.author}</span>
                </span>
              )}
              {status && (
                <span>
                  <span className="text-[#8F94A5]/60">Statut : </span>
                  <span className="text-[#F4F1E8]/90">{status}</span>
                </span>
              )}
              <span>
                <span className="text-[#8F94A5]/60">Chapitres : </span>
                <span className="tabular-nums text-[#F4F1E8]/90">{chapters.length}</span>
              </span>
            </div>

            {/* Genres */}
            {genres.length > 0 && (
              <div className="flex flex-wrap gap-1.5">
                {genres.slice(0, 14).map((g) => (
                  <span
                    key={g}
                    className="rounded-full border border-[#F4F1E8]/10 bg-[#F4F1E8]/[0.04] px-2.5 py-0.5 text-[10px] font-bold text-[#8F94A5]"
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
                      ? 'border-[#FDB913]/40 bg-[#FDB913]/10 text-[#FDB913] hover:bg-[#FDB913]/20'
                      : 'border-[#F4F1E8]/15 bg-[#F4F1E8]/[0.04] text-[#8F94A5] hover:text-[#F4F1E8]'
                  }`}
                >
                  {togglingFavorite ? (
                    <Loader2 className="h-3 w-3 animate-spin" />
                  ) : (
                    <Heart
                      className={`h-3 w-3 ${isFavorited ? 'fill-current text-[#FDB913]' : ''}`}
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
                    className="cursor-pointer appearance-none rounded-xl border border-[#F4F1E8]/10 bg-[#F4F1E8]/[0.04] py-1.5 pl-3 pr-8 text-[10px] font-black uppercase tracking-wider text-[#F4F1E8]/80 outline-none transition-colors hover:bg-[#F4F1E8]/[0.08]"
                  >
                    <option value="reading" className="bg-[#0F1016] text-[#F4F1E8]">
                      En cours
                    </option>
                    <option value="plan_to_read" className="bg-[#0F1016] text-[#F4F1E8]">
                      À lire
                    </option>
                    <option value="completed" className="bg-[#0F1016] text-[#F4F1E8]">
                      Terminé
                    </option>
                  </select>
                  <ChevronDown className="pointer-events-none absolute right-2.5 top-1/2 h-3 w-3 -translate-y-1/2 text-[#8F94A5]" />
                </div>
              )}
            </div>
          </div>
        </div>

        {/* Description */}
        <div>
          <h4 className="mb-2 flex items-center gap-2 font-manga text-xs font-black uppercase tracking-widest text-[#8F94A5]">
            <span className="h-3 w-1 flex-none bg-[#E8442B]" aria-hidden />
            Description
          </h4>
          {mangaDetails?.description ? (
            <p className="whitespace-pre-line text-sm leading-relaxed text-[#F4F1E8]/75">
              {mangaDetails.description}
            </p>
          ) : loadingDetails ? (
            <p className="text-sm text-[#8F94A5]">Chargement de la description…</p>
          ) : (
            <p className="text-sm italic text-[#8F94A5]">Aucune description disponible.</p>
          )}
        </div>

        {importStatus && (
          <div className="flex items-center gap-3 rounded-xl border border-[#FDB913]/25 bg-[#FDB913]/10 p-3.5 text-xs font-semibold text-[#FDB913]">
            <Loader2 className="h-4 w-4 flex-shrink-0 animate-spin" />
            <div>{importStatus}</div>
          </div>
        )}

        {/* Chapitres */}
        <div>
          <div className="mb-3 flex items-center justify-between gap-3">
            <h4 className="flex items-center gap-2 font-manga text-xs font-black uppercase tracking-widest text-[#8F94A5]">
              <span className="h-3 w-1 flex-none bg-[#E8442B]" aria-hidden />
              Chapitres
              <span className="rounded-full bg-[#F4F1E8]/5 px-2 py-0.5 text-[10px] tabular-nums text-[#8F94A5]">
                {chapters.length}
              </span>
              {progressTrackingEnabled && progressSummary && (
                <span className="rounded-full bg-[#FDB913]/10 px-2 py-0.5 text-[10px] tabular-nums text-[#FDB913]">
                  {progressSummary.read_count}/{progressSummary.total_count} lus
                </span>
              )}
            </h4>
            <button
              type="button"
              onClick={() => setSortDesc((v) => !v)}
              disabled={chapters.length === 0}
              title="Inverser l'ordre des chapitres"
              className="inline-flex items-center gap-1.5 rounded-lg border border-[#F4F1E8]/15 px-3 py-1.5 text-[10px] font-black uppercase tracking-wider text-[#8F94A5] transition-colors hover:border-[#FDB913] hover:text-[#F4F1E8] disabled:opacity-40"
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
            <span className="mb-3 block text-[10px] font-medium normal-case text-[#8F94A5]">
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
              className="mb-3 flex w-full items-center justify-between rounded-2xl border border-[#FDB913]/30 bg-[#FDB913]/10 px-4 py-3 text-left text-xs font-black uppercase tracking-widest text-[#FDB913] transition-colors hover:bg-[#FDB913]/15"
            >
              Reprendre au chapitre {progressSummary.resume.chapter_number}
              <span className="opacity-60">
                {progressSummary.read_count}/{progressSummary.total_count} lus
              </span>
            </button>
          )}

          {loadingDetails ? (
            <div className="flex flex-col items-center justify-center gap-3 py-12 text-[#8F94A5]">
              <Loader2 className="h-6 w-6 animate-spin text-[#FDB913]" />
              <p className="text-xs font-medium">Récupération des chapitres…</p>
            </div>
          ) : chapters.length === 0 ? (
            <div className="rounded-2xl border border-dashed border-[#F4F1E8]/10 py-12 text-center text-xs font-semibold text-[#8F94A5]">
              Aucun chapitre indexé pour ce manga.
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
                canUseServer
                  ? {
                      label: 'Préparer sur le serveur',
                      disabled: serverDisabled,
                      title: serverTitle,
                      onConfirm: (numbers) => {
                        void enqueueOnServer(progressMediaId || '', numbers);
                      },
                    }
                  : undefined
              }
            >
              {({ isSelecting, isSelected, toggle }) => (
                <div className="max-h-[45vh] space-y-2 overflow-y-auto pr-1">
                  {sortedChapters.map((ch) => (
                    <div
                      key={ch.id}
                      className="group flex items-center justify-between rounded-xl border border-[#F4F1E8]/5 bg-[#0B0C10] p-3 transition-colors hover:border-[#F4F1E8]/15"
                    >
                      {isSelecting && (
                        <input
                          type="checkbox"
                          aria-label={`Sélectionner le chapitre ${ch.chapterNumber}`}
                          checked={isSelected(ch.chapterNumber)}
                          readOnly
                          onClick={(e) => toggle(ch.chapterNumber, e.shiftKey)}
                          className="mr-3 h-4 w-4 flex-shrink-0 rounded border-[#F4F1E8]/25 accent-[#FDB913]"
                        />
                      )}
                      <div className="flex min-w-0 flex-col pr-4">
                        <span className="line-clamp-1 text-xs font-bold text-[#F4F1E8]/90 transition-colors group-hover:text-[#FDB913]">
                          {ch.name}
                        </span>
                        <span className="text-[9px] font-medium tabular-nums text-[#8F94A5]">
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
                          className="flex items-center gap-1 rounded-lg border border-[#FDB913]/25 bg-[#FDB913]/10 px-3 py-1.5 text-[10px] font-black uppercase italic tracking-wider text-[#FDB913] transition-colors hover:bg-[#FDB913] hover:text-[#0B0C10] disabled:opacity-50"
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
