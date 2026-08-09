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
function stripComments(texte: string): string {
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
 *  à maintenir en synchronisation avec elle. */
const DARK_BG =
  /(?<!dark:)(?:bg-navy-(7|8|9)\d\d|bg-\[#0[0-9a-f]{5}\]|bg-cyberpunk-bg|bg-anime-dark-(bg|card))/i;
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
  // Tâche 4 — AISafetyAuditPage.tsx, EconomicAuditPage.tsx et
  // ObservabilityConsolePage.tsx sont volontairement ABSENTS d'ici. Leurs
  // lignes signalées (bg-surface-card dark:bg-navy-9XX) n'étaient pas des
  // exceptions au cas par cas : c'était le détecteur qui matchait à
  // l'intérieur d'un utilitaire `dark:`-préfixé, qui ne s'applique que sous
  // un ancêtre déjà en nuit. Corrigé dans DARK_BG (lookbehind ci-dessus),
  // pas ici — geler ça en EXCEPTIONS aurait caché un défaut du détecteur
  // derrière une liste d'entrées "vérifiées" à la place de le réparer.
  //
  // Tâche 5 (première passe) — pages/labs/CognitionHubPage.tsx avait ici une
  // entrée EXCEPTIONS : le glyphe posé sur `bg-[#020202]/80`/`/90` est
  // coloré par `style={{ color: node.hex }}`, jamais par une classe
  // `text-surface-*`, donc invisible à `TOKEN_TEXT` d'origine — jugé à tort
  // « hors périmètre ». Revue du coordinateur : `node.hex` vaut
  // `rgb(var(--color-info-ink))` pour 3 des 7 synapses, un token
  // THÉMA-RÉACTIF comme les tokens de surface, mesuré sous le seuil 3:1 sur
  // ce fond fixe en édition du matin (2.15:1 / 1.93:1 / 1.92:1 selon
  // l'encre). C'est exactement le bug de ce chantier — le détecteur avait
  // un angle mort, pas le fichier une exception légitime. `TOKEN_TEXT`
  // élargi ci-dessus (tokens d'encre + signal `rgb(var(--color-`) le
  // reconnaît maintenant ; le fichier est déclaré (voir
  // `CognitionHubPage.tsx` lignes 109/239) et cette entrée retirée.
  //
  // Tâche 5 (deuxième revue) — CONTENEURS FANTÔMES. Les six entrées
  // ci-dessous passent un `bg-navy-*` en `className` à `<Card>`
  // (`components/ui/Card.tsx:32` compose
  // `bg-surface-card … ${className}`). L'ORDRE dans l'attribut `className`
  // ne compte pas pour la cascade CSS — seul l'ordre des RÈGLES dans la
  // feuille de style compilée compte, à spécificité égale (les deux sont
  // des sélecteurs à une classe, 0-0-1-0). Vérifié en construisant le
  // dépôt (`npm run build`) et en lisant `dist/assets/*.css` : la règle
  // `.bg-navy-*` de chaque fichier ci-dessous apparaît AVANT la règle de
  // base `.bg-surface-card,.bg-surface-card\/80{…}` — donc `bg-surface-card`
  // gagne TOUJOURS, et le `bg-navy-*` ne s'affiche jamais, dans aucune
  // édition. Ces conteneurs sont déjà théma-réactifs (via `bg-surface-card`)
  // et déjà appariés à du texte théma-réactif : il n'y a pas de bug de
  // contraste ici, et poser `data-bs-theme="dark"` les rendrait sombres EN
  // PERMANENCE en édition du matin — une régression visuelle que ce
  // chantier n'a pas le droit de produire. Le `bg-navy-*` lui-même est un
  // bug préexistant et mort (quelqu'un voulait ces panneaux navy, la
  // cascade l'en empêche silencieusement) — hors périmètre, non corrigé
  // ici, à traiter séparément.
  'components/labs/SynapticConfigPanel.tsx':
    'lignes 65, 131 : bg-navy-950/40 passé en className à <Card>, qui compose bg-surface-card … ${className} (Card.tsx:32) — dans dist/assets/*.css, .bg-navy-950\\/40 précède la règle de base .bg-surface-card, donc bg-surface-card gagne toujours ; conteneur fantôme, jamais sombre — voir commentaire ci-dessus',
  'components/labs/SynapticWeightMatrix.tsx':
    'ligne 27 : même motif — bg-navy-950/40 sur <Card>, bg-surface-card gagne toujours dans dist/assets/*.css — voir commentaire ci-dessus',
  'components/labs/SynapticSimulationPanel.tsx':
    'ligne 23 : même motif — bg-navy-950/40 sur <Card>, bg-surface-card gagne toujours dans dist/assets/*.css — voir commentaire ci-dessus',
  'components/XaiReportDisplay.tsx':
    'ligne 60 : même motif — bg-navy-950/50 sur <Card>, bg-surface-card gagne toujours dans dist/assets/*.css — voir commentaire ci-dessus',
  'features/social/components/GameHistoryPanel.tsx':
    'ligne 40 : même motif — bg-navy-900/40 sur <Card>, bg-surface-card gagne toujours dans dist/assets/*.css — voir commentaire ci-dessus',
  'pages/explore/MarketWikiPage.tsx':
    'ligne 138 : même motif — bg-navy-900/40 sur <Card>, bg-surface-card gagne toujours dans dist/assets/*.css — voir commentaire ci-dessus',

  // Tâche 6 — le fond sombre fixe ne porte AUCUN texte tokenisé nested :
  // TOKEN_TEXT matche ailleurs dans le fichier (fil d'Ariane, badges),
  // pas à l'intérieur de CE conteneur-ci. Lu ligne par ligne avant
  // d'excepter — pas une exception de convenance.
  //
  // Note : `pages/media/StaffDetailPage.tsx` a le même genre de conteneur
  // sans texte nested à sa ligne 106 (avatar de repli, une icône Users
  // seule), mais n'a PAS d'entrée ici — le fichier porte déjà
  // data-bs-theme="dark" (ligne 119, un conteneur voisin réellement
  // tokenisé), donc `scan()` saute tout le fichier avant même de consulter
  // EXCEPTIONS. Y ajouter une entrée ferait échouer le second test de ce
  // fichier (exception « périmée » car DECLARE matche déjà).
  'pages/media/CharacterDetailPage.tsx':
    "ligne 110 : bg-navy-900/50 (archétype/alignement/popularité) ne contient que des spans sans classe couleur (opacity-30 uniquement) ou coloriés en text-anime-accent/text-blue-400 — aucun d'eux ne matche TOKEN_TEXT (text-surface-*, *-ink, text-on-accent, rgb(var(--color-). Le seul token de la ligne, border-surface-text/5, est une bordure, pas une couleur de texte. Le TOKEN_TEXT du fichier vient d'ailleurs (ex. ligne 52, hors de ce conteneur) — rien à déclarer ici.",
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
 * cette tâche. */

function scan() {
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

// SKIP jusqu'à la tâche 7 : ce garde-fou décrit encore 4 fichiers à traiter
// (tâche 6 — 23 au départ, 20 après la tâche 3, 14 après les déclarations de
// la tâche 4, 11 après la correction du faux positif `dark:` du même jour,
// 7 après les déclarations/exceptions de la tâche 5, TOKEN_TEXT élargi en
// première revue de la tâche 5 sans changer le compte, 4 après la seconde
// revue — 4 déclarations de tâche 5 annulées (conteneurs fantômes sous
// <Card>, jamais sombres) et 3 fichiers en plus exceptés pour le même
// motif). Le `.skip` part quand
// la liste est vide — pas avant.
describe.skip('surfaces sombres non déclarées', () => {
  it('tout conteneur sombre portant du texte tokenisé se déclare', () => {
    expect(scan().join('\n\n')).toBe('');
  });

  it("aucune exception ne survit à la correction du fichier qu'elle couvre", () => {
    // Si un fichier est déclaré ou nettoyé mais reste listé, l'entrée doit
    // partir — sinon le garde-fou se relâche en silence.
    const perimees = Object.keys(EXCEPTIONS).filter((rel) => {
      const texte = stripComments(readFileSync(join(SRC, rel), 'utf8'));
      return DECLARE.test(texte) || !TOKEN_TEXT.test(texte);
    });
    expect(perimees).toEqual([]);
  });
});
