# `or` : encre invariante — plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Donner un nom à l'or de marque (`or: '#FDB913'`) pour que 282 classes Tailwind arbitraires deviennent des renommages à rendu identique, et ramener la charge de mesure de contraste de 314 sites à 31.

**Architecture:** La palette a déjà deux familles — tokens thématisés (CSS vars) pour le TEXTE, encres invariantes (hex brut) pour les FONDS. L'or manque à la seconde. On l'y ajoute, puis on convertit deux lots dont le rendu ne peut pas bouger parce que le nom pointe sur le même hex. Le troisième lot, mesurable seulement site par site, s'arrête sur un rapport et un arbitrage humain.

**Tech Stack:** Tailwind v4 (`@tailwindcss/vite`), Vite/rolldown, vitest, TypeScript.

**Spec:** [`docs/plans/2026-08-16-or-encre-invariante-design.md`](2026-08-16-or-encre-invariante-design.md)

## Global Constraints

- **Rendu inchangé pour les lots A et B.** Toute conversion doit produire la même couleur effective. La preuve est un extrait du **CSS bâti**, pas un test vitest : `vitest` ne compile pas Tailwind et ne verrait pas une classe morte.
- **Les encres invariantes sont du hex BRUT** dans `frontend/tailwind.config.js` (`shu: '#E8442B'`), jamais `rgb(var(--color-X))`. Un token passant par une CSS var est redéfinissable par un préréglage de thème — `.theme-naruto` repasse `--color-accent` à noir (`frontend/src/index.css:80`).
- **`arbitraryHex.guard` : baisser les comptes, jamais les monter.** Le test « entrée périmée » échoue si un fichier est nettoyé sans que son chiffre descende.
- **Ne pas toucher** `frontend/src/features/media/library/MigrationDialog.tsx:177` (unique `text-[#FDB913]`, 9,85:1 dans une `Modal` déclarée sombre, tomberait à 2,49).
- Commits en français, style conventionnel du dépôt. Committer avec `git -c core.autocrlf=false commit` (le hook `lint-staged` boucle sinon sur les fins de ligne).
- Lancer les commandes frontend depuis `frontend/`.

---

### Task 1: Le harnais de neutralité

Sans lui, « le rendu n'a pas changé » est une affirmation. Avec lui, c'est une mesure. Les tâches 2 et 4 en dépendent toutes les deux.

**Files:**
- Create: `frontend/scripts/assert-ink-neutrality.mjs`

**Interfaces:**
- Produces: `node scripts/assert-ink-neutrality.mjs` — sort 0 si chaque utilitaire d'encre invariante émet exactement le hex attendu, 1 sinon, en listant les écarts.

- [ ] **Step 1: Écrire le script**

