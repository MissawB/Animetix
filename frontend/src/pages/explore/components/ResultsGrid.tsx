import React from 'react';
import { X } from 'lucide-react';
import { MediaCard, FeedItem } from './MediaCard';

interface ResultsGridProps {
  items: FeedItem[];
  onClear: () => void;
}

export const ResultsGrid: React.FC<ResultsGridProps> = ({ items, onClear }) => (
  <section className="space-y-6">
    <div className="flex items-center justify-between border-b border-surface-text/10 pb-4">
      <div className="flex items-center gap-4">
        <span className="h-6 w-1.5 flex-none bg-shu" aria-hidden />
        <h2 className="font-manga text-xl font-black uppercase italic tracking-wide text-surface-text md:text-2xl">
          {items.length} résultat{items.length > 1 ? 's' : ''}
        </h2>
      </div>
      <button
        type="button"
        onClick={onClear}
        className="flex items-center gap-2 rounded-sm border border-surface-text/15 px-4 py-2 text-xs font-black uppercase tracking-widest text-surface-muted transition-colors hover:border-surface-text/40 hover:text-surface-text focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-warning-ink"
      >
        <X className="h-4 w-4" /> Effacer
      </button>
    </div>
    {items.length === 0 ? (
      <p className="py-24 text-center text-lg font-medium text-surface-muted">Aucun résultat.</p>
    ) : (
      <div className="flex flex-wrap gap-6">
        {items.map((item) => (
          <MediaCard key={item.id} item={item} />
        ))}
      </div>
    )}
  </section>
);
