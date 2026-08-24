import { test, expect } from '@playwright/test';
import { readFileSync, readdirSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { CONFIG } from './fixtures/a11yApi';

/**
 * Un fond passé en `className` à `<Card>` ou `<Button>` ne gagne PAS
 * automatiquement : les deux composants posent déjà leur propre `bg-*`, et à
 * spécificité égale c'est la règle émise en DERNIER dans la feuille compilée
 * qui l'emporte — pas celle écrite en dernier dans l'attribut. Résultat : une
 * partie de ces fonds ne rend jamais, en silence, et personne ne le voit.
 *
 * Ce garde-fou vit en e2e et non en test unitaire pour une raison de fond :
 * **l'ordre d'émission est une propriété du CSS compilé**, pas du source. Une
 * liste figée de classes « mortes » serait fausse dès que Tailwind change son
 * tri ou qu'une couleur est renommée, et rien ne le signalerait. On mesure donc
 * la vraie cascade dans le navigateur.
 *
 * Ce qu'il a trouvé au premier passage (2026-08-24) : 42 fonds morts sur 24
 * fichiers, dont quatre panneaux `bg-<saturé> text-white` qui rendaient du
 * blanc sur le papier du matin (~1.04:1, illisible) — et l'item du TODO qui
 * décrivait le défaut n'en annonçait que six.
 *
 * Le verdict est PAR COULEUR, jamais global : face à `bg-brand-primary`,
 * `bg-blue-600` perd mais `bg-yellow-400`, `bg-red-600` et `bg-emerald-600`
 * gagnent. Aucune règle du type « fond personnalisé = mort » ne tient.
 */

const SRC = join(dirname(fileURLToPath(import.meta.url)), '..', 'src');

function walk(dir: string, prefix = ''): string[] {
  const out: string[] = [];
  for (const entry of readdirSync(dir, { withFileTypes: true })) {
    const rel = prefix ? `${prefix}/${entry.name}` : entry.name;
    if (entry.isDirectory()) out.push(...walk(join(dir, entry.name), rel));
    else if (/\.tsx$/.test(entry.name)) out.push(rel);
  }
  return out;
}

/** Le fond que le composant pose lui-même, et que la classe passée doit battre. */
const BASE: Record<string, string> = {
  Card: 'bg-surface-card',
  Button: 'bg-brand-primary', // variant `primary`, celui par défaut
};

/** Utilitaires `bg-*` qui ne posent aucune couleur : hors sujet. */
const NOT_A_COLOR =
  /^bg-(gradient|cover|contain|center|no-repeat|repeat|fixed|local|scroll|clip|origin|blend|auto|top|bottom|left|right|none|transparent|current|inherit)/;

type Site = { file: string; line: number; tag: string; cls: string };

function scanSource(): Site[] {
  const sites: Site[] = [];
  for (const file of walk(SRC)) {
    if (file.includes('__tests__')) continue;
    const lines = readFileSync(join(SRC, file), 'utf8').split('\n');
    lines.forEach((line, i) => {
      // balise ouvrante la plus proche au-dessus
      let tag: string | null = null;
      for (let j = i; j >= Math.max(0, i - 8); j--) {
        const m = lines[j].match(/<([A-Za-z][A-Za-z0-9.]*)/g);
        if (m) {
          tag = m[m.length - 1].slice(1);
          break;
        }
      }
      if (!tag || !(tag in BASE)) return;
      // Un `variant=` explicite change la base ; on ne traite que le défaut,
      // les autres variants sont hors périmètre plutôt que mal jugés.
      if (tag === 'Button' && /variant=/.test(lines.slice(Math.max(0, i - 8), i + 1).join(' ')))
        return;
      const str = line.match(/className=(?:"|\{`|\{")([^"`]*)/);
      if (!str) return;
      for (const [, cls] of str[1].matchAll(/(?:^|\s)(bg-[\w/.[\]#-]+)(?=\s|$)/g)) {
        // Une VARIANTE (`dark:`, `hover:`…) ajoute un sélecteur, donc gagne :
        // hors sujet. Seules les classes nues sont en jeu, et la regex ci-dessus
        // ne peut pas en capturer avec un `:` puisqu'il n'est pas dans sa classe.
        if (NOT_A_COLOR.test(cls)) continue;
        if (cls === BASE[tag]) continue;
        sites.push({ file, line: i + 1, tag, cls });
      }
    });
  }
  return sites;
}

test.describe('fonds morts par cascade @e2e', () => {
  test('aucun fond passé à <Card> ou <Button> n’est écrasé en silence', async ({ page }) => {
    test.setTimeout(120000);
    const sites = scanSource();

    await page.route('**/api/v1/config/**', (r) => r.fulfill({ json: CONFIG }));
    await page.goto('/static/');
    await page.waitForLoadState('networkidle', { timeout: 15000 }).catch(() => {});

    const pairs = [...new Set(sites.map((s) => `${s.tag}|${s.cls}`))];
    const verdicts = await page.evaluate((input) => {
      const probe = (cls: string) => {
        const el = document.createElement('div');
        el.className = cls;
        document.body.appendChild(el);
        const c = getComputedStyle(el).backgroundColor;
        el.remove();
        return c;
      };
      const out: Record<string, boolean> = {};
      for (const pair of input.pairs) {
        const [tag, cls] = pair.split('|');
        const base = input.bases[tag];
        // La classe est MORTE si poser les deux donne exactement ce que la base
        // donne seule — et qu'elle-même dit autre chose.
        out[pair] = probe(`${base} ${cls}`) === probe(base) && probe(cls) !== probe(base);
      }
      return out;
    }, { pairs, bases: BASE });

    const dead = sites.filter((s) => verdicts[`${s.tag}|${s.cls}`]);
    const message = dead.length
      ? `${dead.map((s) => `${s.file}:${s.line} — <${s.tag}> ${s.cls}`).join('\n')}\n\n` +
        `Ces fonds ne rendent JAMAIS : ${Object.entries(BASE)
          .map(([t, b]) => `<${t}> pose ${b}`)
          .join(', ')}, et la règle émise en dernier gagne.\n` +
        `Retirer la classe (le composant rend déjà son fond tokenisé), ou —\n` +
        `si la couleur est voulue — la déclarer par une variante, qui elle\n` +
        `l'emporte : \`dark:bg-navy-950\` fonctionne là où \`bg-navy-950\` est mort.\n` +
        `Vérifier alors le TEXTE : un panneau prévu coloré porte souvent\n` +
        `\`text-white\`, illisible une fois retombé sur la surface tokenisée.`
      : '';
    expect(message).toBe('');
  });
});
