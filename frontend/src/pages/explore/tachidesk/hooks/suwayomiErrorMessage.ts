/**
 * Message d'erreur clair pour l'explorateur Suwayomi. Quand le backend renvoie
 * un 503 « suwayomi_unreachable » (serveur non démarré), on affiche son message
 * actionnable ; sinon on retombe sur un libellé générique.
 *
 * Module à part : `useTachideskExplorer` et `useSourceExtensions` en ont tous
 * les deux besoin, et l'un importait ce helper depuis l'autre — un cycle
 * d'import entre deux hooks composés ensemble. Un module partagé n'a de
 * dépendance vers aucun des deux.
 */
export const suwayomiErrorMessage = (err: unknown, fallback: string): string => {
  const e = err as { status?: number; message?: string } | null;
  if (e?.status === 503 && e.message) return e.message;
  return fallback;
};
