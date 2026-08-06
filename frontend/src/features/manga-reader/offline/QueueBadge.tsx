// frontend/src/features/manga-reader/offline/QueueBadge.tsx
import React from 'react';
import { Link } from 'react-router-dom';
import { Download, AlertTriangle } from 'lucide-react';
import { useDownloadQueue } from './useDownloadQueue';

/** N'existe que s'il a quelque chose à dire. Sans lui, on empile puis on
 *  oublie — et une file suspendue pour quota resterait invisible. */
export const QueueBadge: React.FC = () => {
  const items = useDownloadQueue((s) => s.items);
  const state = useDownloadQueue((s) => s.state);

  const waiting = items.filter((i) => i.status !== 'failed').length;
  if (waiting === 0) return null;

  const stuck = state === 'paused-quota';
  const label = stuck
    ? `Téléchargements suspendus : stockage plein, ${waiting} chapitres en attente`
    : `${waiting} chapitres en attente de téléchargement`;

  return (
    <Link
      to="/media/manga/offline/"
      aria-label={label}
      title={label}
      className={`inline-flex items-center gap-1.5 rounded-xl border px-2.5 py-1.5 text-xs font-black no-underline transition-colors ${
        stuck
          ? 'border-warning-ink/50 bg-[#FDB913]/10 text-warning-ink'
          : 'border-surface-text/15 text-surface-muted hover:border-warning-ink hover:text-surface-text'
      }`}
    >
      {stuck ? (
        <AlertTriangle className="h-3.5 w-3.5" aria-hidden="true" />
      ) : (
        <Download className="h-3.5 w-3.5" aria-hidden="true" />
      )}
      <span className="tabular-nums">{waiting}</span>
    </Link>
  );
};
