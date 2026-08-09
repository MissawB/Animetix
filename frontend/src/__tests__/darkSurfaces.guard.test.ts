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

// SKIP jusqu'à la tâche 7 : ce garde-fou décrit encore 11 fichiers à traiter
// (tâches 5 et 6 — 23 au départ, 20 après la tâche 3, 14 après les
// déclarations de la tâche 4, 11 après la correction du faux positif
// `dark:` du même jour). Le `.skip` part quand la liste est vide — pas avant.
describe.skip('surfaces sombres non déclarées', () => {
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
