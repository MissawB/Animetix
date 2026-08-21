import { test, expect } from '@playwright/test';

import { VIEWPORT, pinEdition, stubAppConfig } from './fixtures/visual';

/**
 * References visuelles des deux pages de jeu.
 *
 * Ces tests n'ont RIEN compare pendant toute leur existence : le dossier
 * `vrt.spec.ts-snapshots/` n'a jamais ete commite (verifie dans l'historique le
 * 2026-08-16, et il n'etait pas ignore non plus). Playwright ecrit alors la
 * reference manquante et echoue au premier lancement ; aux suivants, il compare
 * la page a un fichier local que personne d'autre ne possede. Une garde qui ne
 * garde rien, et qui passe au vert sur la machine qui l'a creee.
 *
 * Les references sont desormais versionnees, et hors LFS -- une reference est
 * une valeur ATTENDUE qu'on regenere des que l'UI change volontairement, pas
 * une ressource livree.
 *
 * Une seule edition est capturee ici, contrairement a la Forge : ces deux pages
 * sont couvertes en clair ET en sombre par l'audit d'accessibilite
 * (`a11y.spec.ts` boucle sur les deux editions), qui attrape justement les
 * degats de contraste. Doubler les references n'ajouterait ici qu'un cout de
 * maintenance.
 */

const EDITION = 'light' as const;

test.describe('Visual Regression Testing - Design System @vrt', () => {
  test.beforeEach(async ({ page }) => {
    await page.setViewportSize(VIEWPORT);
    await pinEdition(page, EDITION);
    await stubAppConfig(page);
  });

  test('Page Akinetix - Intégrité Visuelle', async ({ page }) => {
    // Mocker l'état pour avoir un rendu constant (déterminisme visuel).
    // akinetixService.normalize() attend du snake_case (RawAkinetixState) et le
    // convertit en camelCase pour le store — le mock doit donc renvoyer les clés
    // brutes de l'API (current_question/game_over), pas déjà les clés du state.
    await page.route('**/api/v1/game/akinetix/state/', async (route) => {
      await route.fulfill({
        json: {
          history: [{ q: 'Question Test', a: 'OUI' }],
          current_question: 'Est-ce un personnage iconique ?',
          game_over: false,
        },
      });
    });

    // Route réelle de la partie (celle qui affiche le plateau de jeu) : la page
    // lobby /akinetix/ n'appelle jamais akinetixService, donc le mock ci-dessus
    // ne servirait à rien si on y naviguait.
    await page.goto('/static/akinetix/play/');
    await page.waitForLoadState('networkidle');

    await expect(page).toHaveScreenshot('akinetix-game-page.png', {
      maxDiffPixelRatio: 0.01, // Autorise 1% de différence (anti-aliasing, etc.)
      fullPage: true,
    });
  });

  test('Page Vision Quest - Intégrité Visuelle', async ({ page }) => {
    await page.route('**/api/v1/game/vision/state/', async (route) => {
      await route.fulfill({
        json: {
          // Asset local servi par Vite plutôt qu'une URL externe (via.placeholder.com) :
          // le test ne doit dépendre d'aucun accès réseau externe.
          image_url: '/static/favicon-32x32.png',
          guesses: [{ text: 'Guerrier', score: 85 }],
          best_score: 85,
          gameOver: false,
        },
      });
    });

    await page.goto('/static/vision/');
    await page.waitForLoadState('networkidle');

    await expect(page).toHaveScreenshot('vision-quest-page.png', {
      maxDiffPixelRatio: 0.01,
      fullPage: true,
    });
  });
});
