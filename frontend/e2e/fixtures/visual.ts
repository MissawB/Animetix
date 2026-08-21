import type { Page } from '@playwright/test';

import { CONFIG } from './a11yApi';

/**
 * Ce qu'une capture de reference doit fixer pour rester comparable.
 *
 * Une reference VRT n'est fiable que si TOUT ce qui decide du rendu est
 * declare. Trois choses ne l'etaient pas, et c'est ce qui a laisse la reference
 * de la Forge perimee un mois sans que personne sache si son echec etait une
 * regression :
 *
 * - le theme, laisse au choix du Chrome headless de la machine ;
 * - le viewport, laisse au defaut du projet ;
 * - `/api/v1/config/`, que `MaintenanceGate` consomme pour remplacer TOUTE
 *   l'application par la page de maintenance. Sans mock, la reference dependait
 *   de l'etat du backend de la machine qui lance le test.
 *
 * Le motif est celui d'`a11y.spec.ts`, qui l'avait etabli en premier ; il vit
 * ici pour que les specs visuelles cessent de le recopier.
 */

/** Les deux editions servies, avec le nom que leur donne le depot. */
export const EDITIONS: ReadonlyArray<readonly [string, 'light' | 'dark']> = [
  ['matin', 'light'],
  ['nuit', 'dark'],
];

/** Taille de capture, figee : le defaut du projet pourrait changer sous nous. */
export const VIEWPORT = { width: 1280, height: 720 };

/**
 * Fixe l'edition AVANT le premier rendu, par les deux chemins qui la decident.
 *
 * `uiStore` lit `localStorage.theme` et retombe sur `auto`, auquel cas
 * `useThemeSync` interroge `prefers-color-scheme`. Poser les deux rend la
 * capture independante du poste : le localStorage decide meme si l'emulation
 * media changeait de defaut, et l'emulation couvre tout composant qui
 * interrogerait la media query directement.
 */
export async function pinEdition(page: Page, theme: 'light' | 'dark'): Promise<void> {
  await page.emulateMedia({ colorScheme: theme });
  await page.addInitScript((value) => {
    window.localStorage.setItem('theme', value);
  }, theme);
}

/**
 * Sert la configuration d'application figee.
 *
 * `CONFIG` a ete capturee sur une instance reelle : la reference documente donc
 * un etat DECLARE, et non « le backend etait eteint ce jour-la ».
 */
export async function stubAppConfig(page: Page): Promise<void> {
  await page.route('**/api/v1/config/**', (route) => route.fulfill({ json: CONFIG }));
}
