import { normalizeText as norm } from '../../../utils/normalizeText';

/** Une œuvre de l'autocomplete : titre du catalogue (celui que le serveur
 *  valide), titre anglais, vignette. */
export interface TitleItem {
  title: string;
  title_english: string | null;
  image: string | null;
}

/**
 * Les suggestions de la barre de recherche du mode classique.
 *
 * Demande du 2026-10-02 : dès la première lettre (le seuil était de deux),
 * dans le titre original ET le titre anglais, sans les œuvres déjà proposées.
 * Ce qui COMMENCE par la saisie (dans une langue ou l'autre) passe devant ce
 * qui la contient ; à rang égal, l'ordre du catalogue.
 */
export function suggestTitles(
  items: TitleItem[],
  query: string,
  alreadyGuessed: string[],
  limit = 8,
): TitleItem[] {
  const q = norm(query.trim());
  if (!q) return [];
  const excluded = new Set(alreadyGuessed);
  const starts: TitleItem[] = [];
  const contains: TitleItem[] = [];
  for (const item of items) {
    if (excluded.has(item.title)) continue;
    const names = [norm(item.title), item.title_english ? norm(item.title_english) : ''];
    if (names.some((n) => n.startsWith(q))) starts.push(item);
    else if (names.some((n) => n.includes(q))) contains.push(item);
    if (starts.length >= limit) break;
  }
  return [...starts, ...contains].slice(0, limit);
}

/**
 * Ce que le joueur a tapé, ramené au titre du catalogue quand c'est le titre
 * anglais complet d'une œuvre : le serveur ne valide que le titre du catalogue.
 */
export function resolveTyped(items: TitleItem[], typed: string): string {
  const q = norm(typed.trim());
  const match = items.find(
    (item) => norm(item.title) === q || (item.title_english && norm(item.title_english) === q),
  );
  return match ? match.title : typed.trim();
}
