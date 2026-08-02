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
          ? 'border-[#FDB913]/50 bg-[#FDB913]/10 text-[#FDB913]'
          : 'border-[#F4F1E8]/15 text-[#8F94A5] hover:border-[#FDB913] hover:text-[#F4F1E8]'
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
