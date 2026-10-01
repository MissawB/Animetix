import { test, expect } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
import { CONFIG } from './fixtures/a11yApi';
import { waitForLoadersToSettle } from './fixtures/settle';

/**
 * Les écrans d'administration, audités DERRIÈRE `RequireStaff`.
 *
 * La garde `a11y.spec.ts` liste quatorze routes `/admin/*` mais, sans session
 * staff, toutes rendent `ForbiddenPage` : elle auditait quinze fois la page
 * 403 et aucun écran d'administration (constaté le 2026-08-22). Ici la session
 * est simulée : le store d'auth, en développement et sans config Firebase,
 * prend l'utilisateur posé sur `window.__ANIMETIX_E2E_USER__` (voir
 * `authStore.checkAuth`). Les API répondent 503 : ce sont les états « backend
 * éteint » de chaque écran qui sont audités, comme pour le reste de la garde.
 *
 * Premier passage (2026-09-20) : 7 verts, 27 rouges, 251 nœuds — dont le
 * « Bx » du navbar, en défaut pour tout visiteur connecté le matin. Après le
 * nettoyage de l'opacité sur le petit texte et des couleurs de palette en
 * texte dans pages/admin et pages/dev : 34 / 34. Entrée dans `test:e2e`.
 */
test.describe("Audit d'Accessibilité (a11y) — écrans staff @e2e @a11y-admin", () => {
  const adminRoutes = [
    '/static/admin/',
    '/static/admin/dashboard/',
    '/static/admin/mlops/',
    '/static/admin/safety/',
    '/static/admin/safety-audit/',
    '/static/admin/economics/',
    '/static/admin/observability/',
    '/static/admin/curation/',
    '/static/admin/dspy/',
    '/static/admin/eval/',
    '/static/admin/gold-dataset/',
    '/static/admin/graph-debugger/',
    '/static/admin/health/',
    '/static/admin/monitoring/',
    '/static/admin/ttc-monitoring/',
    '/static/admin/financials/',
    '/static/admin/users/',
    // Les consoles « propriétaire » de LabRoutes : publiques, mais laissées
    // hors de la garde principale avec les admin. Même session, même juge.
    '/static/developer/',
    '/static/dev/api-hub/',
    '/static/dev/monitoring/',
    '/static/dev/observability/',
    '/static/dev/mlops/',
  ];

  const staff = {
    id: 1,
    username: 'staff-e2e',
    email: 'staff@example.test',
    is_staff: true,
    wallet_balance: 0,
  };

  test.beforeEach(async ({ page }) => {
    await page.route('**/api/**', (r) =>
      r.fulfill({ status: 503, json: { error: 'backend éteint' } }),
    );
    await page.route('**/api/v1/config/**', (r) => r.fulfill({ json: CONFIG }));
  });

  const editions: Array<[string, string]> = [
    ['matin', 'light'],
    ['nuit', 'dark'],
  ];

  for (const [edition, theme] of editions) {
    for (const route of adminRoutes) {
      test(`Vérification WCAG (édition ${edition}) sur l'écran staff : ${route}`, async ({
        page,
      }) => {
        await page.addInitScript(
          ({ t, user }) => {
            localStorage.setItem('theme', t);
            (window as unknown as { __ANIMETIX_E2E_USER__: unknown }).__ANIMETIX_E2E_USER__ = user;
          },
          { t: theme, user: staff },
        );
        await page.goto(route);
        await page.waitForLoadState('networkidle');
        await waitForLoadersToSettle(page);
        // `AnimatedPage` fond la page de 0 à 1 : axe pris pendant le fondu
        // lisait tout le texte à demi-opacité (vu une fois sur cinq passages,
        // gold-dataset le matin). On attend la fin des animations finies ; les
        // infinies (spin, pulse) ne se terminent jamais et sont ignorées.
        await page.waitForFunction(() =>
          document
            .getAnimations()
            .every(
              (a) => a.effect?.getTiming().iterations === Infinity || a.playState === 'finished',
            ),
        );

        // Non-vacuité : la session a bien pris, sinon c'est encore la 403.
        await expect(page.getByText(/403|interdit|forbidden/i)).toHaveCount(0);

        const results = await new AxeBuilder({ page })
          .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'])
          .exclude('[aria-hidden="true"]')
          .analyze();

        if (results.violations.length > 0) {
          console.error(`Violations trouvées sur ${route} (${edition}) :`);
          results.violations.forEach((v) => {
            console.error(`- Règle: ${v.id} | Impact: ${v.impact} | ${v.description}`);
            v.nodes.forEach((node) => console.error(`   Cible: ${node.target}`));
          });
        }
        expect(results.violations).toEqual([]);
      });
    }
  }
});
