export interface SeoEntry {
  title: string;
  description: string;
}

export interface SeoTable {
  _fallback?: Record<string, string>;
  [path: string]: SeoEntry | Record<string, string> | undefined;
}

// Une lettre au sens Unicode (accents inclus) : miroir de `str.isalpha()`
// côté Python, employé au même endroit dans `_compose_title`.
const HAS_ALPHA_RE = /\p{L}/u;

export const composeTitle = (path: string): string => {
  // Sur une route à identifiant (`/character/7/`, `/staff/9/`, `/clubs/12/`
  // ...), le dernier segment est un id numérique : le composer tel quel
  // rendrait `<title>7 — Animetix</title>`, vrai nulle part. On remonte au
  // premier segment (en partant de la fin) qui contient au moins une lettre ;
  // si aucun ne convient, le nom du site seul.
  const segments = path.split('/').filter(Boolean);
  for (let i = segments.length - 1; i >= 0; i--) {
    const segment = segments[i];
    if (HAS_ALPHA_RE.test(segment)) {
      const words = segment.replace(/-/g, ' ').split(' ');
      const label = words.map((w) => w.charAt(0).toUpperCase() + w.slice(1)).join(' ');
      return `${label} — Animetix`;
    }
  }
  return 'Animetix';
};

export const composeDescription = (path: string, table: SeoTable): string => {
  // Le test d'appartenance à une liste tenue à part (`FALLBACK_SECTIONS`) ne
  // changeait le comportement que pour un premier segment nommé "default",
  // qu'aucune route ne porte : `fallback[section] ?? fallback.default` seul
  // est déjà équivalent, et le JSON de locale reste alors la seule source de
  // vérité.
  const fallback = (table._fallback ?? {}) as Record<string, string>;
  const section = path.split('/').filter(Boolean)[0] ?? '';
  return fallback[section] ?? fallback.default ?? '';
};
