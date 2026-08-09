# Les surfaces sombres non déclarées — plan d'implémentation

> **Pour les agents :** SOUS-COMPÉTENCE REQUISE — utiliser
> `superpowers:subagent-driven-development` (recommandé) ou
> `superpowers:executing-plans` pour dérouler ce plan tâche par tâche. Les
> étapes utilisent la syntaxe `- [ ]` pour le suivi.

**But :** déclarer par `data-bs-theme="dark"` les conteneurs qui sont sombres en
toutes circonstances, pour que le texte tokenisé qu'ils portent cesse de rendre
de l'encre claire sur du sombre en édition du matin.

**Architecture :** un seul attribut par conteneur. `tailwind.config.js` déclare
`darkMode: ['class', '[data-bs-theme="dark"]']` et `index.css` attache les
triplets de nuit au même sélecteur, donc l'attribut commande **à la fois** les
variables CSS et les variantes `dark:`. Aucun code n'est ajouté ; on déclare ce
que ces surfaces sont déjà.

**Pile :** React 18 + TypeScript, Tailwind v4 (tokens `rgb(var(--x) /
<alpha-value>)`), Vitest + Testing Library.

**Design de référence :** [`2026-08-09-surfaces-sombres-design.md`](./2026-08-09-surfaces-sombres-design.md)

## Contraintes globales

- **Marquer un conteneur si, et seulement si, il a un fond sombre FIXE ET porte
  du contenu.** Un `fixed inset-0 bg-black/80` est un voile : il ne porte rien,
  on ne le marque pas.
- **Le conteneur est souvent petit.** Dans `MangaReader`, c'est une barre
  d'outils `bg-navy-900/80`, pas la racine de la page. Un fichier peut en avoir
  plusieurs ; le design en donne les lignes, mais elles ont pu bouger.
- **Vérifier avant de marquer.** Le balayage repère qu'un fichier contient un
  conteneur sombre ET des tokens de texte, pas que les seconds sont **dans** le
  premier. Si la lecture montre qu'ils sont ailleurs, ne pas marquer : inscrire
  le fichier dans les exceptions du garde-fou avec la raison.
- **Ne convertir aucune couleur.** Ni les `-[#hex]`, ni les `text-white/NN` :
  ces derniers sont corrects sur un fond sombre déclaré. C'est un autre
  sous-projet.
- **Déclarer un conteneur ne corrige que le texte dont la classe de couleur est
  À L'INTÉRIEUR.** `color` s'hérite en valeur **calculée** : un
  `text-surface-text` posé sur la racine de la page substitue son `var()`
  là-haut, dans l'édition courante, et un descendant sans classe de couleur
  hérite de la valeur déjà résolue. Redéfinir `--color-text` sous lui n'y change
  rien — rien ne relance la substitution. Pour un conteneur dont le texte
  **hérite** au lieu de déclarer sa couleur, il faut donc lui poser aussi sa
  propre classe (`text-surface-text` ou `text-surface-muted`) : c'est la seule
  exception à « ne changer aucune classe », et elle est nécessaire, pas
  cosmétique. Pour chaque conteneur déclaré, dire si son texte porte sa propre
  classe ou s'il hérite.
- **Rien ne doit changer en édition de nuit.** C'est le critère de vérification
  le plus simple du chantier.
- **Déclarer un conteneur bascule aussi les utilitaires `dark:` qu'il
  contient**, et pas seulement les tokens. La variante `dark:` de Tailwind
  s'active sur un ancêtre `[data-bs-theme="dark"]` **à n'importe quel niveau** :
  un `bg-gray-50 dark:bg-black/20` situé dans un conteneur déclaré prendra
  désormais sa branche sombre dans les DEUX éditions. C'est en général une
  amélioration — une teinte pensée pour du clair laisse place à celle pensée
  pour du sombre, sur une surface qui est sombre — mais c'est un **changement
  d'apparence en édition du matin**, et il se vérifie, il ne se suppose pas.
  Six fichiers de ce plan en contiennent : `AISafetyAuditPage` (11),
  `SeichijunreiMapPage` (11), `GraphDebuggerPage` (7),
  `ObservabilityConsolePage` (7), `EconomicAuditPage` (7), `ClubChat` (6),
  `Layout` (1). Pour chaque conteneur déclaré, lister les `dark:` qui passent
  sous lui et dire ce que chacun devient.
