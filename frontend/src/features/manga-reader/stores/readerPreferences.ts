import type {
  GapSize,
  ImageWidth,
  PageLayout,
  ReaderMode,
  ReadingDirection,
} from './useReaderStore';

const STORAGE_KEY = 'manga_reader_prefs';

export interface ReaderPreferences {
  mode: ReaderMode;
  readingDirection: ReadingDirection;
  pageLayout: PageLayout;
  splitWidePages: boolean;
  imageWidth: ImageWidth;
  gapSize: GapSize;
  brightness: number;
}

const DEFAULTS: ReaderPreferences = {
  mode: 'traditional',
  readingDirection: 'rtl',
  pageLayout: 'single',
  splitWidePages: true,
  imageWidth: 'scale-xl',
  gapSize: 'none',
  brightness: 100,
};

const MODES: ReaderMode[] = ['webtoon', 'traditional', 'translate'];
const DIRECTIONS: ReadingDirection[] = ['rtl', 'ltr'];
const LAYOUTS: PageLayout[] = ['single', 'double'];
const GAPS: GapSize[] = ['none', 'small', 'medium'];
const WIDTHS: ImageWidth[] = ['scale-80', 'scale-100', 'scale-xl', 'scale-2xl', 'scale-full'];

// `includes` sur une liste, jamais `in` sur un objet : `in` remonte la chaîne
// de prototypes, donc `'toString'` passerait pour un mode valide.
const oneOf = <T>(allowed: T[], value: unknown, fallback: T): T =>
  allowed.includes(value as T) ? (value as T) : fallback;

export function readPreferences(): ReaderPreferences {
  let raw: Record<string, unknown> = {};
  try {
    const stored = localStorage.getItem(STORAGE_KEY);
    const parsed: unknown = stored ? JSON.parse(stored) : null;
    // Une clé qui ne contient pas un objet (tableau, chaîne, `null`) est
    // ignorée en bloc plutôt que de faire lever les accès plus bas.
    if (parsed && typeof parsed === 'object' && !Array.isArray(parsed)) {
      raw = parsed as Record<string, unknown>;
    }
  } catch {
    // `localStorage` indisponible (navigation privée) ou JSON illisible : on
    // lit les défauts. Le lecteur doit se monter dans tous les cas.
    return { ...DEFAULTS };
  }

  const brightness =
    typeof raw.brightness === 'number' && raw.brightness >= 20 && raw.brightness <= 100
      ? raw.brightness
      : DEFAULTS.brightness;

  return {
    mode: oneOf(MODES, raw.mode, DEFAULTS.mode),
    readingDirection: oneOf(DIRECTIONS, raw.readingDirection, DEFAULTS.readingDirection),
    pageLayout: oneOf(LAYOUTS, raw.pageLayout, DEFAULTS.pageLayout),
    splitWidePages:
      typeof raw.splitWidePages === 'boolean' ? raw.splitWidePages : DEFAULTS.splitWidePages,
    imageWidth: oneOf(WIDTHS, raw.imageWidth, DEFAULTS.imageWidth),
    gapSize: oneOf(GAPS, raw.gapSize, DEFAULTS.gapSize),
    brightness,
  };
}

export function writePreference<K extends keyof ReaderPreferences>(
  key: K,
  value: ReaderPreferences[K],
): void {
  try {
    const current = readPreferences();
    localStorage.setItem(STORAGE_KEY, JSON.stringify({ ...current, [key]: value }));
  } catch {
    // Quota ou navigation privée : la préférence vaut pour la session en cours,
    // ce qui vaut mieux qu'un clic sans effet.
  }
}
