import { readFileSync, readdirSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { describe, it, expect } from 'vitest';

// Le frontend est en `"type": "module"` : `__dirname` n'existe pas ici.
export const SRC = join(dirname(fileURLToPath(import.meta.url)), '..');

/** Parcours maison, en chemins POSIX. Sans dépendance : les globbers présents
 *  dans node_modules ne sont que des dépendances TRANSITIVES de Vite.
 *  Exporté : réutilisé par `darkSurfaces.accentClash.guard.test.ts` — un seul
 *  parcours de fichiers, pas deux implémentations à maintenir en synchronisation. */
export function walk(dir: string, prefix = ''): string[] {
  const out: string[] = [];
  for (const entry of readdirSync(dir, { withFileTypes: true })) {
    const rel = prefix ? `${prefix}/${entry.name}` : entry.name;
    if (entry.isDirectory()) out.push(...walk(join(dir, entry.name), rel));
    else if (entry.name.endsWith('.tsx')) out.push(rel);
  }
  return out;
}

// Retire les commentaires en ligne et les commentaires bloc (donc aussi les
// commentaires JSX qui utilisent la même syntaxe entre accolades — celles-ci
// restent, seul le contenu du commentaire est effacé) AVANT toute détection.
// Chaque caractère effacé est remplacé par un espace ; les retours à la
// ligne sont conservés, donc les numéros de ligne rapportés par `scan()`
// restent exacts.
//
// Nécessaire : nos propres commentaires FR expliquant une déclaration
// répètent la même chaîne que le code qu'ils décrivent (l'attribut
// `data-bs-theme="dark"`, un fond `bg-navy-900`…) — c'est la CONVENTION du
// chantier, pas un accident. `Modal.tsx:138` mentionne l'attribut en
// commentaire ; `DifficultySelector.tsx:50` fait de même pour un token. Sans
// ce retrait, `DECLARE` et `DARK_BG` matchent le commentaire au lieu du JSX
// — bug qui a fait échouer en silence la première tentative de mutation sur
// `Modal.tsx` (retirer l'attribut réel ne suffisait pas : le commentaire
// juste au-dessus « déclarait » quand même le fichier).
//
// Un marqueur de commentaire à l'intérieur d'une chaîne (simple ou double
// guillemet, ou gabarit entre accents graves — y compris une expression
// interpolée imbriquée) n'EST PAS un commentaire — sinon les URLs
// (`https://…`) et les gabarits WebSocket du dépôt (protocole + `//` + hôte,
// interpolés) seraient tronqués à tort. D'où le suivi d'état ci-dessous
// plutôt qu'un simple `.replace()` global : une regex ne sait pas qu'elle
// est « dans » une chaîne.
export function stripComments(texte: string): string {
  let out = '';
  let i = 0;
  const n = texte.length;
  // Profondeur d'accolades ouverte DANS chaque expression `${…}` imbriquée :
  // une pile car un template littéral peut en contenir un autre.
  const gabarits: number[] = [];
  let mode: 'normal' | 'simple' | 'double' | 'gabarit' = 'normal';

  while (i < n) {
    const c = texte[i];
    const deux = texte.slice(i, i + 2);

    if (mode === 'normal') {
      if (deux === '//') {
        while (i < n && texte[i] !== '\n') {
          out += ' ';
          i++;
        }
        continue;
      }
      if (deux === '/*') {
        out += '  ';
        i += 2;
        while (i < n && texte.slice(i, i + 2) !== '*/') {
          out += texte[i] === '\n' ? '\n' : ' ';
          i++;
        }
        if (i < n) {
          out += '  ';
          i += 2;
        }
        continue;
      }
      if (c === "'" || c === '"' || c === '`') {
        mode = c === "'" ? 'simple' : c === '"' ? 'double' : 'gabarit';
        out += c;
        i++;
        continue;
      }
      if (c === '}' && gabarits.length) {
        if (gabarits[gabarits.length - 1] > 0) gabarits[gabarits.length - 1]--;
        else {
          gabarits.pop();
          mode = 'gabarit';
        }
        out += c;
        i++;
        continue;
      }
      if (c === '{' && gabarits.length) {
        gabarits[gabarits.length - 1]++;
        out += c;
        i++;
        continue;
      }
      out += c;
      i++;
      continue;
    }

    if (mode === 'simple' || mode === 'double') {
      const guillemet = mode === 'simple' ? "'" : '"';
      if (c === '\\') {
        out += c + (texte[i + 1] ?? '');
        i += 2;
        continue;
      }
      if (c === guillemet) {
        mode = 'normal';
      }
      out += c;
      i++;
      continue;
    }

    // mode === 'gabarit' : template littéral (backticks)
    if (c === '\\') {
      out += c + (texte[i + 1] ?? '');
      i += 2;
      continue;
    }
    if (c === '`') {
      mode = 'normal';
      out += c;
      i++;
      continue;
    }
    if (deux === '${') {
      gabarits.push(0);
      mode = 'normal';
      out += deux;
      i += 2;
      continue;
    }
    out += c;
    i++;
  }
  return out;
}

/** Fonds sombres codés en dur, qui ne bougent pas avec le thème.
 *  Le lookbehind négatif `(?<!dark:)` exclut les utilitaires PRÉFIXÉS
 *  `dark:` : `dark:bg-navy-950` ne s'applique que sous un ancêtre qui porte
 *  DÉJÀ `[data-bs-theme="dark"]` — le fond de base (souvent un token comme
 *  `bg-surface-card`) est théma-réactif, pas fixe. Sans cette exclusion, le
 *  balayage matche la sous-chaîne `bg-navy-950` à l'intérieur de
 *  `dark:bg-navy-950` et signale un conteneur qui n'a rien à déclarer :
 *  mesuré à 23 des 60 occurrences dans `src` (38 %) avant ce correctif —
 *  un faux positif systématique, pas une exception au cas par cas. Un
 *  lookbehind est préféré à un `.replace(/dark:\S+/g, '')` préalable : la
 *  regex reste la seule source de vérité, pas une regex + un pré-traitement
 *  à maintenir en synchronisation avec elle.
 *
 *  SEUIL D'OPACITÉ (revue « faux fond fixe » du même jour) : un fond
 *  TRANSLUCIDE composité sur le papier du matin n'est pas nécessairement
 *  sombre — sous un certain seuil d'alpha, le résultat composité est plus
 *  proche du papier que de la couleur source, et forcer l'encre de nuit
 *  dessus est une RÉGRESSION, pas une correction. Mesuré (compositing WCAG
 *  exact, `--color-bg` matin `231 231 225`, `bg-navy-900` = `#1a1a2e`,
 *  `bg-navy-950` = `#0f0f1a`) :
 *
 *    bg-navy-900/20  -> rgb(190 190 189)  text 9.83->1.65   muted 3.37->1.63   NUIT CASSE
 *    bg-navy-900/50  -> rgb(129 129 136)  text 4.73->3.42   muted 1.62->1.28   NUIT CASSE
 *    bg-navy-950/50  -> rgb(123 123 126)  text 4.33->3.74   muted 1.48->1.40   NUIT CASSE
 *    bg-navy-900/55  -> rgb(118 118 127)  text 4.07->3.98   (quasi égal — zone morte)
 *    bg-navy-900/60  -> rgb(108 108 118)  text 3.52->4.60   muted 1.21->1.72   NUIT AIDE
 *    bg-navy-900/80  -> rgb( 67  67  82)  text 1.88->8.59   muted 1.55->3.21   NUIT AIDE
 *    bg-navy-900/90  -> rgb( 47  47  64)  text 1.39->11.61  muted 2.09->4.34   NUIT AIDE
 *
 *  Le croisement (où l'encre de nuit devient MEILLEURE que l'encre du jour
 *  ambiante) tombe vers 55-60 % pour `navy-900` ET `navy-950` — mesuré, pas
 *  supposé (script `translucent_check.mjs`/`crossover.mjs`, compositing +
 *  luminance relative WCAG standard). En dessous de 60 %, déclarer AGGRAVE
 *  le contraste (texte clair sur un fond qui reste majoritairement clair) ;
 *  à 60 % et au-dessus, déclarer AIDE (le composité reste majoritairement
 *  sombre). Le seuil ci-dessous (`6\d|7\d|8\d|9\d|100`, donc 60-100 %) est
 *  calé sur cette mesure — pas sur l'estimation « ~90 % » qui aurait
 *  EXCLU `bg-navy-900/80`, un cas où déclarer est la bonne correction
 *  (`MangaReader.tsx` lignes 86/109 : muté 1.55->3.21, un progrès, pas une
 *  régression, même si 3.21 reste sous 4.5 — un problème d'encre muted trop
 *  pâle MÊME à sa valeur de nuit sur cette surface précise, pas un problème
 *  de déclaration, donc hors périmètre de ce garde-fou).
 *
 *  Étendu au même motif hex (`bg-[#0…]`) par cohérence structurelle — même
 *  physique de compositing, même risque. PAS étendu à `bg-cyberpunk-bg` /
 *  `bg-anime-dark-(bg|card)` : aucun usage nu (hors `dark:`) avec suffixe
 *  d'opacité n'existe aujourd'hui dans `src` pour ces deux motifs (vérifié
 *  par grep), donc rien à mesurer ni à corriger là — mais le même angle
 *  mort existerait si un tel usage apparaissait. Noté, non traité ici. */
const DARK_BG =
  /(?<!dark:)(?:bg-navy-(7|8|9)\d\d(?:\/(?:6\d|7\d|8\d|9\d|100))?(?![\w/])|bg-\[#0[0-9a-f]{5}\](?:\/(?:6\d|7\d|8\d|9\d|100))?(?![\w/])|bg-cyberpunk-bg|bg-anime-dark-(bg|card))/i;
/** Un voile ne porte pas de contenu : il n'a rien à déclarer. */
const VOILE = /fixed inset-0/;
/** Du texte dont la couleur suit le thème. C'est lui que le fond fixe trahit.
 *  Élargi en revue de tâche 5 : la version d'origine ne reconnaissait que les
 *  deux tokens de SURFACE (`text-surface-text`/`text-surface-muted`) et
 *  ratait deux familles pourtant tout aussi théma-réactives — mesuré sur
 *  `CognitionHubPage.tsx` (le glyphe posé sur `bg-[#020202]/80`, exclu à
 *  tort comme « hors périmètre » avant cette revue) :
 *   a) les tokens d'ENCRE (`text-accent-ink`, `text-info-ink`,
 *      `text-warning-ink`, `text-on-accent`) — mêmes variables `--color-*-ink`
 *      réalignées par édition dans `index.css` (L28-30 en matin, L60-62 en
 *      nuit) que les tokens de surface ; un fond fixe les casse pareil.
 *      Mesuré sur ce glyphe : 2.15:1 (info-ink), 1.93:1 (warning-ink),
 *      1.92:1 (accent-ink) sur `bg-[#020202]/80` composité au papier du
 *      matin — sous le seuil 3:1 (AA, marque non textuelle) — contre
 *      3.42:1 / 7.63:1 / 4.67:1 une fois le conteneur déclaré.
 *   b) la livraison par OBJET DE STYLE plutôt que par classe —
 *      `style={{ color: node.hex }}` où `node.hex` vaut
 *      `rgb(var(--color-info-ink))` : aucune regex sur les classes ne peut
 *      voir une valeur qui transite par une variable JS avant d'atteindre
 *      le DOM. Le signal ici est nécessairement plus grossier — la
 *      présence littérale de `rgb(var(--color-` n'importe où dans le
 *      fichier — car on ne peut pas, en texte brut, relier la variable JS à
 *      l'attribut `style` qui la consomme ; c'est un signal FICHIER, pas un
 *      signal ligne, comme `DARK_BG`/`DECLARE` le sont déjà pour la même
 *      raison structurelle. */
const TOKEN_TEXT =
  /text-surface-(text|muted)|text-(accent|info|warning)-ink|text-on-accent|rgb\(var\(--color-/;
export const DECLARE = /data-bs-theme="dark"/;

/**
 * Fichiers où le balayage voit un conteneur sombre ET du texte tokenisé, mais
 * où la LECTURE montre qu'ils ne sont pas imbriqués — le texte vit ailleurs
 * dans le fichier. Chaque entrée dit ce qui a été vérifié.
 *
 * Cette liste se remplit en tâches 3 à 6, une entrée par fichier réellement
 * examiné. Ne rien y mettre sans avoir lu le fichier.
 */
const EXCEPTIONS: Record<string, string> = {
  // Revue finale (Finding 4) — SEPT des huit entrées historiques de cette
  // liste (les six fantômes `<Card>` de la tâche 5 : SynapticConfigPanel,
  // SynapticWeightMatrix, SynapticSimulationPanel, XaiReportDisplay,
  // GameHistoryPanel, MarketWikiPage ; plus CharacterDetailPage de la
  // tâche 6) sont RETIRÉES ici. Elles sont mortes depuis le seuil
  // d'opacité de `DARK_BG` (60-100 % ou sans suffixe) : leurs fonds sont
  // tous `/40` ou `/50`, donc `DARK_BG` ne matche même plus leur ligne —
  // le fichier ne franchit jamais `if (!lignesSombres.length) continue;`
  // et n'atteint jamais `if (rel in EXCEPTIONS)`. L'ancien test de
  // péremption (« l'entrée devient périmée si le fichier se déclare ou
  // perd TOKEN_TEXT ») ne pose jamais la question qui compte — « sans
  // cette entrée, le fichier serait-il encore signalé ? » — donc ne les
  // voyait pas. Le nouveau test ci-dessous (deuxième `it`) pose cette
  // question et les aurait fait échouer ; elles sont retirées plutôt que
  // gardées mortes. Seule `StaffDetailPage.tsx` reste : sans elle,
  // `bg-navy-900` (opaque, sans suffixe) franchit toujours le seuil et le
  // fichier est bien re-signalé — c'est la seule entrée porteuse.
  'pages/media/StaffDetailPage.tsx':
    "ligne 106 : bg-navy-900 (opaque, avatar de repli) ne contient qu'une icône Users, aucun texte — rien à déclarer ici. La ligne 119 (bg-navy-900/50, ex-déclarée) ne matche plus DARK_BG du tout depuis le seuil d'opacité : composité rgb(129 129 136) sur le papier du matin, la déclaration cassait text-surface-text (4.73->3.42) sans réparer text-surface-muted (1.62->1.28, déjà cassé) — voir le commentaire de DARK_BG.",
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
 * trois bugs sur le chantier précédent.
 *
 * QUATRIÈME ANGLE MORT (tâche 5, deuxième revue) : ce balayage lit des
 * CHAÎNES DE CLASSES, pas la CASCADE CSS qui en résulte. Il ne peut pas
 * savoir qu'une classe de fond perd face au fond par défaut d'un composant
 * wrapper (`<Card>`, `<Button>`, ou similaire qui compose sa propre classe
 * de fond APRÈS le `className` reçu — ou, plus précisément, dont la RÈGLE
 * compilée apparaît plus tard dans la feuille de style, à spécificité
 * égale : c'est l'ordre des règles qui tranche, jamais l'ordre dans
 * l'attribut `className`). Un tel fond est un CONTENEUR FANTÔME : la
 * classe existe dans le JSX, la règle existe dans le CSS, mais elle ne
 * s'applique jamais visuellement. Six fichiers de la tâche 5 en étaient —
 * voir les entrées `EXCEPTIONS` « conteneurs fantômes ».
 *
 * En cas de doute, aucune lecture de classes ne tranche : `npm run build`
 * puis lire `dist/assets/*.css`. Chercher la position de la règle de fond
 * suspecte (`.bg-navy-…{`) et celle de la règle de fond du composant
 * wrapper (`.bg-surface-card,…{`) — à spécificité de sélecteur égale
 * (les deux sont de simples classes), celle qui apparaît EN DERNIER dans
 * le fichier gagne. C'est la méthode qui a débusqué les six fantômes de
 * cette tâche.
 *
 * CINQUIÈME ANGLE MORT (revue « faux fond fixe translucide », même jour) :
 * un fond `bg-navy-…/NN` sous le seuil d'opacité (voir le commentaire de
 * `DARK_BG`) N'EST PAS un bug de contraste à corriger en déclarant — c'est
 * un fond qui reste majoritairement CLAIR une fois composité sur le papier
 * du matin. Neuf déclarations de la tâche 4 avaient ce défaut : sept ont
 * été retirées (`DeveloperPortalPage.tsx` ×3, `MLOpsConsolePage.tsx` ×3,
 * `StaffDetailPage.tsx` ×1 — mesuré : l'encre du jour, AVANT déclaration,
 * était correcte ou meilleure que l'encre de nuit forcée après). Cinq de
 * ces sept étaient EN PLUS des conteneurs fantômes au sens ci-dessus (des
 * `<Card>` dont le `bg-navy-*` perdait déjà face à `bg-surface-card`) —
 * les deux défauts peuvent coexister sur le même site, l'un n'exclut pas
 * l'autre. DEUX déclarations ont été GARDÉES malgré le même motif de
 * regex (`MangaReader.tsx` lignes 86/109, `bg-navy-900/80`) : à cette
 * opacité, le composité reste majoritairement SOMBRE, et la mesure montre
 * que déclarer AIDE (texte 1.88->8.59, muted 1.55->3.21) — ne jamais
 * classer par la seule présence du motif `bg-navy-…/NN` dans un message de
 * revue, toujours recomposer et mesurer avant de décider revert ou keep.
 *
 * SIXIÈME ANGLE MORT (revue finale, Finding 2, puis sa revue de complétude) :
 * ce balayage ne regarde que si un descendant PERD du contraste — il n'a
 * jamais vérifié qu'un sous-arbre déclaré ne contient pas, lui, une surface
 * OPAQUE et CLAIRE emboîtée (`bg-anime-accent` et toute la famille
 * `bg-brand-*`/`bg-shu`/`bg-kon` : des fonds fixes pensés pour une encre
 * elle aussi fixe, `text-on-accent`, pas pour `text-surface-*` qui suit le
 * thème). Deux sites d'abord trouvés dans `MangaReader.tsx`, puis CINQ de
 * plus par un balayage complet — la revue de complétude a montré que
 * traiter les deux premiers comme la totalité du défaut, au lieu d'un
 * ÉCHANTILLON à généraliser, est la même erreur qui avait laissé passer
 * `TraditionalMode.tsx` plus tôt sur ce chantier.
 *
 * Testable ? PARTIELLEMENT — voir `darkSurfaces.accentClash.guard.test.ts`,
 * qui porte le balayage (cas MÊME FICHIER, `scanAccentClash`) ET la
 * documentation honnête de ce qu'il NE couvre PAS (composition inter-
 * fichiers, ex. `Modal.tsx` déclaré, contenu venu de 13 autres fichiers —
 * aucune regex ne peut suivre un graphe de composants). Déplacé dans son
 * propre fichier : celui-ci a atteint la limite ESLint `max-lines`. */

function scan(exceptions: Record<string, string> = EXCEPTIONS) {
  const coupables: string[] = [];
  for (const rel of walk(SRC)) {
    if (rel.includes('__tests__') || rel.includes('.test.')) continue;
    // stripComments AVANT toute détection : voir sa doc — sinon un
    // commentaire qui MENTIONNE `data-bs-theme="dark"` ou `bg-navy-900`
    // (notre propre convention de chantier) fausse DECLARE et DARK_BG.
    const texte = stripComments(readFileSync(join(SRC, rel), 'utf8'));

    const lignesSombres = texte
      .split('\n')
      .map((l, i) => [i + 1, l] as const)
      .filter(([, l]) => DARK_BG.test(l) && !VOILE.test(l));
    if (!lignesSombres.length) continue;
    if (!TOKEN_TEXT.test(texte)) continue;
    if (DECLARE.test(texte)) continue;
    if (rel in exceptions) continue;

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

  it('chaque exception est nécessaire : sans elle, le balayage la signale à nouveau', () => {
    // Revue finale (Finding 4) : l'ancien critère (« périmée si le fichier
    // se déclare ou perd TOKEN_TEXT ») ne posait jamais la question qui
    // compte — sans cette entrée, le balayage signalerait-il encore le
    // fichier ? C'est cette question qui aurait immédiatement vu que sept
    // des huit entrées étaient mortes (le seuil d'opacité de DARK_BG les
    // délistait déjà, indépendamment de tout EXCEPTIONS). Recalculer le
    // balayage SANS chaque entrée, une à la fois, est la seule façon de
    // savoir si elle porte encore quelque chose.
    const inutiles = Object.keys(EXCEPTIONS).filter((rel) => {
      const { [rel]: _omise, ...reste } = EXCEPTIONS;
      return !scan(reste).some((msg) => msg.startsWith(`${rel} —`));
    });
    expect(inutiles).toEqual([]);
  });
});

// Troisième balayage (revue de complétude de la Finding 2) : fichier séparé
// `darkSurfaces.accentClash.guard.test.ts` — celui-ci a atteint la limite
// ESLint `max-lines` (500) en accueillant sa documentation. Voir ce fichier
// pour le balayage « surface accent opaque fixe + text-surface-text/muted »
// et le sixième angle mort ci-dessus pour ce qu'il couvre et ne couvre pas.

/* ────────────────────────────────────────────────────────────────────────
 * Revue finale (Finding 5) — DEUXIÈME BALAYAGE, SENS INVERSE.
 *
 * Tout ce qui précède ne détecte que les surfaces sombres NON déclarées. Ça
 * ne vérifie JAMAIS la direction opposée : qu'une déclaration EXISTANTE
 * repose bien sur un fond réellement opaque et sombre. C'est exactement
 * l'assertion manquante qui aurait attrapé le Finding 1 automatiquement
 * (TraditionalMode.tsx : bg-navy-900/40, composite clair sur le papier du
 * matin — une déclaration nuisible, pas correctrice) sans attendre une
 * revue humaine. Ce détecteur a été faux cinq fois de suite, TOUJOURS dans
 * le sens de la sur-déclaration (tâches 4, 5 et cette revue) : cette
 * asymétrie mérite son propre test, pas seulement un commentaire.
 *
 * Le principe : pour chaque `data-bs-theme="dark"` du dépôt, chercher un
 * fond reconnu opaque-et-sombre à proximité (même familles que DARK_BG,
 * même seuil d'opacité) — MOINS les utilitaires préfixés par un variant
 * Tailwind QUELCONQUE, pas seulement `dark:`. `hover:bg-navy-900` ne
 * colore l'élément qu'au survol : ce n'est pas SON fond de base, et le
 * confondre avec un fond permanent est exactement le bug qui aurait
 * laissé passer `GraphDebuggerPage.tsx` (voir plus bas). Un simple `(?<!:)`
 * (pas de caractère `:` juste avant le motif) exclut TOUT préfixe de
 * variant en une fois — plus général que le lookbehind `(?<!dark:)` de
 * `DARK_BG`, dont le rôle est différent (ce dernier doit laisser passer un
 * `dark:bg-navy-950` théma-réactif comme un faux positif du balayage
 * DIRECT ; ici, on veut le fond RÉEL de l'élément déclaré, jamais un état
 * conditionnel). Ne remplace pas `DARK_BG` : un nouveau motif dédié, pour
 * ne rien changer au comportement déjà revu du balayage direct. */
const OPAQUE_DARK_BG =
  /(?<!:)(?:bg-navy-(7|8|9)\d\d(?:\/(?:6\d|7\d|8\d|9\d|100))?(?![\w/])|bg-\[#0[0-9a-f]{5}\](?:\/(?:6\d|7\d|8\d|9\d|100))?(?![\w/])|bg-cyberpunk-bg|bg-anime-dark-(bg|card)|bg-surface-bg)/i;

/** Cherche la valeur de l'attribut `className` le plus proche d'un offset
 *  (avant ou après). PAS un découpage par limites de balise `<...>` : un
 *  gestionnaire d'événement intercalé (`onClick={() => ...}`) contient lui
 *  aussi un `>` littéral dans sa flèche, ce qui romprait un découpage naïf
 *  avant d'atteindre `className` — vérifié sur `GraphDebuggerPage.tsx`, où
 *  `onClick` précède `className` de deux attributs. Chercher directement le
 *  motif `className=` dans une fenêtre de caractères, sans jamais raisonner
 *  sur des balises, évite ce piège.
 *
 *  Deux passes séparées, pas une seule regex bornée à la fenêtre : la
 *  LOCALISATION du marqueur `className=` doit être bornée (pour rester
 *  « proche » de l'attribut), mais sa VALEUR peut dépasser cette fenêtre —
 *  mesuré sur `Modal.tsx`, où le littéral de gabarit du panneau fait plus de
 *  190 caractères après le marqueur. Une regex unique bornée à la fenêtre
 *  aurait coupé le gabarit avant son backtick fermant et échoué à matcher du
 *  tout — c'est le bug qui a fait échouer ce test sur Modal.tsx en premier
 *  jet : la LOCALISATION était juste, l'EXTRACTION était tronquée. */
function classeVoisine(texte: string, offset: number): string | null {
  const FENETRE = 800; // marge large sur l'écart mesuré le plus grand (Modal.tsx : 410 caractères)
  const debut = Math.max(0, offset - FENETRE);
  const fin = Math.min(texte.length, offset + FENETRE);
  const marqueur = /className=/g;
  let meilleure: { position: number; distance: number } | null = null;
  let m: RegExpExecArray | null;
  while ((m = marqueur.exec(texte.slice(debut, fin)))) {
    const position = debut + m.index;
    const distance = Math.abs(position - offset);
    if (!meilleure || distance < meilleure.distance) meilleure = { position, distance };
  }
  if (!meilleure) return null;
  const valeurRe = /^className=(?:"([^"]*)"|\{`([^`]*)`\}|\{'([^']*)'\})/;
  const mv = valeurRe.exec(texte.slice(meilleure.position, meilleure.position + 4000));
  return mv ? (mv[1] ?? mv[2] ?? mv[3] ?? '') : null;
}

/** Sites où une déclaration existe mais où aucun fond de la famille
 *  `OPAQUE_DARK_BG` n'est reconnu à proximité — vérifiés à la lecture, avec
 *  la mesure de contraste qui justifie de garder la déclaration malgré
 *  l'étiquette fausse. */
const DECLARATION_EXCEPTIONS: Record<string, string> = {
  'pages/admin/GraphDebuggerPage.tsx':
    "lignes 224, 253 : `bg-black` sur <Button> (variant par défaut « primary ») ne rend JAMAIS — Card.tsx même physique que les fantômes de la tâche 5, mais ici sur <Button> : sa règle .bg-brand-primary est émise APRÈS .bg-black dans dist/assets/*.css (spécificité égale), donc le bleu gagne toujours. Le `hover:bg-navy-900` qui s'y superposait (état conditionnel, exclu à raison par OPAQUE_DARK_BG) est retiré le 2026-09-11 : le variant définit son propre survol. La déclaration reste : sur le bleu réel (rgb(37 99 235), luminance 0.1532), elle fait lire à text-surface-text l'encre de nuit (crème) plutôt que l'encre du jour — 3.54:1 -> 4.58:1 (mesuré, compositing WCAG exact). Inoffensif en nuit (déjà déclarée par ailleurs). Commentaire au site corrigé (l'ancien affirmait à tort que bg-black était « sombre dans les deux éditions »).",
};

function scanDeclarations(exceptions: Record<string, string> = DECLARATION_EXCEPTIONS) {
  const suspects: string[] = [];
  for (const rel of walk(SRC)) {
    if (rel.includes('__tests__') || rel.includes('.test.')) continue;
    if (rel in exceptions) continue;
    const texte = stripComments(readFileSync(join(SRC, rel), 'utf8'));
    const declareGlobal = /data-bs-theme="dark"/g;
    let m: RegExpExecArray | null;
    while ((m = declareGlobal.exec(texte))) {
      const classe = classeVoisine(texte, m.index);
      if (classe === null || !OPAQUE_DARK_BG.test(classe)) {
        const ligne = texte.slice(0, m.index).split('\n').length;
        suspects.push(
          `${rel} — data-bs-theme="dark" ligne ${ligne} sans fond opaque-et-sombre ` +
            `reconnu à proximité (className vu : ${classe ?? '<introuvable>'}).\n` +
            `  Vérifier que ce conteneur est réellement sombre (compositer et mesurer),\n` +
            `  ou l'inscrire dans DECLARATION_EXCEPTIONS avec la raison et la mesure.`,
        );
      }
    }
  }
  return suspects;
}

describe('déclarations sombres sans fond opaque confirmé', () => {
  it('chaque data-bs-theme="dark" repose sur un fond reconnu opaque-et-sombre', () => {
    expect(scanDeclarations().join('\n\n')).toBe('');
  });

  it('chaque exception de déclaration est nécessaire : sans elle, le second balayage la signale', () => {
    const inutiles = Object.keys(DECLARATION_EXCEPTIONS).filter((rel) => {
      const { [rel]: _omise, ...reste } = DECLARATION_EXCEPTIONS;
      return !scanDeclarations(reste).some((msg) => msg.startsWith(`${rel} —`));
    });
    expect(inutiles).toEqual([]);
  });
});
