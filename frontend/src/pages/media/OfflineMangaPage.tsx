import React, { useEffect, useRef, useState } from 'react';
import { useNavigate, Link } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import {
  ArrowLeft,
  BookOpen,
  Trash2,
  WifiOff,
  HardDrive,
  Compass,
  Library,
  Loader2,
  Download,
  AlertTriangle,
  PauseCircle,
  PlayCircle,
  RotateCcw,
  XCircle,
} from 'lucide-react';
import { AnimatedPage } from '../../components/ui/AnimatedPage';
import {
  listDownloads,
  deleteChapter,
  type DownloadedChapter,
} from '../../features/manga-reader/offline/offlineLibrary';
import { useDownloadQueue } from '../../features/manga-reader/offline/useDownloadQueue';
import { QualitySelector } from '../../features/manga-reader/offline/QualitySelector';
import { ServerQueueSection } from '../../features/manga-reader/offline/ServerQueueSection';

export const OfflineMangaPage: React.FC = () => {
  const { t } = useTranslation();
  const navigate = useNavigate();

  const [downloads, setDownloads] = useState<DownloadedChapter[]>([]);
  const [loading, setLoading] = useState(true);
  const [quota, setQuota] = useState<{ usage: number; limit: number } | null>(null);

  const {
    items: queueItems,
    state: queueState,
    activeProgress,
    refresh,
    pause,
    resume,
    retryFailed,
    clear,
  } = useDownloadQueue();

  useEffect(() => {
    void refresh();
  }, [refresh]);

  // Il n'existe pas de statut « terminé » : un chapitre téléchargé quitte la
  // file et rejoint directement `downloads` (voir plus haut). Ici, on ne
  // distingue donc que ce qui attend (ou télécharge) de ce qui a échoué.
  const waitingItems = queueItems.filter((i) => i.status !== 'failed');
  const failedItems = queueItems.filter((i) => i.status === 'failed');

  // The fetch itself only mutates state *after* awaiting, so it can be invoked from
  // an effect without synchronously calling setState (no cascading-render warning).
  const loadData = async () => {
    try {
      const list = await listDownloads();
      setDownloads(list.sort((a, b) => b.downloadedAt - a.downloadedAt));

      if (navigator.storage && navigator.storage.estimate) {
        const est = await navigator.storage.estimate();
        setQuota({
          usage: est.usage ?? 0,
          limit: est.quota ?? 0,
        });
      }
    } catch (e) {
      console.error(e);
    } finally {
      setLoading(false);
    }
  };

  // Manual refresh helper: shows the spinner first, then reloads. Used by the
  // delete / clear-all handlers (not by the mount effect).
  const reload = async () => {
    setLoading(true);
    await loadData();
  };

  useEffect(() => {
    // `loading` already initializes to true. setState runs only inside the async
    // callback (after awaiting), so the effect body itself performs no synchronous
    // setState — the recommended pattern for syncing with an async data source.
    void (async () => {
      await loadData();
    })();
  }, []);

  // `loadData` ne tourne qu'au montage, alors que la file vit dans le store.
  // Un chapitre qui quitte `waitingItems` vient de rejoindre `downloads` (pas
  // de statut « terminé », voir plus haut) : sans ce recharge, il disparaît de
  // « En attente » et n'apparaît nulle part avant un F5 — exactement la
  // lecture de « retiré en silence » que la spec interdit. On ne compare qu'à
  // la BAISSE : une hausse (mise en file) ne doit rien recharger ici.
  const waitingCountRef = useRef(waitingItems.length);
  useEffect(() => {
    if (waitingItems.length < waitingCountRef.current) {
      void loadData();
    }
    waitingCountRef.current = waitingItems.length;
  }, [waitingItems.length]);

  const handleDelete = async (mediaId: string, chapterNumber: number) => {
    await deleteChapter(mediaId, chapterNumber);
    await reload();
  };

  const handleClearAll = async () => {
    if (
      window.confirm(
        t(
          'labs.offline_manga.clear_all_confirm',
          'Êtes-vous sûr de vouloir supprimer tous les chapitres téléchargés ?',
        ),
      )
    ) {
      await Promise.all(downloads.map((d) => deleteChapter(d.mediaId, d.chapterNumber)));
      await reload();
    }
  };

  const formatSize = (bytes: number) => {
    if (bytes === 0) return '0 B';
    const k = 1024;
    const sizes = ['B', 'KB', 'MB', 'GB'];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + ' ' + sizes[i];
  };

  // Fallback storage size if quota api fails/blocked
  const calculatedTotalSize = downloads.reduce((acc, curr) => acc + (curr.totalBytes ?? 0), 0);

  return (
    <AnimatedPage>
      <div className="min-h-screen bg-surface-bg text-surface-text">
        <header className="sticky top-0 z-50 bg-surface-bg/80 backdrop-blur-xl border-b border-surface-text/5 px-6 py-4 flex items-center justify-between">
          <div className="flex items-center gap-6">
            <button
              onClick={() => navigate(-1)}
              aria-label={t('common.back', 'Retour')}
              className="p-2 hover:bg-surface-text/5 rounded-full transition-colors"
            >
              <ArrowLeft className="w-6 h-6" />
            </button>
            <div className="flex flex-col">
              <div className="flex items-center gap-2 text-[13px] font-semibold text-warning-ink mb-0.5">
                <Library className="w-3 h-3 text-orange-400" />
                {t('labs.offline_manga.title', 'Manga Hors-ligne')}
              </div>
              <h1 className="text-lg font-black italic manga-font uppercase flex items-center gap-2">
                {t('labs.offline_manga.title', 'Manga Hors-ligne')}
              </h1>
            </div>
          </div>
          {downloads.length > 0 && (
            <button
              onClick={handleClearAll}
              className="flex items-center gap-2 px-4 py-2 bg-red-500/10 hover:bg-red-500/20 text-red-400 text-xs font-black uppercase tracking-wider rounded-xl transition-all border border-red-500/20 active:scale-95"
            >
              <Trash2 className="w-4 h-4" />
              {t('labs.offline_manga.clear_all', 'Tout supprimer')}
            </button>
          )}
        </header>

        <main className="container mx-auto px-6 py-8">
          {/* Metrics Panel */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-6 mb-8">
            <div className="bg-surface-text/5 border border-surface-text/5 backdrop-blur-xl p-6 rounded-3xl flex items-center gap-6">
              <div className="w-12 h-12 bg-orange-500/10 border border-orange-500/20 rounded-2xl flex items-center justify-center text-orange-400">
                <BookOpen className="w-6 h-6" />
              </div>
              <div>
                <p className="text-[10px] font-black uppercase tracking-wider text-surface-muted mb-1">
                  {t('labs.offline_manga.stats_chapters', 'Chapitres téléchargés')}
                </p>
                <h3 className="text-3xl font-black italic manga-font">{downloads.length}</h3>
              </div>
            </div>

            <div className="bg-surface-text/5 border border-surface-text/5 backdrop-blur-xl p-6 rounded-3xl flex items-center gap-6">
              <div className="w-12 h-12 bg-cyan-500/10 border border-cyan-500/20 rounded-2xl flex items-center justify-center text-cyan-400">
                <HardDrive className="w-6 h-6" />
              </div>
              <div className="flex-grow">
                <p className="text-[10px] font-black uppercase tracking-wider text-surface-muted mb-1">
                  {t('labs.offline_manga.stats_storage', 'Espace disque utilisé')}
                </p>
                <h3 className="text-3xl font-black italic manga-font">
                  {formatSize(quota ? quota.usage : calculatedTotalSize)}
                </h3>
                {quota && quota.limit > 0 && (
                  <div className="mt-2 w-full bg-surface-text/5 h-1.5 rounded-full overflow-hidden">
                    <div
                      className="bg-cyan-400 h-full shadow-[0_0_10px_#06b6d4] transition-all duration-500"
                      style={{ width: `${Math.min(100, (quota.usage / quota.limit) * 100)}%` }}
                    />
                  </div>
                )}
              </div>
            </div>
          </div>

          <QualitySelector />

          {/* Bandeau quota : la file est bloquée, et c'est à l'utilisateur de
              libérer de la place — le texte doit dire quoi faire, pas
              seulement ce qui s'est passé. */}
          {queueState === 'paused-quota' && (
            <div className="mb-8 bg-red-500/10 border border-red-500/20 backdrop-blur-xl rounded-3xl p-6 flex items-start gap-4">
              <AlertTriangle className="w-6 h-6 text-red-400 shrink-0 mt-0.5" />
              <div className="flex-grow">
                <h3 className="text-base font-black italic manga-font uppercase text-red-400">
                  {t('labs.offline_manga.quota_title', 'Stockage plein')}
                </h3>
                <p className="text-sm text-surface-muted mt-1">
                  {t(
                    'labs.offline_manga.quota_body',
                    '{{count}} chapitres en attente. Libère de la place — supprime des chapitres téléchargés ci-dessous — puis reprends le téléchargement.',
                    { count: waitingItems.length },
                  )}
                </p>
              </div>
              <button
                type="button"
                onClick={() => void resume()}
                className="flex items-center gap-2 px-5 py-2.5 bg-red-500/20 hover:bg-red-500/30 text-red-300 text-[10px] font-black uppercase tracking-widest rounded-xl transition-all border border-red-500/30 active:scale-95 shrink-0"
              >
                <PlayCircle className="w-4 h-4" />
                {t('labs.offline_manga.btn_resume', 'Reprendre')}
              </button>
            </div>
          )}

          {/* File d'attente : pas de statut « terminé », un chapitre fini
              rejoint directement la liste des téléchargements ci-dessous. */}
          {waitingItems.length > 0 && (
            <div className="mb-8 bg-surface-text/5 border border-surface-text/5 backdrop-blur-xl rounded-3xl p-6">
              <div className="flex items-center justify-between mb-4">
                <div className="flex items-center gap-2 text-xs font-black uppercase tracking-widest text-surface-muted">
                  <Download className="w-4 h-4 text-orange-400" />
                  {t('labs.offline_manga.queue_waiting_title', 'En attente ({{count}})', {
                    count: waitingItems.length,
                  })}
                </div>
                <div className="flex gap-2">
                  {/* Pendant un blocage quota, la reprise appartient au bandeau
                      ci-dessus, qui seul explique ce qu'il faut faire d'abord.
                      Laisser ce bouton actif permettrait de basculer en
                      `paused` et de faire disparaître ce bandeau sans avoir
                      libéré la moindre place. */}
                  <button
                    type="button"
                    disabled={queueState === 'paused-quota'}
                    onClick={() => void (queueState === 'paused' ? resume() : pause())}
                    className="flex items-center gap-2 px-4 py-2 bg-surface-text/5 hover:bg-surface-text/10 text-surface-text/70 text-[10px] font-black uppercase tracking-wider rounded-xl transition-all border border-surface-text/5 active:scale-95 disabled:opacity-40 disabled:cursor-not-allowed"
                  >
                    {queueState === 'paused' ? (
                      <PlayCircle className="w-3.5 h-3.5" />
                    ) : (
                      <PauseCircle className="w-3.5 h-3.5" />
                    )}
                    {queueState === 'paused'
                      ? t('labs.offline_manga.btn_resume', 'Reprendre')
                      : t('labs.offline_manga.btn_pause', 'Suspendre')}
                  </button>
                  <button
                    type="button"
                    onClick={() => void clear()}
                    className="flex items-center gap-2 px-4 py-2 bg-surface-text/5 hover:bg-red-500/10 text-surface-muted hover:text-red-400 text-[10px] font-black uppercase tracking-wider rounded-xl transition-all border border-surface-text/5 hover:border-red-500/20 active:scale-95"
                  >
                    <XCircle className="w-3.5 h-3.5" />
                    {t('labs.offline_manga.btn_clear_queue', 'Vider')}
                  </button>
                </div>
              </div>
              <ul className="flex flex-col gap-2">
                {waitingItems.map((i) => (
                  <li
                    key={`${i.mediaId}:${i.chapterNumber}`}
                    className="flex items-center justify-between text-sm bg-surface-text/5 rounded-xl px-4 py-3"
                  >
                    <span className="font-bold text-surface-text/80">
                      {i.mediaTitle} · ch.{i.chapterNumber}
                    </span>
                    <span className="text-[10px] font-black uppercase tracking-widest text-surface-muted">
                      {i.status === 'active'
                        ? t('labs.offline_manga.queue_progress', '{{percent}} %', {
                            percent: Math.round(activeProgress * 100),
                          })
                        : t('labs.offline_manga.queue_pending', 'En attente')}
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          )}

          {/* Échecs : un échec ne se règle pas comme une attente, il a sa
              propre section et son propre bouton de reprise. */}
          {failedItems.length > 0 && (
            <div className="mb-8 bg-surface-text/5 border border-surface-text/5 backdrop-blur-xl rounded-3xl p-6">
              <div className="flex items-center justify-between mb-4">
                <div className="flex items-center gap-2 text-xs font-black uppercase tracking-widest text-surface-muted">
                  <AlertTriangle className="w-4 h-4 text-red-400" />
                  {t('labs.offline_manga.queue_failed_title', 'Échecs ({{count}})', {
                    count: failedItems.length,
                  })}
                </div>
                <button
                  type="button"
                  onClick={() => void retryFailed()}
                  className="flex items-center gap-2 px-4 py-2 bg-orange-500/10 hover:bg-orange-500/20 text-orange-400 text-[10px] font-black uppercase tracking-wider rounded-xl transition-all border border-orange-500/20 active:scale-95"
                >
                  <RotateCcw className="w-3.5 h-3.5" />
                  {t('labs.offline_manga.btn_retry', 'Réessayer')}
                </button>
              </div>
              <ul className="flex flex-col gap-2">
                {failedItems.map((i) => (
                  <li
                    key={`${i.mediaId}:${i.chapterNumber}`}
                    className="flex items-center justify-between text-sm bg-surface-text/5 rounded-xl px-4 py-3"
                  >
                    <span className="font-bold text-surface-text/80">
                      {i.mediaTitle} · ch.{i.chapterNumber}
                    </span>
                    <span className="text-[10px] font-black uppercase tracking-widest text-red-400">
                      {i.failedReason}
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          )}

          {/* File du SERVEUR (Suwayomi) : distincte de la file ci-dessus, qui
              vit dans ce navigateur. Groupée avec les sections « travail en
              cours » plutôt qu'avec la grille des téléchargements finis. */}
          <ServerQueueSection />

          {loading ? (
            <div className="flex flex-col items-center justify-center py-32 gap-4">
              <Loader2 className="w-8 h-8 animate-spin text-orange-400" />
              <p className="text-xs font-black uppercase tracking-widest text-surface-muted">
                {t('labs.offline_manga.system_init', 'Initialisation du système...')}
              </p>
            </div>
          ) : downloads.length === 0 ? (
            <div className="flex flex-col items-center justify-center py-24 text-center gap-6 bg-surface-text/5 border border-surface-text/5 backdrop-blur-xl rounded-3xl p-8">
              <WifiOff className="w-16 h-16 text-surface-muted" />
              <div>
                <h2 className="text-xl font-black uppercase tracking-widest text-surface-text mb-2">
                  {t('labs.offline_manga.empty_title', 'Aucun chapitre téléchargé')}
                </h2>
                <p className="text-sm text-surface-muted max-w-md mx-auto">
                  {t(
                    'labs.offline_manga.empty_subtitle',
                    'Parcourez le catalogue pour télécharger des chapitres et les lire sans connexion internet.',
                  )}
                </p>
              </div>
              <Link
                to="/explore/"
                className="flex items-center gap-2 px-6 py-3 bg-yellow-400 hover:bg-yellow-300 text-black text-xs font-black uppercase tracking-wider rounded-2xl transition-all shadow-lg active:scale-95"
              >
                <Compass className="w-4 h-4" />
                {t('labs.offline_manga.btn_explore', 'Parcourir les mangas')}
              </Link>
            </div>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
              {downloads.map((d) => (
                <div
                  key={`${d.mediaId}:${d.chapterNumber}`}
                  className="bg-surface-text/5 border border-surface-text/5 hover:border-surface-text/10 backdrop-blur-xl rounded-3xl p-6 flex flex-col justify-between transition-all group hover:scale-[1.02] hover:bg-white/[0.07]"
                >
                  <div>
                    <span className="text-[10px] font-black uppercase tracking-wider text-orange-400 bg-orange-400/10 px-2.5 py-1 rounded-full">
                      Manga
                    </span>
                    <h4 className="text-base font-black italic manga-font uppercase tracking-tight text-surface-text mt-4 line-clamp-1">
                      {d.mediaTitle}
                    </h4>
                    <p className="text-sm font-bold text-surface-text/80 mt-1 line-clamp-1">
                      Chapter {d.chapterNumber}
                      {d.chapterTitle ? ` : ${d.chapterTitle}` : ''}
                    </p>
                    <div className="flex flex-col gap-1.5 mt-4 text-[10px] font-semibold text-surface-muted uppercase tracking-widest">
                      <span>
                        {t('labs.offline_manga.item_pages', '{{count}} pages', {
                          count: d.pageCount,
                        })}
                      </span>
                      <span>{formatSize(d.totalBytes)}</span>
                      <span>
                        {t('labs.offline_manga.item_date', 'Téléchargé le {{date}}', {
                          date: new Date(d.downloadedAt).toLocaleDateString(),
                        })}
                      </span>
                    </div>
                  </div>

                  <div className="grid grid-cols-2 gap-3 mt-6">
                    <button
                      onClick={() => navigate(`/media/manga/${d.mediaId}/${d.chapterNumber}/`)}
                      className="flex items-center justify-center gap-2 py-2.5 bg-yellow-400 hover:bg-yellow-300 text-black text-[10px] font-black uppercase tracking-widest rounded-xl transition-all shadow-md active:scale-95"
                    >
                      <BookOpen className="w-3.5 h-3.5" />
                      {t('labs.offline_manga.btn_read', 'Lire')}
                    </button>
                    <button
                      onClick={() => handleDelete(d.mediaId, d.chapterNumber)}
                      className="flex items-center justify-center gap-2 py-2.5 bg-surface-text/5 hover:bg-red-500/10 text-surface-muted hover:text-red-400 text-[10px] font-black uppercase tracking-widest rounded-xl transition-all border border-surface-text/5 hover:border-red-500/20 active:scale-95"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                      {t('labs.offline_manga.btn_delete', 'Supprimer')}
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </main>
      </div>
    </AnimatedPage>
  );
};

export default OfflineMangaPage;
