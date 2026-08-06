import React from 'react';
import { motion } from 'framer-motion';
import { Info, Star } from 'lucide-react';
import { Link } from 'react-router-dom';
import { apiClient } from '../../../utils/apiClient';

export type FeedItem = {
  id: string;
  title: string;
  title_native?: string;
  title_english?: string;
  media_type: string;
  image?: string;
  synopsis_fr?: string;
  year?: number;
  popularity?: number;
  rating?: number;
  genres?: string[];
  studios?: string[];
};

export const MediaCard: React.FC<{ item: FeedItem }> = ({ item }) => {
  const [saved, setSaved] = React.useState(false);
  const isManga = item.media_type === 'Manga';
  const differsFromTitle = (t?: string): t is string =>
    !!t && t.trim() !== '' && t.toLowerCase() !== item.title.toLowerCase();
  const nativeTitle = differsFromTitle(item.title_native) ? item.title_native : undefined;
  const englishTitle =
    differsFromTitle(item.title_english) &&
    item.title_english!.toLowerCase() !== nativeTitle?.toLowerCase()
      ? item.title_english
      : undefined;
  const studio = item.studios?.[0];

  const toggleFavorite = async () => {
    try {
      await apiClient(`/api/v1/media/Manga/${item.id}/favorite/`, {
        method: 'POST',
        body: JSON.stringify({ status: 'plan_to_read' }),
      });
      setSaved(true);
    } catch {
      // toast déjà géré par apiClient
    }
  };

  return (
    <motion.div
      whileHover={{ scale: 1.04, zIndex: 10 }}
      className="group relative aspect-[2/3] w-48 flex-none cursor-pointer overflow-hidden rounded-[4px] ring-1 ring-surface-text/10 md:w-56"
    >
      <img
        src={item.image || 'https://via.placeholder.com/300x450'}
        alt={item.title}
        className="h-full w-full object-cover transition-transform duration-500 group-hover:scale-110"
        loading="lazy"
        decoding="async"
      />

      {/* Persistent meta strip (s'efface au survol au profit de l'overlay) */}
      <div className="pointer-events-none absolute inset-x-0 bottom-0 bg-gradient-to-t from-black/90 to-transparent p-3 transition-opacity duration-300 group-hover:opacity-0 group-focus-within:opacity-0">
        <div className="flex items-center gap-2 text-[10px] font-black uppercase tracking-widest">
          {item.rating != null && (
            <span className="flex items-center gap-1 text-warning-ink">
              <Star size={10} fill="currentColor" /> {item.rating.toFixed(1)}
            </span>
          )}
          {item.year != null && <span className="text-surface-text/80">{item.year}</span>}
          <span className="ml-auto rounded-[2px] border border-surface-text/25 px-1.5 py-0.5 text-surface-text/75">
            {item.media_type.toUpperCase()}
          </span>
        </div>
      </div>

      {/* Hover overlay */}
      <div className="absolute inset-0 flex flex-col justify-end bg-gradient-to-t from-[#0B0C10] via-[#0B0C10]/40 to-transparent p-4 opacity-0 transition-opacity duration-300 group-hover:opacity-100 group-focus-within:opacity-100">
        <h4 className="font-manga text-sm font-black uppercase italic leading-tight text-surface-text">
          {item.title}
        </h4>
        {nativeTitle && (
          <p className="mt-0.5 text-[11px] leading-snug text-surface-text/70">{nativeTitle}</p>
        )}
        {englishTitle && (
          <p className="mt-0.5 text-[10px] italic leading-snug text-surface-muted">
            {englishTitle}
          </p>
        )}
        <div className="mt-2 flex flex-wrap items-center gap-x-2 gap-y-1 text-[10px] font-black uppercase tracking-widest">
          {item.rating != null && (
            <span className="flex items-center gap-1 text-warning-ink">
              <Star size={10} fill="currentColor" /> {item.rating.toFixed(1)}
            </span>
          )}
          {item.year != null && <span className="text-surface-text/80">{item.year}</span>}
          {(item.genres ?? []).slice(0, 2).map((genre) => (
            <span key={genre} className="font-bold text-surface-muted">
              {genre}
            </span>
          ))}
        </div>
        {studio && (
          <p className="mt-1 text-[9px] uppercase tracking-[0.2em] text-surface-muted">
            Studio <span className="text-surface-text/75">{studio}</span>
          </p>
        )}
        {item.synopsis_fr && (
          <p className="mt-1.5 line-clamp-2 text-[10px] leading-snug text-surface-muted">
            {item.synopsis_fr}
          </p>
        )}
        <div className="mt-3 flex gap-2">
          <Link
            to={`/media/${item.media_type}/${item.id}/`}
            aria-label="Voir la fiche"
            className="rounded-full bg-surface-text p-2 text-on-accent transition-colors hover:bg-[#FDB913] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-warning-ink"
          >
            <Info size={14} />
          </Link>
          {isManga && (
            <button
              type="button"
              onClick={toggleFavorite}
              aria-label="Ajouter aux favoris"
              className={`rounded-full p-2 transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-warning-ink ${
                saved
                  ? 'bg-[#FDB913]/20 text-warning-ink'
                  : 'bg-surface-bg/80 text-surface-text hover:bg-surface-bg'
              }`}
            >
              <Star size={14} fill={saved ? 'currentColor' : 'none'} />
            </button>
          )}
        </div>
      </div>
    </motion.div>
  );
};
