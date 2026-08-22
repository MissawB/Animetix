import { readFileSync, readdirSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { describe, it, expect } from 'vitest';

/* Deux dettes de couleur que `nightInks.guard.test.ts` ne voyait PAS, et qui
 * ont donc grossi en silence sous un garde-fou vert :
 *
 *  1. les classes Tailwind arbitraires `-[#hex]` dont la couleur n'est AUCUNE
 *     des sept encres de l'édition de nuit — `nightInks` ne connaît que ces
 *     sept-là, tout le reste passait ;
 *  2. l'opacité posée sur `surface-muted` en texte, qui est tokenisée, donc
 *     invisible à un garde qui cherche des littéraux — et pourtant sous le
 *     seuil AA dans TOUTES les configurations mesurables.
 *
 * Preuve de (1), le 2026-08-21 : entre le 2026-08-09 et cette date, la dette
 * `-[#hex]` a crû de +66 occurrences sans qu'un seul test rougisse, apportées
 * par `features/research/` qui employait un gris `#6B7280` / `#767C8C` hors
 * palette. Un compte figé GLOBAL aurait suffi à l'attraper, mais il aurait
 * aussi laissé un fichier empirer tant qu'un autre s'améliorait : c'est
 * exactement la dérive qu'on veut interdire, d'où un compte PAR FICHIER.
 */

const SRC = join(dirname(fileURLToPath(import.meta.url)), '..');

/** Même parcours maison que `nightInks.guard`, et pour la même raison : les
 *  globbers de `node_modules` ne sont que des dépendances transitives de Vite. */
function walk(dir: string, prefix = ''): string[] {
  const out: string[] = [];
  for (const entry of readdirSync(dir, { withFileTypes: true })) {
    const rel = prefix ? `${prefix}/${entry.name}` : entry.name;
    if (entry.isDirectory()) out.push(...walk(join(dir, entry.name), rel));
    else if (/\.(ts|tsx|css)$/.test(entry.name)) out.push(rel);
  }
  return out;
}

const sources = () => walk(SRC).filter((f) => !f.includes('__tests__'));

// ---------------------------------------------------------------------------
// 1. Classes arbitraires `-[#hex]` hors édition de nuit
// ---------------------------------------------------------------------------

/** Les sept encres de nuit sont EXCLUES d'ici : `nightInks.guard` les gèle
 *  déjà, fichier par fichier. Les compter aux deux endroits obligerait à
 *  éditer deux cartes à chaque changement, et la seconde finirait périmée. */
const NIGHT_INKS = new Set(['fdb913', '8f94a5', 'f4f1e8', '0f1016', '0b0c10', 'e8442b', '5d7fd3']);

const ARBITRARY_HEX = /-\[#([0-9a-fA-F]{3,8})\]/g;

function countArbitraryHex(): Record<string, number> {
  const counts: Record<string, number> = {};
  for (const file of sources()) {
    const text = readFileSync(join(SRC, file), 'utf8');
    ARBITRARY_HEX.lastIndex = 0;
    let match: RegExpExecArray | null;
    let n = 0;
    while ((match = ARBITRARY_HEX.exec(text))) {
      if (!NIGHT_INKS.has(match[1].toLowerCase())) n += 1;
    }
    if (n > 0) counts[file] = n;
  }
  return counts;
}

/** Compte FIGÉ au 2026-08-21 : 74 occurrences sur 48 fichiers. Baisser un
 *  chiffre quand on convertit ; ne JAMAIS l'augmenter. Le second test
 *  ci-dessous refuse aussi les entrées devenues trop hautes, pour que le
 *  garde-fou ne se relâche pas en silence après un nettoyage. */
const FROZEN_HEX: Record<string, number> = {
  'components/Layout.tsx': 1,
  'components/Navbar.tsx': 1,
  'components/layout/SettingsDrawer.tsx': 1,
  'components/ui/Modal.tsx': 1,
  'components/video/Inspector.tsx': 2,
  'features/billing/components/GameLayout.tsx': 1,
  'features/home/components/CreativeForge.tsx': 2,
  'features/home/components/HeroSection.tsx': 1,
  'features/home/components/MultiplayerModes.tsx': 1,
  'features/manga-reader/components/MangaReader.tsx': 2,
  'features/media/library/LibraryBackupPanel.tsx': 1,
  // `@apply ... text-[#d97706] dark:text-[#fdb913]` — la même paire écrite à
  // la main que celle de `features/research`, mais dans une classe de
  // composant. Elle n'est PAS une définition de token : à convertir comme les
  // autres, elle n'est ici que parce que le fichier a par ailleurs le droit
  // de contenir des hex (c'est lui qui définit la palette).
  'index.css': 1,
  'pages/admin/AdminCurationPage.tsx': 1,
  'pages/admin/AdminDSPyDashboard.tsx': 1,
  'pages/admin/AdminDashboardPage.tsx': 1,
  'pages/admin/AdminEvalPage.tsx': 1,
  'pages/admin/AdminGoldDatasetPage.tsx': 1,
  'pages/admin/FinancialDashboardPage.tsx': 2,
  'pages/admin/GraphDebuggerPage.tsx': 1,
  'pages/admin/SOTABenchmarkPage.tsx': 1,
  'pages/admin/TTCMonitoringPage.tsx': 1,
  'pages/admin/UserManagementPage.tsx': 1,
  'pages/auth/LoginPage.tsx': 2,
  'pages/auth/RegisterPage.tsx': 2,
  'pages/billing/PricingPage.tsx': 6,
  'pages/companion/CompanionChatPage.tsx': 1,
  'pages/explore/SeichijunreiMapPage.tsx': 1,
  'pages/explore/tachidesk/components/MangaDetailDrawer.tsx': 3,
  'pages/games/AkinetixPage.tsx': 5,
  'pages/games/AkinetixRLPage.tsx': 2,
  'pages/games/AniminatorPage.tsx': 2,
  'pages/games/CodeMangaRoom.tsx': 2,
  'pages/games/QuizWhoDuelArenaPage.tsx': 2,
  'pages/games/TheaterPage.tsx': 1,
  'pages/games/UndercoverEntry.tsx': 1,
  'pages/games/components/ClassicHintsPanel.tsx': 1,
  'pages/labs/CognitionHubPage.tsx': 4,
  'pages/labs/components/AudioLabSynthesisForm.tsx': 1,
  'pages/labs/components/SingularityLabCard.tsx': 1,
  'pages/media/components/DetailHero.tsx': 1,
  'pages/search/ExpertNexusPage.tsx': 1,
  'pages/search/components/ExpertNexusPanel.tsx': 2,
  'pages/social/ClubDiscoveryPage.tsx': 1,
  'pages/social/ClubEventPage.tsx': 2,
  'pages/social/CollectionPage.tsx': 1,
  'pages/social/FriendsPage.tsx': 1,
  'pages/social/OpenDataPage.tsx': 1,
  'pages/social/TransparencyPage.tsx': 1,
};

// ---------------------------------------------------------------------------
// 2. Opacité sur `surface-muted`
// ---------------------------------------------------------------------------

/** Lit les triplets d'un bloc de `index.css`, désigné par son sélecteur. On ne
 *  code pas les valeurs en dur : si quelqu'un éclaircit le papier ou fonce le
 *  gris, le test ci-dessous doit le RECALCULER et changer d'avis tout seul. */
function readTokens(selector: string): Record<string, [number, number, number]> {
  const css = readFileSync(join(SRC, 'index.css'), 'utf8');
  const start = css.indexOf(selector);
  if (start < 0) throw new Error(`sélecteur introuvable dans index.css : ${selector}`);
  const open = css.indexOf('{', start);
  const block = css.slice(open, css.indexOf('}', open));
  const out: Record<string, [number, number, number]> = {};
  for (const [, name, triplet] of block.matchAll(/--color-(bg|card|muted|text):\s*([\d\s]+);/g)) {
    const [r, g, b] = triplet.trim().split(/\s+/).map(Number);
    out[name] = [r, g, b];
  }
  return out;
}

const luminance = ([r, g, b]: number[]) =>
  [r, g, b]
    .map((c) => c / 255)
    .map((c) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4))
    .reduce((acc, c, i) => acc + [0.2126, 0.7152, 0.0722][i] * c, 0);

const contrast = (a: number[], b: number[]) => {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
};

/** Composition alpha du gris sur son fond, en sRGB. */
const over = (ink: number[], bg: number[], alpha: number) =>
  ink.map((c, i) => Math.round(alpha * c + (1 - alpha) * bg[i]));

/** Les sites d'opacité qui SUBSISTENT, et pourquoi. Ce ne sont pas des textes :
 *  ce sont des icônes (`<Search>`, `<Loader2>`, `<Library>`…) posées à faible
 *  opacité comme éléments d'ambiance, plus sept fonds et bordures. Le critère
 *  de 4.5:1 ne les concerne pas — celui de 1.4.11 (3:1) ne vise que les
 *  graphiques PORTEURS DE SENS, et ceux-ci doublent tous un libellé. Deux
 *  entrées sont du texte, vérifiées `aria-hidden` à la main :
 *  `ExploreToolbar:53` (micro-libellé décoratif) et `LoreWorldMapPage:61`
 *  (enveloppe d'une icône `<ImageOff>`). Compte FIGÉ au 2026-08-21. */
const FROZEN_ALPHA: Record<string, number> = {
  'components/shared/PersonalizationPanel.tsx': 1,
  'pages/companion/CompanionChatPage.tsx': 1,
  'pages/explore/components/ExploreToolbar.tsx': 1,
  'pages/explore/tachidesk/components/CatalogToolbar.tsx': 1,
  'pages/explore/tachidesk/components/ExtensionsTab.tsx': 1,
  'pages/explore/tachidesk/components/MangaGrid.tsx': 1,
  'pages/games/AkinetixPage.tsx': 3,
  'pages/games/ClassicGamePage.tsx': 3,
  'pages/games/DuelArenaPage.tsx': 3,
  'pages/games/EmojiPage.tsx': 1,
  'pages/games/TheaterPage.tsx': 1,
  'pages/games/UndercoverEntry.tsx': 2,
  'pages/games/WorldBossPage.tsx': 1,
  'pages/games/components/ClassicGuessTrail.tsx': 1,
  'pages/games/components/ClassicHintsPanel.tsx': 1,
  'pages/graph/LoreWorldMapPage.tsx': 1,
  'pages/labs/CompilerLabPage.tsx': 1,
  'pages/labs/LiquidNeuralNetworkLabPage.tsx': 1,
  'pages/labs/MultiverseCatalogPage.tsx': 1,
  'pages/labs/SingularityCommandCenterPage.tsx': 1,
  'pages/labs/SoundscapeLabPage.tsx': 1,
  'pages/labs/SpatialLabPage.tsx': 2,
  'pages/labs/TreeOfThoughtsPage.tsx': 1,
  'pages/labs/VideoLabPage.tsx': 1,
  'pages/labs/VisualNexusPage.tsx': 1,
  'pages/labs/components/S2STranscriptConsole.tsx': 1,
  'pages/labs/components/SeiyuuResultCard.tsx': 1,
  'pages/search/ExpertNexusPage.tsx': 1,
  'pages/search/UniversalSearchHubPage.tsx': 3,
  'pages/search/components/ExpertNexusPanel.tsx': 2,
  'pages/social/AIFeedbackHistoryPage.tsx': 1,
  'pages/social/ClubDashboard.tsx': 1,
  'pages/social/ClubDiscoveryPage.tsx': 1,
  'pages/social/CollectionPage.tsx': 1,
  'pages/social/CommunityFeedPage.tsx': 1,
  'pages/social/FriendsPage.tsx': 2,
  'pages/social/LeaderboardPage.tsx': 1,
  'pages/social/NotificationsPage.tsx': 1,
  'pages/social/OpenDataPage.tsx': 1,
  'pages/social/SocialHubPage.tsx': 1,
  'pages/utils/CustomConfigPage.tsx': 2,
};

const MUTED_ALPHA = /[a-z:-]*surface-muted\/\d+/g;

function countMutedAlpha(): Record<string, number> {
  const counts: Record<string, number> = {};
  for (const file of sources()) {
    const n = (readFileSync(join(SRC, file), 'utf8').match(MUTED_ALPHA) ?? []).length;
    if (n > 0) counts[file] = n;
  }
  return counts;
}

/** Compare un relevé à sa carte figée et rend les fichiers en dépassement. */
function overBudget(found: Record<string, number>, frozen: Record<string, number>) {
  return Object.entries(found)
    .filter(([file, n]) => n > (frozen[file] ?? 0))
    .map(([file, n]) => `${file} : ${n} occurrence(s), ${frozen[file] ?? 0} tolérée(s)`);
}

/** L'inverse : une entrée figée que le code a dépassée par le bas. Sans ce
 *  test, un fichier nettoyé resterait listé et rouvrirait discrètement son
 *  budget à quiconque le remplirait à nouveau. */
function stale(found: Record<string, number>, frozen: Record<string, number>) {
  return Object.keys(frozen).filter((file) => (found[file] ?? 0) < frozen[file]);
}

describe('classes Tailwind arbitraires `-[#hex]` hors édition de nuit', () => {
  it('ne dépasse dans aucun fichier le compte figé', () => {
    const offenders = overBudget(countArbitraryHex(), FROZEN_HEX);
    expect(
      offenders.length
        ? `${offenders.join('\n')}\n\n` +
            `Une couleur codée en dur dans un \`className\` ne suit pas le thème.\n` +
            `Convertir vers un token (\`text-surface-muted\`, \`bg-surface-card\`…).\n` +
            `Les sept encres de nuit relèvent de \`nightInks.guard.test.ts\`.`
        : '',
    ).toBe('');
  });

  it('ne garde pas d’entrée périmée', () => {
    expect(stale(countArbitraryHex(), FROZEN_HEX)).toEqual([]);
  });
});

describe('opacité sur `surface-muted`', () => {
  it('est structurellement incapable d’atteindre l’AA en texte', () => {
    // C'est la JUSTIFICATION du gel ci-dessous, et elle est recalculée à
    // chaque exécution plutôt que recopiée : si la palette change au point de
    // rouvrir la porte, ce test le dira au lieu de perpétuer une interdiction
    // devenue fausse.
    const editions = {
      matin: readTokens(':root'),
      nuit: readTokens("[data-bs-theme='dark']"),
    };

    // Une classe utilitaire ne connaît pas son édition : `text-surface-muted/80`
    // rend sur le papier ET sur l'encre. C'est donc la PIRE des quatre
    // configurations qui décide, jamais la meilleure. (Prise à l'envers, cette
    // boucle déclarait `/80` conforme parce qu'il passe la nuit — à 4.51 —
    // alors qu'il tombe à 3.41 le matin.)
    const table: string[] = [];
    let bestAlpha = 100;
    for (let a = 95; a >= 5; a -= 5) {
      const ratios = Object.entries(editions).flatMap(([edition, tokens]) =>
        (['bg', 'card'] as const).map((surface) => ({
          label: `${edition}/${surface}`,
          value: contrast(over(tokens.muted, tokens[surface], a / 100), tokens[surface]),
        })),
      );
      const worst = ratios.reduce((lo, r) => (r.value < lo.value ? r : lo));
      if (worst.value >= 4.5) bestAlpha = a;
      table.push(`@${a}% : pire = ${worst.value.toFixed(2)} sur ${worst.label}`);
    }

    // Mesuré le 2026-08-21 : sur le papier `#E7E7E1`, `surface-muted` ne
    // repasse 4.5:1 qu'à 95 % d'opacité (4.54) — autrement dit il n'existe
    // aucun palier utile entre « discret » et « lisible ». La hiérarchie
    // visuelle doit donc passer par la TAILLE, la GRAISSE ou la CASSE, pas
    // par l'opacité. Les 97 sites de texte qui l'utilisaient ont été
    // convertis ce jour-là ; ce test empêche l'idiome de revenir.
    expect(
      bestAlpha >= 95
        ? ''
        : `Un alpha à ${bestAlpha}% atteint désormais 4.5:1 — l'interdiction\n` +
            `n'est plus fondée, rouvrir la question plutôt que geler.\n${table.join('\n')}`,
    ).toBe('');
  });

  it('ne subsiste que sur des icônes et des fonds, au compte figé', () => {
    const offenders = overBudget(countMutedAlpha(), FROZEN_ALPHA);
    expect(
      offenders.length
        ? `${offenders.join('\n')}\n\n` +
            `\`text-surface-muted/NN\` est sous l'AA sur toute surface déclarée\n` +
            `(2.82 à 70 % sur papier, 1.49 à 30 %). Pour du TEXTE, retirer\n` +
            `l'alpha : \`text-surface-muted\` mesure 5.05 le matin, 6.47 la nuit,\n` +
            `et la hiérarchie se dit en taille / graisse / casse. Pour une ICÔNE\n` +
            `d'ambiance, ajouter l'entrée ici en le justifiant.`
        : '',
    ).toBe('');
  });

  it('ne garde pas d’entrée périmée', () => {
    expect(stale(countMutedAlpha(), FROZEN_ALPHA)).toEqual([]);
  });
});

// ---------------------------------------------------------------------------
// 3. `opacity-N` et une encre sur le MÊME élément
// ---------------------------------------------------------------------------

/* Troisième mécanisme de la même dette, trouvé le 2026-08-22 en auditant
 * `research/papers/` : ses trois seuls nœuds de contraste venaient d'un
 * `opacity-60` posé sur un compte de catégorie. `text-surface-muted` plus
 * `opacity-60` donne exactement 2.38:1 sur le papier — le chiffre de
 * `text-surface-muted/60`, que la section 2 interdit déjà. Même défaut, autre
 * écriture : l'opacité est sur l'ÉLÉMENT, pas sur la couleur, donc aucune des
 * deux gardes précédentes ne la voit.
 *
 * Portée volontairement ÉTROITE. Il y a 447 `opacity-N` nus dans `src` et la
 * plupart sont des décors, des voiles et des états d'animation : l'opacité
 * s'applique à tout le sous-arbre et dépend de la couleur héritée, donc leur
 * verdict n'est PAS calculable statiquement. Ne sont retenus que les cas où
 * l'encre est nommée sur le même élément — là, l'arithmétique est certaine.
 *
 * Le découpage par littéral n'est pas cosmétique. Une première version
 * appariait par LIGNE et signalait `AdminCurationPage:227` :
 *   `${sel ? 'text-surface-muted' : 'opacity-30'}`
 * où l'opacité vit dans la branche que l'encre ne couvre pas. Séparer les
 * chaînes supprime ce faux positif par construction, plutôt qu'en l'exemptant. */
const INK_CLASS = /\btext-surface-(muted|text)\b/;
const BARE_OPACITY = /(?:^|[^A-Za-z0-9:_/-])opacity-(\d+)\b/;

describe('`opacity-N` posée sur un élément qui nomme son encre', () => {
  it('ne descend jamais sous 4.5:1 sur les quatre surfaces déclarées', () => {
    const editions = {
      matin: readTokens(':root'),
      nuit: readTokens("[data-bs-theme='dark']"),
    };

    const offenders: string[] = [];
    for (const file of sources()) {
      if (!/\.tsx$/.test(file)) continue;
      readFileSync(join(SRC, file), 'utf8')
        .split('\n')
        .forEach((line, i) => {
          line.split(/['"`]/).forEach((chunk, ci) => {
            if (ci % 2 === 0) return; // hors chaîne : ce n'est pas une liste de classes
            // Un état d'animation ou de survol n'est pas l'état stable de la
            // page : `opacity-0 ... group-hover:opacity-100` révèle, il ne ternit pas.
            if (/transition|animate-|group-hover/.test(chunk)) return;
            const ink = chunk.match(INK_CLASS);
            const op = chunk.match(BARE_OPACITY);
            if (!ink || !op) return;
            const alpha = Number(op[1]);
            if (alpha === 0 || alpha === 100) return;

            const token = ink[1] === 'muted' ? 'muted' : 'text';
            let worst = { label: '', value: Infinity };
            for (const [edition, tokens] of Object.entries(editions)) {
              for (const surface of ['bg', 'card'] as const) {
                const value = contrast(
                  over(tokens[token], tokens[surface], alpha / 100),
                  tokens[surface],
                );
                if (value < worst.value) worst = { label: `${edition}/${surface}`, value };
              }
            }
            if (worst.value < 4.5) {
              offenders.push(
                `${file}:${i + 1} — text-surface-${ink[1]} + opacity-${alpha} = ` +
                  `${worst.value.toFixed(2)}:1 sur ${worst.label}`,
              );
            }
          });
        });
    }

    expect(
      offenders.length
        ? `${offenders.join('\n')}\n\n` +
            `L'opacité sur l'élément ternit l'encre exactement comme un suffixe\n` +
            `alpha sur la couleur. Retirer l'\`opacity-N\` : la hiérarchie se dit\n` +
            `en taille, graisse ou casse. Si le rôle est décoratif, poser\n` +
            `\`aria-hidden\` — WCAG 1.4.3 exempte le texte purement décoratif.`
        : '',
    ).toBe('');
  });
});
