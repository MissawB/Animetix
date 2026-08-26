import React, { useEffect, useState } from 'react';
import { Download, Loader2, Trash2, AlertCircle, Clock } from 'lucide-react';
import {
  isChapterDownloaded,
  deleteChapter,
  type DownloadablePage,
} from '../offline/offlineLibrary';
import { useDownloadQueue } from '../offline/useDownloadQueue';

export interface ApiChapter {
  id: number;
  number: number;
  title: string;
  pages: DownloadablePage[];
  /** `false` : la source ACTIVE ne rend pas ce chapitre. Optionnel, une charge
   *  utile plus ancienne (cache react-query de 24 h) ne le porte pas — absent
   *  vaut donc disponible. */
  is_available?: boolean;
}

/** Passe PAR la file (`add`) plutôt que d'appeler `downloadChapter` en direct.
 *  Un appel direct court-circuiterait le verrou (un téléchargement manuel en
 *  parallèle de la file, alors que la source ne supporte qu'un téléchargement
 *  à la fois) ET la sérialisation de l'index de la bibliothèque (`lire →
 *  modifier → écrire` : un entrelacement peut perdre une entrée d'index —
 *  chapitre stocké mais absent de l'index, donc invisible). Ce bouton met en
 *  file et se contente d'afficher où en est CET item dans la file. */
export const ChapterDownloadButton: React.FC<{
  mediaId: string;
  mediaTitle: string;
  chapter: ApiChapter;
}> = ({ mediaId, mediaTitle, chapter }) => {
  const [downloaded, setDownloaded] = useState(false);
  const add = useDownloadQueue((s) => s.add);
  const activeProgress = useDownloadQueue((s) => s.activeProgress);
  const queueItem = useDownloadQueue((s) =>
    s.items.find((i) => i.mediaId === mediaId && i.chapterNumber === chapter.number),
  );

  useEffect(() => {
    let active = true;
    void isChapterDownloaded(mediaId, chapter.number).then((has) => {
      if (active) setDownloaded(has);
    });
    return () => {
      active = false;
    };
    // `queueItem` change quand l'item quitte la file (téléchargé) : sans cette
    // dépendance, le bouton resterait figé sur « en file » après un succès.
  }, [mediaId, chapter.number, queueItem]);

  const handleEnqueue = () => {
    void add([
      {
        mediaId,
        mediaTitle,
        chapterNumber: chapter.number,
        chapterTitle: chapter.title,
      },
    ]);
  };

  const handleRemove = async () => {
    await deleteChapter(mediaId, chapter.number);
    setDownloaded(false);
  };

  if (downloaded) {
    return (
      <button
        type="button"
        onClick={handleRemove}
        aria-label="Supprimer le téléchargement"
        className="p-2 rounded-full text-green-400 hover:bg-red-500/10 hover:text-red-500 transition-colors"
      >
        <Trash2 className="w-4 h-4" />
      </button>
    );
  }

  if (queueItem?.status === 'active') {
    return (
      <span
        aria-label="Téléchargement en cours"
        className="flex items-center gap-1.5 text-[10px] font-black text-anime-accent"
      >
        <Loader2 className="w-4 h-4 animate-spin" />
        {Math.round(activeProgress * 100)}%
      </span>
    );
  }

  if (queueItem?.status === 'failed') {
    return (
      <span
        aria-label="Échec du téléchargement"
        title={queueItem.failedReason}
        className="p-2 text-red-500"
      >
        <AlertCircle className="w-4 h-4" />
      </span>
    );
  }

  if (queueItem) {
    // `pending` : en file, en attendant son tour derrière l'item actif.
    return (
      <span aria-label="En file d'attente" className="p-2 text-anime-accent/70">
        <Clock className="w-4 h-4" />
      </span>
    );
  }

  return (
    <button
      type="button"
      onClick={handleEnqueue}
      aria-label="Mettre en file de téléchargement"
      className="p-2 rounded-full opacity-50 hover:opacity-100 hover:bg-surface-text/10 transition-colors"
    >
      <Download className="w-4 h-4" />
    </button>
  );
};
