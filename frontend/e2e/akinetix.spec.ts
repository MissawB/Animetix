import { test, expect } from '@playwright/test';

test.describe('Akinetix Game @e2e', () => {
  
  test('Le jeu se charge et permet de répondre à une question', async ({ page }) => {
    // 1. Intercepter l'appel API pour mocker la réponse (évite de dépendre du backend Python pendant les tests front)
    await page.route('**/api/v1/game/akinetix/state/', async route => {
      const mockState = {
        history: [],
        current_question: 'Est-ce que votre personnage utilise une épée ?',
        game_over: false,
      };
      await route.fulfill({ json: mockState });
    });

    // Mocker la réponse "OUI"
    await page.route('**/api/v1/game/akinetix/answer/', async route => {
      const newState = {
        history: [{ q: 'Est-ce que votre personnage utilise une épée ?', a: 'OUI' }],
        current_question: 'Porte-t-il des vêtements oranges ?',
        game_over: false,
      };
      await route.fulfill({ json: newState });
    });

    // 2. Naviguer vers la page du jeu
    await page.goto('/static/akinetix/play/');

    // 3. Vérifications (Assertions) — depuis la refonte du 2026-09-12
    // (6a7313b1), le titre est le numéro de la question et non plus « Akinetix »,
    // et les réponses sont libellées « Oui »/« Non » (le code envoyé reste OUI).
    await expect(page.getByRole('heading', { level: 1, name: 'Question 1' })).toBeVisible();
    await expect(page.getByText('Est-ce que votre personnage utilise une épée ?')).toBeVisible();

    // 4. Action utilisateur
    await page.getByRole('button', { name: 'Oui', exact: true }).click();

    // 5. Vérification du nouvel état : question suivante, et la réponse au registre
    await expect(page.getByText('Porte-t-il des vêtements oranges ?')).toBeVisible();
    await expect(page.getByRole('heading', { level: 1, name: 'Question 2' })).toBeVisible();
    const registre = page.getByRole('complementary', { name: 'Ce que vous avez répondu' });
    await expect(registre.getByRole('listitem')).toHaveCount(1);
    await expect(registre.getByRole('listitem')).toContainText('Est-ce que votre personnage utilise une épée ?');
    await expect(registre.getByRole('listitem')).toContainText('Oui');
  });

});
