import { test, expect } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
import { CONFIG, EXPLORE, LEADERBOARD, WORLD_BOSS } from './fixtures/a11yApi';

test.describe("Audit d'Accessibilité (a11y) @e2e", () => {
  // Liste des pages critiques à auditer
  const pagesToTest = [
    '/static/',
    '/static/lab/',
    '/static/explore/',
    '/static/admin/dashboard/',
    '/static/leaderboard/',
    // Ajoutées 2026-08-06 : elles hébergent des pastilles à teinte rouge dont le
    // contraste composé tombait sous 4.5:1, elles rendent sans session ni état
    // de jeu, et elles sont propres — la garde peut donc les tenir.
    '/static/about/',
    '/static/contact/',
    '/static/privacy/',
    // Ces trois-là portaient 21 violations de plus, d'une autre famille : du
    // texte à faible opacité. Traitées le 2026-08-06 — filigranes `01/02/03`
    // passés en `aria-hidden` (le seul décor réel du lot), libellés de
    // difficulté et mentions techniques remontés au-dessus de 4.5:1.
    '/static/guide/archetypes/',
    '/static/akinetix/',
    '/static/game/classic/',
    // Ajoutées 2026-08-07 après un audit des 115 routes libres du routeur dans
    // les DEUX éditions : ce sont les 41 qui rendent ET passent des deux côtés.
    // Les 66 autres portent des violations réelles — 781 nœuds de contraste,
    // mais aussi 50 `button-name` et 22 `select-name`, une dette d'un tout autre
    // ordre. Les ajouter rendrait la garde rouge sans rien apprendre ; elles
    // sont listées dans TODO.md avec leurs chiffres.
    '/static/admin/',
    '/static/admin/curation/',
    '/static/admin/dspy/',
    '/static/admin/economics/',
    '/static/admin/eval/',
    '/static/admin/financials/',
    '/static/admin/gold-dataset/',
    '/static/admin/graph-debugger/',
    '/static/admin/health/',
    '/static/admin/mlops/',
    '/static/admin/safety/',
    '/static/admin/sota-benchmark/',
    '/static/admin/ttc-monitoring/',
    '/static/auth/settings/',
    '/static/blindtest/',
    '/static/custom-config/',
    '/static/dev/api-hub/',
    '/static/emoji/',
    '/static/error/403/',
    '/static/error/500/',
    '/static/game/duel/lobby/',
    '/static/games/hub/',
    '/static/graph/',
    '/static/graph/neighborhood/',
    '/static/lab/cinematic/',
    '/static/lab/cognition-hub/',
    '/static/lab/compiler/',
    '/static/lab/cove-oracle/',
    '/static/lab/diagnostics/',
    '/static/lab/manga/',
    '/static/lab/soundscape/',
    '/static/lab/spatial/',
    '/static/lab/spatial/gallery/',
    '/static/lab/swarm/',
    '/static/lab/tot/',
    '/static/lab/tree-of-thoughts/',
    '/static/lab/video/',
    '/static/lab/visual-nexus/',
    '/static/lab/voice/',
    '/static/paradox/',
    '/static/search/counterfactual/',
  ];

  // Sans backend, ces pages s'auditent VIDES : pas de grille, pas de carte, pas
  // de bouton plein — donc aucun défaut de contraste à trouver, et la garde
  // rendait un vert trompeur. Elle a ainsi laissé passer 3.51:1 (au lieu de
  // 4.5:1) sur toutes les surfaces rouges pendant des semaines, jusqu'à ce
  // qu'un run local avec un Django allumé le révèle. Les quatre routes ci-dessous
  // sont l'ensemble complet des appels `/api/` de ces cinq pages, relevé à
  // l'instrumentation ; les auditer peuplées est le seul moyen que la garde
  // regarde ce que l'utilisateur voit vraiment.
  test.beforeEach(async ({ page }) => {
    await page.route('**/api/v1/config/**', (r) => r.fulfill({ json: CONFIG }));
    await page.route('**/api/v1/explore/**', (r) => r.fulfill({ json: EXPLORE }));
    await page.route('**/api/v1/leaderboard/**', (r) => r.fulfill({ json: LEADERBOARD }));
    await page.route('**/api/v1/game/world-boss/active/**', (r) => r.fulfill({ json: WORLD_BOSS }));
  });

  // Les DEUX éditions sont auditées. Sans cette boucle la garde ne voyait que
  // celle que Chrome headless choisit par défaut (claire), alors que le thème
  // suit la préférence système : la moitié des utilisateurs voyait un rendu que
  // rien ne vérifiait.
  const editions: Array<[string, string]> = [
    ['matin', 'light'],
    ['nuit', 'dark'],
  ];

  for (const [edition, theme] of editions) {
    for (const route of pagesToTest) {
      test(`Vérification WCAG (édition ${edition}) sur la route : ${route}`, async ({ page }) => {
        await page.addInitScript((t) => localStorage.setItem('theme', t), theme);
        // Naviguer vers la page
        await page.goto(route);

        // Attendre que la page soit complètement chargée (requêtes réseau terminées)
        await page.waitForLoadState('networkidle');

        // Lancer l'analyse axe-core. On exclut les éléments `aria-hidden="true"` :
        // ce sont des décors purs (sceaux kanji en filigrane à ~5% d'opacité,
        // pointer-events-none), invisibles pour les lecteurs d'écran. WCAG 1.4.3
        // exempte explicitement le texte purement décoratif du seuil de contraste,
        // donc les auditer produit un faux signal.
        const accessibilityScanResults = await new AxeBuilder({ page })
          .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'])
          .exclude('[aria-hidden="true"]')
          .analyze();

        // S'il y a des violations, les afficher dans les logs pour le debug
        if (accessibilityScanResults.violations.length > 0) {
          console.error(`Violations trouvées sur ${route}:`);
          accessibilityScanResults.violations.forEach((v) => {
            console.error(`- Règle: ${v.id} | Impact: ${v.impact} | Description: ${v.description}`);
            v.nodes.forEach((node) => console.error(`   Cible: ${node.target}`));
          });
        }

        // L'attente : aucune violation d'accessibilité ne doit être trouvée
        expect(accessibilityScanResults.violations).toEqual([]);
      });
    }
  }
});
