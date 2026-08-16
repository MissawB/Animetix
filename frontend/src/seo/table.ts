export interface SeoEntry {
  title: string;
  description: string;
}

export interface SeoTable {
  _fallback?: Record<string, string>;
  [path: string]: SeoEntry | Record<string, string> | undefined;
}

const FALLBACK_SECTIONS = [
  'lab',
  'game',
  'games',
  'social',
  'explore',
  'search',
  'graph',
  'research',
];

export const composeTitle = (path: string): string => {
  const segments = path.split('/').filter(Boolean);
  if (segments.length === 0) return 'Animetix';
  const words = segments[segments.length - 1].replace(/-/g, ' ').split(' ');
  const label = words.map((w) => w.charAt(0).toUpperCase() + w.slice(1)).join(' ');
  return `${label} — Animetix`;
};

export const composeDescription = (path: string, table: SeoTable): string => {
  const fallback = (table._fallback ?? {}) as Record<string, string>;
  const section = path.split('/').filter(Boolean)[0] ?? '';
  if (FALLBACK_SECTIONS.includes(section)) {
    return fallback[section] ?? fallback.default ?? '';
  }
  return fallback.default ?? '';
};