- Commits via `git -c core.autocrlf=false commit`, jamais `--no-verify`.
- Référence de la suite : `npx vitest run --project unit` → **1242 / 1242**.
  Toute régression est imputable à ce chantier.
- Toutes les commandes se lancent depuis le répertoire `frontend`.
- **Le checkout principal a du travail backend non committé** (GuardChain) qui
  n'appartient pas à ce chantier. Travailler dans un worktree isolé et ne jamais
  toucher à `backend/`.

## Structure des fichiers

**Créés**

| Fichier | Responsabilité |
| --- | --- |
| `frontend/src/__tests__/darkSurfaces.guard.test.ts` | Exiger qu'un conteneur au fond sombre fixe portant du texte tokenisé soit déclaré. Liste d'exceptions justifiées. |

**Modifiés** — jusqu'à 24 fichiers, groupés par tâche ci-dessous. Chacun reçoit
un attribut, jamais une couleur.

---

## Task 1 — `Modal`, le patron

**Fichiers**

- Modifier : `frontend/src/components/ui/Modal.tsx` (le panneau, vers la ligne 143)
- Test : `frontend/src/components/ui/__tests__/Modal.test.tsx` (existe déjà)

**Interfaces**

- Consomme : rien.
- Produit : le patron que les tâches 3 à 6 reproduisent — l'attribut posé sur
  l'élément qui porte la classe de fond sombre, sans autre changement.

`Modal` est le cas le plus rentable du chantier : **12 composants** rendent
dedans, dont `ClubDashboard` (54 tokens de texte), `ClubDiscoveryPage` (48),
`MangaDetailModal` (46) et `CategoryManagerModal`, dont les champs de saisie
mesurent **1.07:1** en édition du matin.

- [ ] **Étape 1 : écrire le test qui échoue**

Ajouter ce cas à `frontend/src/components/ui/__tests__/Modal.test.tsx`, dans le
`describe` existant :

```tsx
  it('déclare son panneau comme surface sombre', () => {
    // Le panneau est `bg-navy-900/95 dark:bg-[#0a0a14]` : sombre dans les DEUX
    // éditions. Sans cette déclaration, un enfant qui écrit `text-surface-text`
    // reçoit l'encre de l'édition COURANTE — en matin, #16150F sur #1a1a2e,
    // soit 1.07:1. Invisible. Douze composants rendent ici.
    render(
      <Modal isOpen onClose={vi.fn()} title="Test Dialog">
        <div>Modal Content</div>
      </Modal>,
    );

    expect(screen.getByRole('dialog')).toHaveAttribute('data-bs-theme', 'dark');
  });
