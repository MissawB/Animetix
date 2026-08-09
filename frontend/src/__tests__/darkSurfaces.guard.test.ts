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

  // Tâche 4 — ces trois fichiers ne contiennent PAS de fond sombre fixe. Les
  // lignes repérées par le balayage sont `bg-surface-card dark:bg-navy-9XX` :
  // `bg-surface-card` EST le token (papier clair en matin, cf. index.css
  // --color-card), et `dark:bg-navy-9XX` ne s'applique QUE sous un ancêtre
  // qui porte déjà [data-bs-theme="dark"] — donc seulement quand le document
  // est DÉJÀ en édition de nuit. En matin, ces conteneurs sont clairs, pas
  // sombres : le texte tokenisé qu'ils portent (encre sombre) est correct sur
  // un fond clair. Le balayage matche la sous-chaîne "bg-navy-9XX" sans voir
  // le préfixe "dark:" qui la conditionne. Poser data-bs-theme="dark" ici
  // rendrait ces panneaux sombres EN MATIN AUSSI (et ferait basculer les
  // dark: imbriqués avec eux) — un changement d'apparence non demandé, que le
  // design du chantier exclut explicitement ("on déclare ce qu'elles sont
  // déjà" ; ces panneaux ne sont pas déjà sombres en matin).
  'pages/admin/AISafetyAuditPage.tsx':
    'lignes 92, 204, 311 : bg-surface-card dark:bg-navy-950(/40), pas un fond fixe — voir commentaire ci-dessus',
  'pages/admin/EconomicAuditPage.tsx':
    'lignes 113, 197, 314 : bg-surface-card dark:bg-navy-950(/40), pas un fond fixe — voir commentaire ci-dessus',
  'pages/dev/ObservabilityConsolePage.tsx':
    'lignes 78, 176, 262 : bg-surface-card dark:bg-navy-950(/40), pas un fond fixe — voir commentaire ci-dessus',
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

// SKIP jusqu'à la tâche 7 : ce garde-fou décrit 23 fichiers encore à déclarer
// (tâches 3 à 6). Le `.skip` part quand la liste est vide — pas avant.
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
