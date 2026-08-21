import { test, expect } from '@playwright/test';

import { EDITIONS, VIEWPORT, pinEdition, stubAppConfig } from './fixtures/visual';

/**
 * Reference visuelle de la Forge, une par edition.
 *
 * Ce test a passe un mois en echec pour une raison qui n'etait PAS une
 * regression : sa reference datait du 2026-07-07, l'UI est passee a l'edition
 * du matin en aout, et il comparait donc l'ancien theme sombre a la nouvelle
 * mise en page.
 *
 * Ce que fixe desormais `fixtures/visual` -- theme, viewport, configuration
 * d'application -- est exactement ce qu'il subissait auparavant.
 *
 * Les deux editions sont capturees separement. Ce n'est pas du zele : dans ce
 * depot, une couleur de theme qui casse ne leve rien, elle se voit seulement a
 * l'oeil. Une reference par edition est le seul garde qui attrape ce degat.
 */

for (const [edition, theme] of EDITIONS) {
  test(`Forge UI — edition ${edition} @vrt`, async ({ page }) => {
    await page.setViewportSize(VIEWPORT);
    await pinEdition(page, theme);
    await stubAppConfig(page);

    await page.goto('/static/forge/');
    // L'attribut pose sur <html> est ce que le reste de la feuille de style
    // consomme : l'attendre garantit qu'on ne capture pas l'instant d'avant
    // l'application du theme, source classique de reference instable.
    await expect(page.locator('html')).toHaveAttribute('data-bs-theme', theme);

    await expect(page).toHaveScreenshot(`forge-ui-idle-${theme}.png`);
  });
}
