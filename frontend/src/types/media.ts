export interface MediaItem {
  id: string;
  title: string;
  media_type: 'Anime' | 'Manga' | 'Movie' | 'Game' | 'Actor';
  image?: string;
  description?: string;
  popularity?: number;
}

export interface VideoSegment {
  id: string;
  video_id: string | number;
  start: number;
  end: number;
  start_time: number;
  summary: string;
  description?: string;
  media_title?: string;
  type?: 'emotion' | 'action' | 'dialogue';
}

export interface Seiyuu {
  id: number;
  name: string;
  sample_url: string;
  image?: string;
  role?: string;
}

export interface VoiceProfile {
  id: number;
  name: string;
  language: 'japanese' | 'french' | 'other';
  origin: 'dataset' | 'youtube' | 'upload';
  definition?: string;
  roles?: string;
  impact?: string;
  origin_detail?: string;
  sample_url: string;
  created_at: string;
  updated_at: string;
}

export interface StreamingPlatform {
  platform: string;
  has_vf?: boolean;
  has_vostfr?: boolean;
  status?: string;
}

export interface RelatedItem {
  id: string;
  title: string;
  image?: string;
}

/** Une œuvre d'un personnage, résolue côté serveur depuis `metadata.origin`. */
export interface AppearsIn {
  id: string;
  media_type: string;
  title: string;
  image?: string | null;
  year?: number | null;
}

export interface MediaDetail extends MediaItem {
  genres?: string[];
  title_english?: string;
  year?: string;
  rating?: number;
  studios?: string[];
  author?: string;
  micro_tags?: string[];
  /** Tags AniList, dans leur rang (les premiers sont les plus saillants). */
  tags?: string[];
  /** Voisins dans l'espace vectoriel d'Animetix (`build_media_neighbours`). */
  neighbours?: Array<{ id: string; media_type: string; title: string }>;
  related_items?: RelatedItem[];
  metadata?: Record<string, unknown>;
  title_native?: string;
  popularity?: number;
  seiyuu?: Seiyuu[];
  streaming_platforms?: StreamingPlatform[];
  /** Personnage seulement. */
  appears_in?: AppearsIn[];
  /** Acteur seulement : les titres TMDB, tels quels. */
  known_for?: string[];
}

export interface FavoriteManga {
  id: number;
  manga: MediaDetail;
  status: 'reading' | 'completed' | 'plan_to_read';
  last_read_chapter: number;
  unread_chapters_count: number;
  read_count: number;
  total_chapters: number;
  /** Au moins un chapitre entamé (pas forcément terminé). */
  has_started: boolean;
  created_at: string;
  updated_at: string;
  /** Catégories de bibliothèque personnalisées assignées à ce favori. */
  category_ids: number[];
}
