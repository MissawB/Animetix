import type { Page } from '@playwright/test';

/**
 * Attend que la page ait quitté ses écrans de chargement avant un audit axe.
 *
 * Les specs a11y servent l'API en 503 (« backend éteint ») ; React Query
 * relance ces appels, et `networkidle` (500 ms sans requête) tombe dans le
 * creux entre deux relances, page encore sur son chargement. Ces écrans font
 * clignoter leur texte (`animate-pulse`) : axe le mesurait au creux du fondu,
 * contraste 3,5 au lieu de 4,5 (CI du 2026-10-01, /static/developer/ et
 * /static/admin/graph-debugger/, 5 échecs sur 6 en local une fois les
 * pubs Google bloquées, 1 sur 6 avant — elles occupaient le réseau).
 *
 * Seul le texte compte : un point ou un squelette qui pulse sans texte ne
 * fausse pas le contraste, et les décors `aria-hidden` sont exclus de l'audit.
 */
export async function waitForLoadersToSettle(page: Page): Promise<void> {
  await page.waitForFunction(
    () =>
      ![...document.querySelectorAll('.animate-pulse')].some(
        (el) =>
          !el.closest('[aria-hidden="true"]') &&
          (el.textContent ?? '').trim().length > 0 &&
          (el as HTMLElement).offsetParent !== null,
      ),
    null,
    { timeout: 20_000 },
  );
}
