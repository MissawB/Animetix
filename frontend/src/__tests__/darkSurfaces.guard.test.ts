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
  // Tâche 4 — AISafetyAuditPage.tsx, EconomicAuditPage.tsx et
  // ObservabilityConsolePage.tsx sont volontairement ABSENTS d'ici. Leurs
  // lignes signalées (bg-surface-card dark:bg-navy-9XX) n'étaient pas des
  // exceptions au cas par cas : c'était le détecteur qui matchait à
  // l'intérieur d'un utilitaire `dark:`-préfixé, qui ne s'applique que sous
  // un ancêtre déjà en nuit. Corrigé dans DARK_BG (lookbehind ci-dessus),
  // pas ici — geler ça en EXCEPTIONS aurait caché un défaut du détecteur
  // derrière une liste d'entrées "vérifiées" à la place de le réparer.
  //
  // Tâche 5 — pages/labs/CognitionHubPage.tsx (lignes 109, 239) : la page
  // elle-même est tokenisée (`bg-surface-bg text-surface-text` à la racine),
  // seuls deux `<span>` isolés portent un fond fixe (`bg-[#020202]/80` et
  // `/90`, le médaillon du glyphe de chaque synapse et le noyau central).
  // Aucun des deux ne contient de `text-surface-text`/`text-surface-muted`
  // imbriqué : leur seul enfant est le glyphe lui-même, dont la couleur est
  // fixée par un `style={{ color: … }}` (priorité sur tout héritage) —
  // jamais une classe `text-surface-*`. Ce style référence bien un TOKEN
  // pour 3 des 7 synapses (`rgb(var(--color-info-ink))`, etc., cf. `META` en
  // tête de fichier — le cas signalé en revue du chantier précédent
  // « premier plan tokenisé, fond littéral »), mais c'est une encre de
  // catégorie (`--color-info/warning/accent-ink`), pas un token de SURFACE
  // (`--color-text`/`--color-muted`) : hors du périmètre de ce garde-fou et
  // de ce sous-projet (voir design, « Le problème »). Un vrai bug potentiel,
  // mais différent de celui que ce garde-fou détecte — pas corrigé ici.
  'pages/labs/CognitionHubPage.tsx':
    'lignes 109, 239 : fond fixe sur un <span> dont le seul enfant est un glyphe coloré par style={{ color }} (encre de catégorie ou hex littéral), aucun text-surface-* imbriqué ni hérité (le style inline prime) — voir commentaire ci-dessus',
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

// SKIP jusqu'à la tâche 7 : ce garde-fou décrit encore 7 fichiers à traiter
// (tâche 6 — 23 au départ, 20 après la tâche 3, 14 après les déclarations de
// la tâche 4, 11 après la correction du faux positif `dark:` du même jour,
// 7 après les déclarations/exceptions de la tâche 5). Le `.skip` part quand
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