```javascript
// frontend/scripts/assert-ink-neutrality.mjs
//
// Prouve qu'un renommage `-[#hex]` -> `-<encre>` est neutre : l'utilitaire
// nomme doit emettre EXACTEMENT le hex qu'il remplace. vitest ne compile pas
// Tailwind, donc cette verification ne peut pas vivre dans la suite unite.
import { readFileSync, readdirSync } from 'node:fs';
import { join } from 'node:path';

// nom d'encre -> hex attendu (minuscules, tel que Tailwind l'emet)
const INKS = {
  or: '#fdb913',
  shu: '#e8442b',
  'shu-bright': '#ff6a4d',
  kon: '#5d7fd3',
};

const dir = 'dist/assets';
const cssFile = readdirSync(dir).find((f) => f.endsWith('.css'));
if (!cssFile) {
  console.error('Aucun CSS bati dans dist/assets. Lancer `npx vite build` d abord.');
  process.exit(1);
}
const css = readFileSync(join(dir, cssFile), 'utf8');

const failures = [];
let checked = 0;

for (const [ink, hex] of Object.entries(INKS)) {
  // Toute regle dont le SELECTEUR contient `-<ink>` sans suffixe alpha.
  const re = new RegExp(`\\.[a-z:\\\\!-]*-${ink}(?![a-z-])\\{([^}]*)\\}`, 'g');
  let m;
  while ((m = re.exec(css)) !== null) {
    checked += 1;
    const decl = m[1];
    // On ne juge que les declarations de couleur pleine (pas les degrades,
    // qui passent par --tw-gradient-* et sont verifies par leur propre valeur).
    const value = decl.split(':').slice(1).join(':').replace('!important', '').trim();
    if (!value.includes(hex)) {
      failures.push(`${m[0].slice(0, 90)}  =>  attendu ${hex}`);
    }
  }
}

if (checked === 0) {
  console.error('Aucune regle d encre trouvee : le selecteur ou le nom a change.');
  process.exit(1);
}
if (failures.length) {
  console.error(`Neutralite ROMPUE (${failures.length} regle(s) sur ${checked}) :`);
  for (const f of failures) console.error('  ' + f);
  process.exit(1);
}
console.log(`Neutralite OK : ${checked} regles d encre emettent bien leur hex.`);
```

- [ ] **Step 2: Bâtir et lancer, pour vérifier qu'il passe sur l'état actuel**

Run, depuis `frontend/` :
```bash
npx vite build && node scripts/assert-ink-neutrality.mjs
```
Expected: `Neutralite OK : N regles d encre emettent bien leur hex.` avec N > 0 (les encres `shu` / `kon` existent déjà et sont massivement utilisées). `or` n'existe pas encore et ne contribue simplement aucune règle.

- [ ] **Step 3: Vérifier qu'il sait échouer**

Modifier temporairement `INKS.shu` en `'#000000'`, relancer le script (sans rebâtir).
Expected: sortie 1, `Neutralite ROMPUE`, listant des règles `.bg-shu{background-color:#e8442b}`.
Puis **rétablir** `'#e8442b'` et relancer : `Neutralite OK`.

- [ ] **Step 4: Commit**

```bash
git add frontend/scripts/assert-ink-neutrality.mjs
git -c core.autocrlf=false commit -m "test(ui): prouver la neutralite d un renommage d encre sur le CSS bati"
```

---

### Task 2: Lot B — les 40 `#E8442B` vers `shu`

Le lot pilote : le token existe déjà (`bg-shu`, 254 usages), donc aucun ajout de palette n'est nécessaire et la neutralité est immédiate.

**Files:**
- Modify: les fichiers portant `-[#E8442B]` (liste obtenue à l'étape 1)
- Modify: `frontend/src/__tests__/arbitraryHex.guard.test.ts` (baisser les comptes)

**Interfaces:**
- Consumes: `scripts/assert-ink-neutrality.mjs` (Task 1)
- Produces: rien de nouveau ; `shu` est préexistant

- [ ] **Step 1: Lister les sites**

```bash
grep -rnoiE '[a-z:]*-\[#e8442b\]' --include="*.tsx" frontend/src --exclude-dir=__tests__ | sort
```
Noter le total attendu : **40**.

- [ ] **Step 2: Convertir**

Remplacer, dans chaque fichier listé, `-[#E8442B]` par `-shu` en **conservant le préfixe d'utilitaire et tout suffixe alpha** :
- `bg-[#E8442B]` → `bg-shu`
- `border-[#E8442B]/40` → `border-shu/40`
- `fill-[#E8442B]` → `fill-shu`
- `from-[#E8442B]` → `from-shu`

Ne pas toucher aux `rgba(232, 68, 43, …)` littéraux : ils relèvent de `nightInks.guard`, pas de ce lot.

- [ ] **Step 3: Vérifier qu'il n'en reste aucun**

```bash
grep -rciE '\-\[#e8442b\]' --include="*.tsx" frontend/src --exclude-dir=__tests__ | grep -v ':0'
```
Expected: aucune sortie.

- [ ] **Step 4: Baisser les comptes du garde**

Régénérer les chiffres et reporter dans `FROZEN` :
```bash
cd frontend/src && grep -rcE '\-\[#[0-9a-fA-F]{3,8}\]' --include="*.tsx" --include="*.ts" --include="*.css" . | grep -v ':0' | sed 's|^\./||' | sort
```
Chaque fichier touché doit voir son chiffre baisser d'autant d'occurrences retirées. Un fichier tombé à 0 doit **disparaître** de la table.

- [ ] **Step 5: Lancer les gardes**

Run, depuis `frontend/` :
```bash
npx vitest run src/__tests__/ --project unit
```
Expected: 6 fichiers, tous verts. Si « entrée périmée » échoue, un chiffre n'a pas été baissé.

- [ ] **Step 6: Prouver la neutralité**

```bash
npx vite build && node scripts/assert-ink-neutrality.mjs
```
Expected: `Neutralite OK`, avec un nombre de règles ≥ celui de la Task 1.

- [ ] **Step 7: Suite complète + types + lint**

```bash
npx vitest run --project unit && npx tsc --noEmit && npx eslint src
```
Expected: 1340 tests verts (référence au 2026-08-16), tsc et eslint muets.

- [ ] **Step 8: Commit**

```bash
git add -A frontend/src
git -c core.autocrlf=false commit -m "refactor(ui): les 40 litteraux shu prennent le nom qui existait deja"
```

---

### Task 3: Déclarer l'encre `or`

**Files:**
- Modify: `frontend/tailwind.config.js` (bloc `colors`, après `kon`)
- Modify: `frontend/src/__tests__/nightInks.guard.test.ts` (ajouter le test d'invariance)

**Interfaces:**
- Produces: la classe de couleur Tailwind `or` (`bg-or`, `from-or`, `via-or`, `to-or`, `hover:bg-or`, `accent-or`, `ring-or`, `border-or`, `shadow-or`, et leurs suffixes alpha `-or/NN`).

- [ ] **Step 1: Écrire le test qui échoue**

Ajouter dans `frontend/src/__tests__/nightInks.guard.test.ts` :

```typescript
it('les encres invariantes sont du hex brut, jamais une CSS var', () => {
  // Une encre invariante qui passerait par `rgb(var(--color-X))` redeviendrait
  // redefinissable par un prereglage de theme : `.theme-naruto` repasse
  // `--color-accent` a NOIR (index.css:80). Un fond or converti a travers une
  // var deviendrait donc noir sous ce prereglage -- exactement la neutralite
  // que la conversion promet de tenir.
  const config = readFileSync(join(SRC, '..', 'tailwind.config.js'), 'utf8');
  const expected: Record<string, string> = {
    shu: '#E8442B',
    'shu-bright': '#FF6A4D',
    kon: '#5D7FD3',
    or: '#FDB913',
  };
  const wrong: string[] = [];
  for (const [name, hex] of Object.entries(expected)) {
    const re = new RegExp(`['"]?${name}['"]?:\\s*'([^']+)'`);
    const m = config.match(re);
    if (!m) wrong.push(`${name} : absent de tailwind.config.js`);
    else if (m[1] !== hex) wrong.push(`${name} : ${m[1]}, attendu ${hex}`);
  }
  expect(wrong).toEqual([]);
});
```

- [ ] **Step 2: Lancer, vérifier l'échec**

Run: `npx vitest run src/__tests__/nightInks.guard.test.ts --project unit`
Expected: FAIL — `["or : absent de tailwind.config.js"]`.

- [ ] **Step 3: Déclarer l'encre**

Dans `frontend/tailwind.config.js`, après la déclaration de `kon` :

```javascript
        // `or` (l'or de marque) est au jaune ce que `shu` est au rouge : une
        // encre INVARIANTE, pour les FONDS, a associer a `text-on-accent`.
        // Meme regle et meme raison qu'au-dessus -- une seule valeur ne peut
        // pas servir de fond et de texte : en TEXTE sur du papier l'or tombe a
        // 1.40:1, d'ou `warning-ink` en regard (#7A5300 en matin), qui compte
        // deja 460 usages. Le cas TEXTE avait un nom ; le cas FOND n'en avait
        // aucun, et c'est pour cela que 242 fonds etaient restes litteraux.
        //
        // Hex BRUT, deliberement, et surtout PAS `rgb(var(--color-accent))` :
        // `--color-accent` vaut bien #FDB913 dans les deux editions, mais
        // `.theme-naruto` le repasse a NOIR (src/index.css:80). Passer par la
        // var rendrait ces 242 fonds noirs sous ce prereglage.
        or: '#FDB913',
```

- [ ] **Step 4: Lancer, vérifier le succès**

Run: `npx vitest run src/__tests__/nightInks.guard.test.ts --project unit`
Expected: PASS, 4 tests.

- [ ] **Step 5: Commit**

```bash
git add frontend/tailwind.config.js frontend/src/__tests__/nightInks.guard.test.ts
git -c core.autocrlf=false commit -m "feat(ui): l or de marque prend le nom d une encre invariante"
```

---

### Task 4: Lot A — les 242 `#FDB913` de surface vers `or`

**Files:**
- Modify: les fichiers portant `-[#FDB913]` (liste à l'étape 1), **sauf** `frontend/src/features/media/library/MigrationDialog.tsx:177`
- Modify: `frontend/src/__tests__/arbitraryHex.guard.test.ts`

**Interfaces:**
- Consumes: l'encre `or` (Task 3), `scripts/assert-ink-neutrality.mjs` (Task 1)

- [ ] **Step 1: Lister les sites et isoler l'exclusion**

```bash
grep -rnoiE '[a-z:]*-\[#fdb913\]' --include="*.tsx" frontend/src --exclude-dir=__tests__ | sort
```
Total attendu : **243**, dont exactement un `text-` — `features/media/library/MigrationDialog.tsx:177`. C'est le seul à **ne pas** convertir.

- [ ] **Step 2: Convertir les 242 autres**

`-[#FDB913]` → `-or`, préfixe et suffixe alpha conservés :
- `bg-[#FDB913]` → `bg-or`
- `bg-[#FDB913]/10` → `bg-or/10`
- `from-[#FDB913]` / `via-` / `to-` → `from-or` / `via-or` / `to-or`
- `hover:bg-[#FDB913]` → `hover:bg-or`
- `accent-[#FDB913]` → `accent-or`

Traiter aussi les 4 occurrences de `frontend/src/index.css` (dans un `@apply`), qui suivent la même règle.

- [ ] **Step 3: Vérifier que seul le site exclu subsiste**

```bash
grep -rniE '\-\[#fdb913\]' --include="*.tsx" --include="*.css" frontend/src --exclude-dir=__tests__
```
Expected: **une** ligne, `MigrationDialog.tsx:177`.

- [ ] **Step 4: Baisser les comptes du garde**

Même procédé qu'à la Task 2, étape 4. `MigrationDialog.tsx` conserve une entrée à 1.

- [ ] **Step 5: Gardes, neutralité, suite complète**

```bash
npx vitest run src/__tests__/ --project unit
npx vite build && node scripts/assert-ink-neutrality.mjs
npx vitest run --project unit && npx tsc --noEmit && npx eslint src
```
Expected: tout vert ; `Neutralite OK` doit maintenant couvrir les règles `or`. Si le script dit `Aucune regle d encre trouvee`, c'est que `or` n'a généré aucun utilitaire — la conversion n'a pas pris.

- [ ] **Step 6: Commit**

```bash
git add -A frontend/src frontend/tailwind.config.js
git -c core.autocrlf=false commit -m "refactor(ui): 242 fonds or passent au nom, a rendu identique"
```

---

### Task 5: Lot C — mesurer les 31, et s'arrêter là

**Cette tâche ne convertit rien.** Elle produit un rapport et un arbitrage à demander. Le design (§6) refuse explicitement de concevoir ce lot à l'avance : décider sans mesurer reproduirait l'erreur du 2026-08-09.

**Files:**
- Create: `docs/analysis/2026-08-17-lot-c-encres-residuelles.md`

- [ ] **Step 1: Classer les 31 sites**

Les sites sont connus (relevés le 2026-08-16, chemins relatifs à `frontend/src/`) :

- **C1 — voiles de dégradé sur média (26)** : `-[#0B0C10]` ×23, `-[#0F1016]` ×3, tous en `from-` / `via-` / `to-`.
  `components/layout/SidebarDrawer.tsx:134`, `pages/explore/components/FeedRow.tsx:44,57`,
  `pages/explore/components/HeroBanner.tsx:22`, `pages/explore/components/MediaCard.tsx:76`,
  `pages/explore/tachidesk/components/MangaGrid.tsx:65`, `pages/games/ForgePage.tsx:320`,
  `pages/games/TheaterPage.tsx:102`, `pages/labs/CinematicReconstructionPage.tsx:231`,
  `pages/labs/DioramaGalleryPage.tsx:136`, `pages/labs/LatentSpacePage.tsx:212`,
  `pages/media/components/DetailHero.tsx:56`, `pages/search/UniversalSearchHubPage.tsx:287`,
  `pages/social/CollectionPage.tsx:92`, `pages/social/CommunityFeedPage.tsx:124`,
  `pages/social/components/ProfileFusionsCard.tsx:33`.
- **C2 — chrome ponctuel (5)** : `pages/games/UndercoverEntry.tsx:165` (`visible:outline-[#F4F1E8]`),
  `pages/social/OpenDataPage.tsx:212` (`visible:outline-[#F4F1E8]`),
  `pages/games/components/VsRosterPicker.tsx:69` (`shadow-[#F4F1E8]`),
  `pages/labs/NeuralDiagnosticsPage.tsx:63` (`border-t-[#F4F1E8]`),
  `pages/social/LeaderboardPage.tsx:38` (`ring-[#8F94A5]`).

- [ ] **Step 2: Mesurer chaque site sur sa surface réelle**

Pour chacun, relever : ce qu'il y a **dessous** (image, `bg-surface-*`, surface déclarée `data-bs-theme="dark"`), et le contraste du contenu porté, dans les **deux** éditions. Le calcul WCAG utilisé par le dépôt :

```python
def lin(c):
    c /= 255
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
def L(h):
    h = h.lstrip('#'); r, g, b = (int(h[i:i+2], 16) for i in (0, 2, 4))
    return 0.2126*lin(r) + 0.7152*lin(g) + 0.0722*lin(b)
def cr(a, b):
    l1, l2 = sorted((L(a), L(b)), reverse=True)
    return (l1 + 0.05) / (l2 + 0.05)
```

Repères du dépôt : papier `#E7E7E1`, feuillet `#F7F6F2`, fond de nuit `#0B0C10`, panneau `#0F1016`.

- [ ] **Step 3: Écrire le rapport**

`docs/analysis/2026-08-17-lot-c-encres-residuelles.md` : un site par ligne, avec sa surface, ses deux contrastes, et une recommandation parmi — *convertir vers un token thématisé* / *nommer une seconde encre invariante* / *laisser tel quel, avec la raison*.

Hypothèse à confirmer ou infirmer par la mesure, **pas** à présumer : C1 sont des voiles posés sur des `<img>` (vérifié sur `HeroBanner:22` et `DetailHero:56` — `absolute inset-0 bg-gradient-to-b from-[#0B0C10]/70 via-[#0B0C10]/85 to-[#0B0C10]` directement au-dessus d'une affiche). Un voile assombrit une photographie, et une photographie ne change pas d'édition ; si la mesure le confirme, la réponse est une **seconde encre invariante** (`encre: '#0B0C10'`), pas un token thématisé. Cela **dépasse le périmètre approuvé** du design : le proposer, ne pas le faire.

- [ ] **Step 4: S'arrêter et demander l'arbitrage**

Présenter le rapport. **Ne convertir aucun site du lot C sans accord explicite.**

- [ ] **Step 5: Commit du seul rapport**

```bash
git add docs/analysis/2026-08-17-lot-c-encres-residuelles.md
git -c core.autocrlf=false commit -m "docs(analysis): les 31 encres residuelles, mesurees sur leur surface reelle"
```

---

### Task 6: Mettre `TODO.md` à jour

**Files:**
- Modify: `TODO.md` (item « 314 classes Tailwind arbitraires »)

- [ ] **Step 1: Réécrire l'item avec les chiffres obtenus**

Y faire figurer : le compte restant réel (mesuré, pas estimé), le fait que l'or est désormais une encre invariante nommée, que `MigrationDialog:177` est exclu avec sa raison, et que le lot C attend un arbitrage. Ne pas cocher l'item : le lot C reste ouvert.

- [ ] **Step 2: Vérifier les chiffres avant de les écrire**

```bash
cd frontend/src && grep -roE '\-\[#[0-9a-fA-F]{3,8}\]' --include="*.tsx" --include="*.ts" --include="*.css" . | wc -l
```

- [ ] **Step 3: Commit**

```bash
git add TODO.md
git -c core.autocrlf=false commit -m "docs(todo): l or avait un nom pour le texte, aucun pour le fond"
```
