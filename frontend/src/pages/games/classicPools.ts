/**
 * Bassins de tirage du mode classique : l'œuvre secrète est tirée parmi les N
 * plus populaires de l'univers. Copie de `DIFFICULTY_SETTINGS`
 * (backend/api/animetix/services/__init__.py), tenue égale par
 * tests/api/games/test_difficulty_direction.py — le lobby l'affiche (« Top 100 »).
 */
export const CLASSIC_POOLS = {
  Anime: { Easy: 100, Normal: 300, Hard: 800, Impossible: 2000 },
  Manga: { Easy: 80, Normal: 250, Hard: 600, Impossible: 1500 },
  Character: { Easy: 80, Normal: 250, Hard: 600, Impossible: 1500 },
} as const;
