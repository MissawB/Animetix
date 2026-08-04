import type { Source } from '../types';

/** Deux étiquettes de langue désignent-elles la même langue ?
 *
 *  Les deux vocabulaires ne coïncident pas : Suwayomi mélange des codes simples
 *  (`fr`), des étiquettes régionales (`pt-br`, `es-419`) et des valeurs hors
 *  norme (`localsourcelang`) ; i18next rend volontiers `fr-FR`.
 *
 *  On accepte donc `fr-FR` pour `fr`, mais JAMAIS l'inverse : élire `es-419`
 *  pour un utilisateur qui a demandé `es` reviendrait à choisir une variante
 *  régionale à sa place. Mieux vaut retomber sur l'anglais. */
const sameLanguage = (sourceLang: string, appLang: string): boolean => {
  const a = (sourceLang || '').toLowerCase();
  const b = (appLang || '').toLowerCase();
  return a === b || a === b.split('-')[0];
};

/** Le représentant d'une extension. L'ordre des replis est le contrat. */
const pickRepresentative = (candidates: Source[], appLang: string): Source =>
  candidates.find((s) => sameLanguage(s.lang, appLang)) ??
  candidates.find((s) => (s.lang || '').toLowerCase() === 'en') ??
  candidates.find((s) => (s.lang || '').toLowerCase() === 'all') ??
  // Dernier repli TRIÉ, pas « le premier reçu » : deux chargements de la même
  // liste dans un ordre différent doivent interroger la même source.
  [...candidates].sort((x, y) => (x.lang || '').localeCompare(y.lang || ''))[0];

/** Rend une source par extension distincte, dans l'ordre où les extensions
 *  apparaissent — pour que l'affichage soit stable d'une recherche à l'autre.
 *
 *  Une source sans `pkg` est sa PROPRE extension, clé sur son `id` : sans ça,
 *  toutes les sources sans package fusionneraient en une seule et l'utilisateur
 *  en perdrait. */
export function groupSourcesByExtension(sources: Source[], appLang: string): Source[] {
  const byExtension = new Map<string, Source[]>();
  for (const source of sources) {
    const key = source.pkg || `id:${source.id}`;
    const bucket = byExtension.get(key);
    if (bucket) bucket.push(source);
    else byExtension.set(key, [source]);
  }
  return [...byExtension.values()].map((candidates) => pickRepresentative(candidates, appLang));
}
