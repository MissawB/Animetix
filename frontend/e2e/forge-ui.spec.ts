import { test, expect, type Page } from '@playwright/test';

/**
 * Reference visuelle de la Forge, une par edition.
 *
 * Ce test a passe un mois en echec pour une raison qui n'etait PAS une
 * regression : sa reference datait du 2026-07-07, l'UI est passee a l'edition
 * du matin en aout, et il comparait donc l'ancien theme sombre a la nouvelle
 * mise en page. Deux defauts de conception l'avaient rendu fragile :
 *
 * - il ne fixait AUCUN theme, donc il capturait ce que le Chrome headless de
 *   la machine choisissait -- une seule des deux editions, et pas toujours la
 *   meme d'un poste a l'autre ;
 * - il ne fixait aucun viewport, donc la taille par defaut du projet.
 *
 * Les deux editions sont desormais capturees separement. Ce n'est pas du zele :
 * dans ce depot, une couleur de theme qui casse ne leve rien -- elle se voit
 * seulement a l'oeil. Une reference par edition est le seul garde qui attrape
 * ce genre de degat.
 */

const VIEWPORT = { width: 1280, height: 720 };

/**
 * Fixe l'edition AVANT le premier rendu, par les deux chemins qui la decident.
 *
 * `uiStore` lit `localStorage.theme` et retombe sur `auto`, auquel cas
 * `useThemeSync` interroge `prefers-color-scheme`. Poser les deux rend la
 * capture independante du poste : le localStorage decide meme si l'emulation
 * media changeait de defaut, et l'emulation couvre tout composant qui
 * interrogerait la media query directement.
 */
async function pinEdition(page: Page, edition: 'light' | 'dark') {
  await page.emulateMedia({ colorScheme: edition });
  await page.addInitScript((value) => {
    window.localStorage.setItem('theme', value);
  }, edition);
}

for (const edition of ['light', 'dark'] as const) {
  test(`Forge UI — edition ${edition} @vrt`, async ({ page }) => {
    await page.setViewportSize(VIEWPORT);
    await pinEdition(page, edition);

    // `MaintenanceGate` interroge cette route et remplace TOUTE l'application
    // par la page de maintenance quand elle repond `maintenance_mode: true`.
    // Sans ce mock, la reference depend de l'etat du backend de la machine qui
    // lance le test : absent, la garde laisse passer (fail-open) et on capture
    // la Forge ; allume et en maintenance, on capturerait une autre page. Le
    // mock fixe l'etat normal, qui est ce que la reference documente.
    await page.route('**/api/v1/config/', (route) =>
      route.fulfill({ json: { maintenance_mode: false } }),
    );

    await page.goto('/static/forge/');
    // La classe posee sur <html> est ce que le reste de la feuille de style
    // consomme : l'attendre garantit qu'on ne capture pas l'instant d'avant
    // l'application du theme, source classique de reference instable.
    await expect(page.locator('html')).toHaveAttribute('data-bs-theme', edition);

    await expect(page).toHaveScreenshot(`forge-ui-idle-${edition}.png`);
  });
}
