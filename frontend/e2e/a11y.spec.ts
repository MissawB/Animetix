import { test, expect } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
import { CONFIG, EXPLORE, LEADERBOARD, WORLD_BOSS } from './fixtures/a11yApi';
import { waitForLoadersToSettle } from './fixtures/settle';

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
    // Ajoutées 2026-08-22, après le chantier des opacités sur `surface-muted` :
    // ré-audit des 75 routes libres encore hors garde, dans les deux éditions.
    // Ce sont les 7 qui rendent du CONTENU et passent des deux côtés.
    //
    // Deux pièges écartés en chemin, tous deux capables de rendre un vert creux :
    //  - l'édition. 18 routes passaient en NUIT ; 7 d'entre elles échouaient le
    //    MATIN. N'auditer qu'une édition aurait fait entrer sept régressions.
    //  - la barrière. `/admin/*` est un sous-arbre `RequireStaff` : sans session
    //    staff, TOUTES ses routes rendent `ForbiddenPage`. Quatre candidates
    //    admin donnaient exactement 781 éléments et 1348 caractères — le même
    //    403 quatre fois. Écartées. (Voir la note sur les 14 déjà listées.)
    //
    // Contrôle de non-vacuité : chacune fait mesurer 27 à 49 nœuds de contraste
    // à axe, soit la plage des routes déjà gardées (`/static/` 23, `/about/` 26,
    // `/leaderboard/` 38). Une page vide en compte moins de dix.
    '/static/codemanga/',
    '/static/game/quiz-who/lobby/',
    '/static/lab/quantum/',
    '/static/lab/strategy/',
    '/static/social/debate-arena/',
    '/static/social/sync/',
    '/static/undercover/',
    // Huitième, gagnée le jour même : ses 3 seuls nœuds venaient d'un
    // `opacity-60` posé sur un compte de catégorie (2.38:1 sur papier).
    // C'est la page la plus dense de l'audit — 314 nœuds de contraste
    // mesurés, dix fois la moyenne des autres.
    '/static/research/papers/',
    // Neuvieme, 2026-08-22 : sa seule famille de defauts n'etait PAS le
    // contraste mais 25 noeuds `dlitem` + 1 `definition-list`. Un unique `<dl>`
    // imbriquait DEUX niveaux de `<div>` entre lui et ses `<dt>`/`<dd>` la ou
    // HTML5 n'en autorise qu'un, rendant ses items petits-enfants du `<dl>` :
    // pour un lecteur d'ecran, ce n'etait plus une liste de definitions. Les
    // colonnes viennent maintenant d'un placement de grille, pas de
    // conteneurs. Verdict d'axe avant correction : « dl element has direct
    // children that are not allowed: div > div ».
    '/static/research/papers/bed-llm/',
    // Ajoutées 2026-09-18 après un nouveau recensement des 62 routes libres
    // hors garde, dans les deux éditions. La dette d'août avait fondu avec les
    // refontes : 242 nœuds de contraste (dont 132 venaient d'UN composant, le
    // toast d'erreur — encre du jour sur rouge), 10 boutons et 4 sélecteurs
    // sans nom, 4 liens non distingués, 2 zones défilantes. Corrigés ; les 52
    // routes ci-dessous rendent ET passent des deux côtés. Restent dehors :
    // `/dev/*` et `/developer/` (propriétaire), `/admin/*` (403 sans session).
    '/static/achievements/',
    '/static/akinetix/play/',
    '/static/animinator/',
    '/static/auth/action/',
    '/static/auth/login/',
    '/static/auth/register/',
    '/static/auth/usage/',
    '/static/blindtest/play/',
    '/static/clubs/',
    '/static/companion/chat/',
    '/static/covertest/',
    '/static/covertest/play/',
    '/static/daily-challenge/',
    '/static/explore/market/',
    '/static/explore/seichijunrei/',
    '/static/explore/tachidesk/',
    '/static/forge/',
    '/static/game/classic/play/',
    '/static/game/vsbattle/',
    '/static/game/world-boss/active/',
    '/static/graph/map/',
    '/static/lab/audio/seiyuu/',
    '/static/lab/forge-hub/',
    '/static/lab/latent-space/',
    '/static/lab/liquid-neural-networks/',
    '/static/lab/manga-voice/',
    '/static/lab/multiverse-generator/',
    '/static/lab/multiverse/',
    '/static/lab/speech-to-speech/',
    '/static/lab/synaptic/',
    '/static/lab/video-rag/',
    '/static/media/manga/library/',
    '/static/media/manga/offline/',
    '/static/multiverse/catalog/',
    '/static/notifications/',
    '/static/power-station/',
    '/static/pricing/',
    '/static/quiz-who/',
    '/static/search/',
    '/static/search/expert-nexus/',
    '/static/sketchix/',
    '/static/social/ai-feedback-history/',
    '/static/social/archetype-nexus/',
    '/static/social/collection/',
    '/static/social/dashboard/',
    '/static/social/feed/',
    '/static/social/nexus/',
    '/static/social/open-data/',
    '/static/social/transparency/',
    '/static/support/',
    '/static/theater/',
    '/static/vision/',
  ];

  // ⚠️ Sur les 60 routes ci-dessus, QUATORZE sont sous `/admin/` et une est
  // `/static/error/403/` : sans session staff, `RequireStaff` leur fait toutes
  // rendre `ForbiddenPage`. La garde audite donc quinze fois la même page —
  // 30 des 120 tests, un quart. La couverture réelle est de **46 pages
  // distinctes**, et AUCUN écran d'administration n'est vérifié : le seul
  // constat qu'on en tire est que la page 403 est propre dans les deux
  // éditions. Constaté le 2026-08-22 ; les lever demande une session staff
  // simulée, pas une route de plus. Elles restent listées, elles ne coûtent
  // presque rien — mais ne pas lire « 60 routes » comme « 60 pages ».
  //
  // (Le commentaire des ajouts du 2026-08-07 parle de « 41 » : c'était vrai
  // ce jour-là, la liste a grossi depuis sans que le chiffre suive.)

  // Sans backend, ces pages s'auditent VIDES : pas de grille, pas de carte, pas
  // de bouton plein — donc aucun défaut de contraste à trouver, et la garde
  // rendait un vert trompeur. Elle a ainsi laissé passer 3.51:1 (au lieu de
  // 4.5:1) sur toutes les surfaces rouges pendant des semaines, jusqu'à ce
  // qu'un run local avec un Django allumé le révèle. Les quatre routes ci-dessous
  // sont l'ensemble complet des appels `/api/` de ces cinq pages, relevé à
  // l'instrumentation ; les auditer peuplées est le seul moyen que la garde
  // regarde ce que l'utilisateur voit vraiment.
  test.beforeEach(async ({ page }) => {
    // Sans backend, le proxy Vite rend du HTML aux appels /api non mockés :
    // trois pages plantaient sur un tableau attendu (`sources.map`,
    // `locations?.filter`) et la garde auditait la page d'erreur. Un 503 JSON
    // propre est ce que la prod rendrait backend éteint. Enregistré EN PREMIER :
    // Playwright sert la dernière route enregistrée qui correspond, donc les
    // mocks ci-dessous gardent la main.
    await page.route('**/api/**', (r) =>
      r.fulfill({ status: 503, json: { error: 'backend éteint' } }),
    );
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
        await waitForLoadersToSettle(page);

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
