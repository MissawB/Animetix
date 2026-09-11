export interface AppConfig {
  version: string;
  maintenance_mode: boolean;
  maintenance_message?: string | null;
  maintenance_until?: string | null;
  features: Record<string, boolean>;
}

export interface Notification {
  id: number;
  title: string;
  message: string;
  /** `achievement` | `duel` | `social` | `system` | `info` — cf. Notification.TYPES. */
  notification_type: string;
  /** Destination in-app de l'entrée, quand elle en a une. */
  link?: string | null;
  is_read: boolean;
  created_at: string;
}

export interface ApiResponse<T> {
  status: string;
  results: T;
  message?: string;
}

export interface SearchItem {
  id?: number | string;
  title?: string;
  title_english?: string | null;
  title_native?: string | null;
  name?: string;
  image_url?: string;
  type?: string;
  year?: number | null;
  rating?: number | null;
}

export interface PlotlyEvent {
  points: Array<{
    customdata: unknown;
    pointNumber: number;
  }>;
}