```

- [ ] **Étape 2 : lancer le test et vérifier qu'il échoue**

```bash
npx vitest run --project unit src/components/ui/__tests__/Modal.test.tsx
```

Attendu : ÉCHEC — l'attribut `data-bs-theme` est absent du `role="dialog"`.

- [ ] **Étape 3 : déclarer le panneau**

Dans `Modal.tsx`, sur le `motion.div` qui porte `role="dialog"` (celui dont la
classe contient `bg-navy-900/95 dark:bg-[#0a0a14]`), ajouter l'attribut juste
après `role` et `aria-modal`, et la note qui explique pourquoi :

```tsx
          <motion.div
            ref={modalRef}
            tabIndex={-1}
            role="dialog"
            aria-modal="true"
            // Le panneau est sombre dans les DEUX éditions (`bg-navy-900/95`
            // en matin, `#0a0a14` en nuit). Sans cette déclaration, les tokens
            // employés par les douze composants qui rendent ici prennent les
            // valeurs de l'édition courante : en matin, `text-surface-text`
            // donne #16150F sur #1a1a2e — 1.07:1, invisible. L'attribut est
            // reconnu à la fois par `darkMode` (tailwind.config.js) et par les
            // triplets d'`index.css`, donc il suffit à lui seul.
            data-bs-theme="dark"
```

Ne PAS le poser sur le `motion.div` extérieur : c'est le voile
(`fixed inset-0 bg-black/80`), il ne porte pas de contenu.

- [ ] **Étape 4 : lancer le test et vérifier qu'il passe**

```bash
npx vitest run --project unit src/components/ui/__tests__/Modal.test.tsx
```

Attendu : PASS, tous les cas du fichier.

- [ ] **Étape 5 : vérifier par mutation que le test mord**

Retirer temporairement la ligne `data-bs-theme="dark"`, relancer : le nouveau
cas DOIT rougir. Remettre la ligne, relancer : vert. Reporter les deux sorties
dans le rapport — un test qui ne sait pas échouer ne prouve rien.

- [ ] **Étape 6 : vérifier les douze consommateurs**

```bash
npx vitest run --project unit src/pages/social src/features/media src/pages/explore src/pages/labs
```

Attendu : aucune régression. Ces suites couvrent les composants qui rendent
dans `Modal`.

- [ ] **Étape 7 : commit**

```bash
git add src/components/ui/Modal.tsx src/components/ui/__tests__/Modal.test.tsx
git -c core.autocrlf=false commit -m "fix(a11y): le panneau de Modal se declare sombre, son contenu etait a 1.07"
```

---

## Task 2 — le garde-fou, écrit avant les 23 autres

**Fichiers**

- Créer : `frontend/src/__tests__/darkSurfaces.guard.test.ts`

**Interfaces**

- Consomme : le patron de la tâche 1.
- Produit : `EXCEPTIONS`, une carte `fichier -> raison` que les tâches 3 à 6
  vident au fur et à mesure. C'est le test qui échoue et que les tâches
  suivantes font passer.

Ce test est écrit AVANT les corrections : il est la liste de travail des tâches
3 à 6, et leur critère d'arrêt.

- [ ] **Étape 1 : écrire le test**

Créer `frontend/src/__tests__/darkSurfaces.guard.test.ts` :

```ts
import { readFileSync, readdirSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { describe, it, expect } from 'vitest';

// Le frontend est en `"type": "module"` : `__dirname` n'existe pas ici.
const SRC = join(dirname(fileURLToPath(import.meta.url)), '..');

/** Parcours maison, en chemins POSIX. Sans dépendance : les globbers présents
 *  dans node_modules ne sont que des dépendances TRANSITIVES de Vite. */
function walk(dir: string, prefix = ''): string[] {
  const out: string[] = [];
  for (const entry of readdirSync(dir, { withFileTypes: true })) {
    const rel = prefix ? `${prefix}/${entry.name}` : entry.name;
    if (entry.isDirectory()) out.push(...walk(join(dir, entry.name), rel));
    else if (entry.name.endsWith('.tsx')) out.push(rel);
  }
  return out;
}

/** Fonds sombres codés en dur, qui ne bougent pas avec le thème. */
const DARK_BG = /bg-navy-(7|8|9)\d\d|bg-\[#0[0-9a-f]{5}\]|bg-cyberpunk-bg|bg-anime-dark-(bg|card)/i;
/** Un voile ne porte pas de contenu : il n'a rien à déclarer. */
const VOILE = /fixed inset-0/;
/** Du texte dont la couleur suit le thème. C'est lui que le fond fixe trahit. */
const TOKEN_TEXT = /text-surface-(text|muted)/;
const DECLARE = /data-bs-theme="dark"/;

/**
 * Fichiers où le balayage voit un conteneur sombre ET du texte tokenisé, mais
 * où la LECTURE montre qu'ils ne sont pas imbriqués — le texte vit ailleurs
 * dans le fichier. Chaque entrée dit ce qui a été vérifié.
 *
 * Cette liste se remplit en tâches 3 à 6, une entrée par fichier réellement
 * examiné. Ne rien y mettre sans avoir lu le fichier.
 */
const EXCEPTIONS: Record<string, string> = {
  // rempli par les tâches 3 à 6
};

/* LIMITE CONNUE, ASSUMÉE. Ce balayage raisonne au FICHIER, pas au conteneur :
 * il constate qu'un fichier contient un fond sombre fixe, du texte tokenisé et
 * une déclaration, sans vérifier que la déclaration couvre BIEN CE conteneur-là.
 * Un fichier à deux conteneurs sombres dont un seul est déclaré passe donc.
 *
 * Décider de l'imbrication demanderait d'analyser le JSX, pas de le lire en
 * texte. Le filet contre ce cas est la lecture exigée à l'étape 1 de chaque
 * tâche, pas ce test. Écrit ici pour que personne ne prenne ce garde-fou pour
 * plus fort qu'il n'est — c'est exactement la confusion qui a laissé passer
 * trois bugs sur le chantier précédent. */

function scan() {
  const coupables: string[] = [];
  for (const rel of walk(SRC)) {
    if (rel.includes('__tests__') || rel.includes('.test.')) continue;
    const texte = readFileSync(join(SRC, rel), 'utf8');

    const lignesSombres = texte
      .split('\n')
      .map((l, i) => [i + 1, l] as const)
      .filter(([, l]) => DARK_BG.test(l) && !VOILE.test(l));
    if (!lignesSombres.length) continue;
    if (!TOKEN_TEXT.test(texte)) continue;
    if (DECLARE.test(texte)) continue;
    if (rel in EXCEPTIONS) continue;

    coupables.push(
      `${rel} — fond sombre fixe ligne(s) ${lignesSombres.map(([i]) => i).join(', ')}\n` +
        `  Ce conteneur reste sombre dans les deux éditions, mais le texte\n` +
        `  tokenisé qu'il porte suit le thème du document : en édition du matin,\n` +
        `  cela donne de l'encre sombre sur du sombre (mesuré 1.07:1 sur Modal).\n` +
        `  Poser data-bs-theme="dark" SUR CE CONTENEUR, ou, si le texte tokenisé\n` +
        `  n'est pas à l'intérieur, l'inscrire dans EXCEPTIONS avec la raison.\n` +
        `  Voir docs/plans/2026-08-09-surfaces-sombres-design.md`,
    );
  }
  return coupables;
}

describe('surfaces sombres non déclarées', () => {
  it('tout conteneur sombre portant du texte tokenisé se déclare', () => {
    expect(scan().join('\n\n')).toBe('');
  });

  it("aucune exception ne survit à la correction du fichier qu'elle couvre", () => {
    // Si un fichier est déclaré ou nettoyé mais reste listé, l'entrée doit
    // partir — sinon le garde-fou se relâche en silence.
    const perimees = Object.keys(EXCEPTIONS).filter((rel) => {
      const texte = readFileSync(join(SRC, rel), 'utf8');
      return DECLARE.test(texte) || !TOKEN_TEXT.test(texte);
    });
    expect(perimees).toEqual([]);
  });
});
```

- [ ] **Étape 2 : lancer le test et constater l'ampleur**

```bash
npx vitest run --project unit src/__tests__/darkSurfaces.guard.test.ts
```

Attendu : ÉCHEC listant **23 fichiers** (les 24 du design moins `Modal`, traité
en tâche 1). Reporter la liste exacte dans le rapport : c'est la liste de
travail des tâches 3 à 6, et elle fait foi sur les numéros de ligne actuels.

- [ ] **Étape 3 : vérifier que le garde-fou mord dans l'autre sens**

Retirer temporairement `data-bs-theme="dark"` de `Modal.tsx` : `Modal.tsx` doit
apparaître dans la liste. Le remettre : il en sort. Reporter les deux sorties.

- [ ] **Étape 4 : commit**

Le test est ROUGE et c'est voulu — il décrit le travail restant. Pour ne pas
laisser la suite rouge entre deux tâches, le marquer `it.fail` n'est PAS la
solution (il passerait pour les mauvaises raisons). À la place, committer le
fichier avec `describe.skip` et une note, puis retirer le `.skip` en tâche 7 :

```ts
// SKIP jusqu'à la tâche 7 : ce garde-fou décrit 23 fichiers encore à déclarer
// (tâches 3 à 6). Le `.skip` part quand la liste est vide — pas avant.
describe.skip('surfaces sombres non déclarées', () => {
```

```bash
git add src/__tests__/darkSurfaces.guard.test.ts
git -c core.autocrlf=false commit -m "test(theme): un garde-fou qui exige la declaration des surfaces sombres"
```

---

## Task 3 — le lecteur manga

**Fichiers**

- Modifier : `frontend/src/features/manga-reader/components/MangaReader.tsx` (fonds sombres lignes 83, 106, 116, 202)
- Modifier : `frontend/src/features/manga-reader/components/modes/TraditionalMode.tsx` (ligne 286)
- Modifier : `frontend/src/pages/media/MangaReaderPage.tsx` (ligne 151)

**Interfaces**

- Consomme : le patron de la tâche 1, le garde-fou de la tâche 2.
- Produit : trois fichiers de moins dans la liste du garde-fou.

`MangaReader` est le cas qui montre pourquoi le conteneur est souvent petit :
la ligne 83 est une **barre d'outils** `bg-navy-900/80` dont les boutons portent
`text-surface-muted hover:text-surface-text`. C'est cette barre qui se déclare,
pas la racine de la page.

- [ ] **Étape 1 : lire chaque conteneur avant de le toucher**

Pour chacune des six lignes ci-dessus, ouvrir le fichier et répondre :
le texte tokenisé est-il **à l'intérieur** de ce conteneur ? Un conteneur sombre
dont les enfants n'emploient que `text-white/NN` n'a rien à déclarer — mais le
déclarer ne casse rien non plus ; le déclarer seulement s'il porte des tokens
garde le diff minimal et honnête.

- [ ] **Étape 2 : déclarer les conteneurs retenus**

Pour chacun, ajouter l'attribut sur l'élément qui porte la classe de fond, avec
une note courte en français disant que ce fond ne bouge pas avec le thème.
Exemple, sur la barre d'outils de `MangaReader.tsx` :

```tsx
        {/* Fond navy fixe : il ne suit pas le thème, donc les tokens de ses
            boutons doivent lire l'édition de nuit. */}
        <div
          data-bs-theme="dark"
          className="bg-navy-900/80 backdrop-blur-md p-1.5 rounded-2xl flex gap-1 border border-surface-text/10"
        >
```

Si la lecture montre que les tokens sont ailleurs, inscrire le fichier dans
`EXCEPTIONS` du garde-fou avec la raison constatée, par exemple :

```ts
  'features/manga-reader/components/modes/TraditionalMode.tsx':
    "le seul fond sombre est une vignette d'aperçu sans texte ; les tokens sont dans la barre d'outils du parent",
```

- [ ] **Étape 3 : vérifier le recul de la liste**

```bash
npx vitest run --project unit src/__tests__/darkSurfaces.guard.test.ts
```

(le test est encore `describe.skip` — le lancer en retirant temporairement le
`.skip`, puis le remettre). Attendu : les trois fichiers de cette tâche ont
disparu de la liste ; il en reste 20.

- [ ] **Étape 4 : non-régression**

```bash
npx tsc --noEmit
npx vitest run --project unit src/features/manga-reader src/pages/media
```

Attendu : `tsc` muet, aucune régression.

- [ ] **Étape 5 : commit**

```bash
git add src/features/manga-reader src/pages/media/MangaReaderPage.tsx src/__tests__/darkSurfaces.guard.test.ts
git -c core.autocrlf=false commit -m "fix(a11y): le lecteur manga declare ses surfaces sombres"
```

---

## Task 4 — les consoles admin et dev

**Fichiers**

- Modifier : `frontend/src/pages/admin/GraphDebuggerPage.tsx` (lignes 210, 234)
- Modifier : `frontend/src/pages/admin/AISafetyAuditPage.tsx` (92, 204, 311)
- Modifier : `frontend/src/pages/admin/EconomicAuditPage.tsx` (113, 197, 314)
- Modifier : `frontend/src/pages/dev/DeveloperPortalPage.tsx` (124, 223, 273)
- Modifier : `frontend/src/pages/dev/ObservabilityConsolePage.tsx` (78, 176, 262)
- Modifier : `frontend/src/pages/dev/MLOpsConsolePage.tsx` (50, 106, 129)

**Interfaces**

- Consomme : le patron de la tâche 1, le garde-fou de la tâche 2.
- Produit : six fichiers de moins dans la liste du garde-fou.

Ces pages sont des consoles techniques, délibérément nocturnes. Elles n'ont
aucune raison de suivre le thème, mais rien ne le dit aujourd'hui.

- [ ] **Étape 1 : lire chaque conteneur avant de le toucher**

Même question qu'en tâche 3, pour les dix-sept lignes ci-dessus : le texte
tokenisé est-il à l'intérieur de ce conteneur ?

- [ ] **Étape 2 : déclarer les conteneurs retenus**

Même geste qu'en tâche 3 : l'attribut sur l'élément qui porte la classe de fond,
avec une note courte. Si une page est nocturne **de bout en bout**, préférer un
seul attribut sur son conteneur racine à trois attributs sur ses panneaux — le
diff est plus petit et l'intention plus claire. Le vérifier par la lecture, pas
le supposer.

- [ ] **Étape 3 : vérifier le recul de la liste**

```bash
npx vitest run --project unit src/__tests__/darkSurfaces.guard.test.ts
```

(en retirant temporairement le `.skip`). Attendu : les six fichiers de cette
tâche ont disparu ; il en reste 14.

- [ ] **Étape 4 : non-régression**

```bash
npx tsc --noEmit
npx vitest run --project unit src/pages/admin src/pages/dev
```

- [ ] **Étape 5 : commit**

```bash
git add src/pages/admin src/pages/dev src/__tests__/darkSurfaces.guard.test.ts
git -c core.autocrlf=false commit -m "fix(a11y): les consoles admin et dev declarent leurs surfaces sombres"
```

---

## Task 5 — les labs et les panneaux synaptiques

**Fichiers**

- Modifier : `frontend/src/components/labs/SynapticConfigPanel.tsx` (65, 131)
- Modifier : `frontend/src/components/labs/SynapticWeightMatrix.tsx` (27)
- Modifier : `frontend/src/components/labs/SynapticSimulationPanel.tsx` (23)
- Modifier : `frontend/src/pages/labs/CognitionHubPage.tsx` (109, 239)

**Interfaces**

- Consomme : le patron de la tâche 1, le garde-fou de la tâche 2.
- Produit : quatre fichiers de moins dans la liste du garde-fou.

`CognitionHubPage` demande de l'attention : la page elle-même est tokenisée
(`bg-surface-bg`), et seuls deux de ses éléments ont un fond sombre fixe
(`bg-[#020202]/80` et `/90`). C'est exactement le fichier « mixte » que le design
annonce — déclarer la page entière serait faux.

- [ ] **Étape 1 : lire chaque conteneur avant de le toucher**

Même question qu'en tâche 3. Pour `CognitionHubPage`, vérifier en particulier
si le glyphe posé sur `bg-[#020202]/80` emploie un token — c'est le cas signalé
en revue du chantier précédent (« premier plan tokenisé, fond littéral »).

- [ ] **Étape 2 : déclarer les conteneurs retenus**

Même geste qu'en tâche 3, sur l'élément qui porte la classe de fond uniquement.
Ne jamais remonter l'attribut à la racine d'une page tokenisée.

- [ ] **Étape 3 : vérifier le recul de la liste**

```bash
npx vitest run --project unit src/__tests__/darkSurfaces.guard.test.ts
```

(en retirant temporairement le `.skip`). Attendu : les quatre fichiers ont
disparu ; il en reste 10.

- [ ] **Étape 4 : non-régression**

```bash
npx tsc --noEmit
npx vitest run --project unit src/pages/labs src/components/labs
```

- [ ] **Étape 5 : commit**

```bash
git add src/components/labs src/pages/labs/CognitionHubPage.tsx src/__tests__/darkSurfaces.guard.test.ts
git -c core.autocrlf=false commit -m "fix(a11y): les panneaux de labs declarent leurs surfaces sombres"
```

---

## Task 6 — explore, media, social et les composants isolés

**Fichiers**

- Modifier : `frontend/src/pages/explore/tachidesk/components/MangaDetailDrawer.tsx` (43, 153)
- Modifier : `frontend/src/pages/explore/MarketWikiPage.tsx` (138)
- Modifier : `frontend/src/pages/explore/SeichijunreiMapPage.tsx` (73)
- Modifier : `frontend/src/pages/media/StaffDetailPage.tsx` (106, 119)
- Modifier : `frontend/src/pages/media/CharacterDetailPage.tsx` (110)
- Modifier : `frontend/src/features/social/components/ClubChat.tsx` (141, 143, 185, 186, 198, 207)
- Modifier : `frontend/src/features/social/components/GameHistoryPanel.tsx` (40)
- Modifier : `frontend/src/components/XaiReportDisplay.tsx` (60)
- Modifier : `frontend/src/components/video/Inspector.tsx` (145)
- Modifier : `frontend/src/components/Layout.tsx` (84)

**Interfaces**

- Consomme : le patron de la tâche 1, le garde-fou de la tâche 2.
- Produit : dix fichiers de moins — la liste du garde-fou tombe à zéro.

`Layout.tsx` mérite un regard particulier : c'est la coquille de l'application,
et y poser l'attribut au mauvais endroit rendrait **tout le site** nocturne.
Vérifier que le conteneur sombre de la ligne 84 est bien un élément local
(barre, encart) et non la racine.

- [ ] **Étape 1 : lire chaque conteneur avant de le toucher**

Même question qu'en tâche 3, pour les dix-sept lignes ci-dessus.

- [ ] **Étape 2 : déclarer les conteneurs retenus**

Même geste qu'en tâche 3. Pour `ClubChat`, six lignes sont signalées : il est
probable qu'un seul conteneur les englobe — préférer un attribut bien placé à
six mal placés, après lecture.

- [ ] **Étape 3 : vérifier que la liste est vide**

```bash
npx vitest run --project unit src/__tests__/darkSurfaces.guard.test.ts
```

(en retirant temporairement le `.skip`). Attendu : aucun fichier listé.

- [ ] **Étape 4 : non-régression**

```bash
npx tsc --noEmit
npx vitest run --project unit src/pages/explore src/pages/media src/features/social src/components
```

- [ ] **Étape 5 : commit**

```bash
git add src/pages/explore src/pages/media src/features/social src/components src/__tests__/darkSurfaces.guard.test.ts
git -c core.autocrlf=false commit -m "fix(a11y): explore, media et social declarent leurs surfaces sombres"
```

---

## Task 7 — activer le garde-fou et clore

**Fichiers**

- Modifier : `frontend/src/__tests__/darkSurfaces.guard.test.ts` (retirer le `.skip`)
- Modifier : `frontend/src/__tests__/nightInks.guard.test.ts` (justifier les entrées désormais couvertes)
- Modifier : `TODO.md` (racine du dépôt)

- [ ] **Étape 1 : retirer le `.skip`**

Remplacer `describe.skip(` par `describe(` et supprimer la note qui annonçait
les 23 fichiers restants.

- [ ] **Étape 2 : la suite complète**

```bash
npx vitest run --project unit
npx tsc --noEmit
npx eslint .
```

Attendu : **1242 / 1242** plus les cas ajoutés par ce chantier ; `tsc` muet ;
`eslint` sans erreur (3 warnings `react-refresh` préexistent au merge-base).

- [ ] **Étape 3 : mettre à jour le `FROZEN` de `nightInks.guard.test.ts`**

Les entrées dont le fichier vit désormais dans une surface **déclarée** ne sont
plus tolérées faute de mieux : elles sont justifiées. Mettre le commentaire de
la raison (b) à jour pour le dire, en nommant les fichiers concernés. Ne pas
changer les compteurs — aucune couleur n'a bougé.

- [ ] **Étape 4 : vérification visuelle des deux éditions**

Une suite verte ne prouve pas un contraste. Basculer le thème et regarder au
moins : une modale (le gestionnaire de catégories, dont les champs étaient à
1.07), le lecteur manga, une console admin, et `CognitionHubPage`. Vérifier le
critère du design — **rien ne doit avoir changé en édition de nuit**.

- [ ] **Étape 5 : fermer la ligne du TODO**

```markdown
- [x] **Les surfaces sombres non déclarées** — _(fermé 2026-08-09)_ 24 conteneurs
      avaient un fond sombre fixe sans `data-bs-theme` : leurs enfants tokenisés
      rendaient de l'encre claire sur du sombre en édition du matin (mesuré
      **1.07:1** dans `Modal`, où rendent 12 composants). Déclarés, avec un
      garde-fou dans `src/__tests__/darkSurfaces.guard.test.ts`. Débloque le
      sous-projet des classes arbitraires, qui sait maintenant sur quelle surface
      repose chaque classe.
```

- [ ] **Étape 6 : commit**

```bash
git add src/__tests__ TODO.md
git -c core.autocrlf=false commit -m "test(theme): le garde-fou des surfaces sombres passe au vert"
```

---

## Auto-revue

**Couverture du design.** Les 24 fichiers du design sont répartis : `Modal` en
tâche 1, les 23 autres en tâches 3 à 6 (3 + 6 + 4 + 10 = 23). Le garde-fou
annoncé par le design est la tâche 2, activé en tâche 7. Le critère de tri
(« fond sombre fixe ET porte du contenu ») est rappelé dans les contraintes
globales et appliqué à l'étape 1 de chaque tâche. La vérification visuelle et le
critère « rien ne change en nuit » sont en tâche 7.

**Types.** Aucun type n'est introduit ; le seul artefact partagé est la carte
`EXCEPTIONS` définie en tâche 2 et alimentée par les tâches 3 à 6.

**Ce que le plan ne couvre pas.** Les 314 classes `-[#hex]` (sous-projet 2) et
les 47 classes des fichiers mixtes (sous-projet 3). Aucune couleur n'est
convertie ici.

**Un risque nommé.** Les numéros de ligne viennent d'un balayage daté ; ils
peuvent avoir bougé. L'étape 2 de la tâche 2 les réétablit, et chaque tâche
commence par lire le conteneur au lieu de faire confiance au numéro.
