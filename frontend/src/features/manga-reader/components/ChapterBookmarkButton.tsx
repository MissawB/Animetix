import React from 'react';
import { Bookmark } from 'lucide-react';

interface Props {
  isBookmarked: boolean;
  /** Reçoit l'état VOULU, pas l'état courant. */
  onToggle: (next: boolean) => void;
  disabled?: boolean;
}

export const ChapterBookmarkButton: React.FC<Props> = ({ isBookmarked, onToggle, disabled }) => (
  <button
    type="button"
    aria-pressed={isBookmarked}
    aria-label={isBookmarked ? 'Retirer le signet' : 'Poser un signet'}
    title={isBookmarked ? 'Retirer le signet' : 'Poser un signet'}
    disabled={disabled}
    onClick={() => onToggle(!isBookmarked)}
    className={`rounded-xl border p-2 transition-colors disabled:cursor-not-allowed disabled:opacity-40 ${
      isBookmarked
        ? 'border-warning-ink/50 bg-[#FDB913]/10 text-warning-ink'
        : 'border-surface-text/10 text-surface-muted hover:border-surface-text/30 hover:text-surface-text/70'
    }`}
  >
    <Bookmark className="h-4 w-4" fill={isBookmarked ? 'currentColor' : 'none'} />
  </button>
);
