import { readFileSync, readdirSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { describe, it, expect } from 'vitest';

// Le frontend est en `"type": "module"` : `__dirname` n'existe pas ici.
const SRC = join(dirname(fileURLToPath(import.meta.url)), '..');

/** Parcours maison, en chemins POSIX. Volontairement sans dépendance : les
 *  globbers présents dans node_modules ne sont que des dépendances
 *  TRANSITIVES de Vite et peuvent disparaître à une montée de version. */
function walk(dir: string, prefix = ''): string[] {
  const out: string[] = [];
  for (const entry of readdirSync(dir, { withFileTypes: true })) {
    const rel = prefix ? `${prefix}/${entry.name}` : entry.name;
    if (entry.isDirectory()) out.push(...walk(join(dir, entry.name), rel));
    else if (/\.(ts|tsx|css)$/.test(entry.name)) out.push(rel);
  }
  return out;
}

/** Les sept couleurs de l'édition de nuit, dans leurs DEUX notations. Le TODO
 *  d'origine ne comptait que les hex et a manqué 18 sites en rgba() décimal. */
const NIGHT_INKS: Array<{ name: string; re: RegExp }> = [
  { name: '#FDB913 (or)', re: /#fdb913\b|rgba?\(\s*253\s*,\s*185\s*,\s*19\b/gi },
  { name: '#8F94A5 (graphite)', re: /#8f94a5\b|rgba?\(\s*143\s*,\s*148\s*,\s*165\b/gi },
  { name: '#F4F1E8 (papier)', re: /#f4f1e8\b|rgba?\(\s*244\s*,\s*241\s*,\s*232\b/gi },
  { name: '#0F1016 (panneau)', re: /#0f1016\b|rgba?\(\s*15\s*,\s*16\s*,\s*22\b/gi },
  { name: '#0B0C10 (encre)', re: /#0b0c10\b|rgba?\(\s*11\s*,\s*12\s*,\s*16\b/gi },
  // shu et kon sont des encres INVARIANTES (tailwind.config.js) : elles restent
  // légitimes en fond plein et en marque, mais jamais en texte. On les surveille
  // quand même pour que toute nouvelle occurrence soit un choix conscient.
  { name: '#E8442B (shu)', re: /#e8442b\b|rgba?\(\s*232\s*,\s*68\s*,\s*43\b/gi },
  { name: '#5D7FD3 (kon)', re: /#5d7fd3\b|rgba?\(\s*93\s*,\s*127\s*,\s*211\b/gi },
];

/** Fichiers autorisés à contenir ces valeurs, avec la raison. */
const ALLOWED = new Set([
  'index.css', // la définition des tokens
  'hooks/useThemeInk.ts', // la table de repli
  // vérifie la table de repli ci-dessus valeur par valeur (ex. `a('text',
  // 0.08)` -> `'rgba(244, 241, 232, 0.08)'`) : même source unique que le hook.
  'hooks/__tests__/useThemeInk.test.ts',
  // liste les mêmes sept encres pour les EXCLURE de son propre relevé : c'est
  // ce garde-ci qui les possède, l'autre compte tout le reste (2026-08-21).
  '__tests__/colorDebt.guard.test.ts',
]);

/** Occurrences tolérées ailleurs, gelées à leur compte actuel : ce sont soit
 *  des encres invariantes utilisées à bon escient, soit des classes Tailwind
 *  arbitraires `-[#hex]` qui relèvent du chantier voisin. Le compte est FIGÉ —
 *  toute nouvelle occurrence fait échouer ce test. Baisser un chiffre quand on
 *  en supprime ; ne jamais l'augmenter. */
const FROZEN: Record<string, number> = {
  // --- Raison (a) : encres invariantes shu (#E8442B) / kon (#5D7FD3) posées en
  // fond, bordure ou lueur décorative (jamais en texte) — elles clairent le
  // seuil non-texte de 3:1 sur le papier (3.19 / 3.10) et sont correctes en
  // littéral. Quatre de ces fichiers mélangent aussi des classes Tailwind
  // arbitraires `-[#hex]` (raison b) : leur compte inclut donc les deux.
  'pages/games/ClassicGamePage.tsx': 6, // 5 classes arbitraires + 1 lueur shu
  'pages/games/components/VsBattleResult.tsx': 3, // 2 classes arbitraires + 1 lueur shu
  'pages/games/VsBattlePage.tsx': 7, // 6 classes arbitraires + 1 lueur shu
  'pages/labs/CognitionHubPage.tsx': 1, // lueur kon
  'pages/labs/components/ToTSidebarPanel.tsx': 1, // légende : shu littéral commenté
  'pages/labs/LabHubPage.tsx': 4, // disque d'accrétion (shu + kon) + 2 lueurs shu
  'pages/labs/TreeOfThoughtsPage.tsx': 1, // couleur de nœud « final » : shu littéral
  'pages/media/components/CharacterGraph.tsx': 1, // anneau canvas : shu littéral

  // --- Raison (b) : classes Tailwind arbitraires `-[#hex]` dans des chaînes
  // `className`, boutons / spinners / dégradés de marque. Elles relèvent du
  // chantier voisin de migration des classes arbitraires vers les tokens
  // (`bg-warning-ink` etc.), pas de celui-ci.
  //
  // Cette liste a décrit trois sites comme des marques alors que ce sont des
  // TEXTES. Une mesure, le 2026-08-09, a départagé les cas — et le critère
  // n'est pas le rôle du texte, c'est LA SURFACE SUR LAQUELLE IL REPOSE :
  //
  //  - `OrphanedSourcesBanner` (×2) vit dans `MangaLibraryPage`, tokenisée
  //    (`bg-surface-bg`). En édition du matin, l'or y mesurait 1.31:1 sur le
  //    panneau teinté — et le `text-white/50` voisin, 1.16:1. Converti.
  //  - `MigrationDialog` et `MigrationCandidateList` vivent dans `Modal`, dont
  //    le fond est `bg-navy-900/95 dark:bg-[#0a0a14]` : SOMBRE DANS LES DEUX
  //    ÉDITIONS. Au moment de cette mesure, `Modal` n'avait pas encore
  //    `data-bs-theme="dark"` — le fond était sombre par construction, mais
  //    rien ne le déclarait. L'or y mesure 9.85:1 et le blanc 8.83:1 — ces
  //    littéraux sont CORRECTS. Les tokeniser les ferait tomber à 2.49 et
  //    1.05 : la conversion serait la régression.
  //
  // D'où la règle pour qui reprendra ce chantier : mesurer sur la surface
  // réelle avant de convertir. Une classe identique est juste ici et fausse
  // trois lignes plus loin, selon le conteneur qui la porte.
  //
  // Mise à jour — chantier « surfaces sombres » (2026-08-09, tâche 1) :
  // `Modal.tsx` porte maintenant `data-bs-theme="dark"` (voir
  // `components/ui/Modal.tsx:147`, garde-fou `darkSurfaces.guard.test.ts`).
  // Les deux entrées ci-dessous ne sont donc plus des littéraux tolérés en
  // attendant que quelqu'un les reprenne : ils sont posés sur une surface
  // sombre DÉCLARÉE, au même titre que les encres invariantes shu/kon de la
  // raison (a) — le chantier voisin de migration des classes arbitraires
  // peut les convertir en confiance (`rgb(var(--color-*))` sans suffixe
  // alpha concaténé), mais leur littéral actuel n'est pas un défaut à
  // corriger en urgence, seulement une classe `-[#hex]` sur un fond qui,
  // lui, est désormais correct par construction plutôt que par coïncidence.
  'components/forge/CyberButton.tsx': 2,
  'components/forge/ForgeReactorPanel.tsx': 2,
  'components/forge/ForgeResultDisplay.tsx': 7,
  'components/layout/Footer.tsx': 4,
  'components/layout/SidebarDrawer.tsx': 4,
  'components/Navbar.tsx': 5,
  'components/shared/PersonalizationPanel.tsx': 3,
  'features/home/components/WorldBossBanner.tsx': 3, // 2 classes arbitraires + 1 lueur shu
  'features/manga-reader/components/ChapterBookmarkButton.tsx': 1,
  'features/manga-reader/components/ChapterReadBadge.tsx': 1,
  'features/manga-reader/offline/QueueBadge.tsx': 1,
  // Les deux suivants rendent DANS `Modal`, DÉCLARÉE `data-bs-theme="dark"`
  // depuis le chantier « surfaces sombres » : leurs littéraux sont
  // légitimement scopés à cette surface, pas différés (voir la note
  // ci-dessus).
  'features/media/library/MigrationCandidateList.tsx': 3,
  'features/media/library/MigrationDialog.tsx': 1,
  // Le point sélectionné de la bande de corpus, en classe SVG arbitraire
  // (`fill-[#E8442B]`). Déplacé le 2026-08-10 de `ResearchPapersPage` vers ce
  // composant : le compte n'a pas changé, son fichier si — et c'est ce garde
  // qui l'a signalé, l'extraction n'ayant rien touché d'autre.
  'features/research/components/CorpusStrip.tsx': 1,
  'pages/auth/AccountSettingsPage.tsx': 1,
  'pages/auth/AIUsagePage.tsx': 3,
  'pages/auth/LoginPage.tsx': 2,
  'pages/auth/RegisterPage.tsx': 1,
  'pages/explore/components/ExploreToolbar.tsx': 1,
  'pages/explore/components/FeedRow.tsx': 2,
  'pages/explore/components/HeroBanner.tsx': 3,
  'pages/explore/components/MediaCard.tsx': 4,
  'pages/explore/ExplorePage.tsx': 3,
  'pages/explore/tachidesk/components/CatalogToolbar.tsx': 1,
  'pages/explore/tachidesk/components/ExtensionRow.tsx': 3,
  'pages/explore/tachidesk/components/MangaDetailModal.tsx': 9,
  'pages/explore/tachidesk/components/MangaGrid.tsx': 1,
  'pages/explore/tachidesk/filters/FilterControl.tsx': 5,
  'pages/explore/tachidesk/filters/SourceFiltersModal.tsx': 2,
  'pages/games/AkinetixLobbyPage.tsx': 4,
  'pages/games/AkinetixPage.tsx': 6,
  'pages/games/AkinetixRLPage.tsx': 4,
  'pages/games/AniminatorPage.tsx': 2,
  'pages/games/BlindtestLobbyPage.tsx': 4,
  'pages/games/BlindtestPage.tsx': 6,
  'pages/games/ClassicLobbyPage.tsx': 2,
  'pages/games/components/BlindtestPlayer.tsx': 3,
  'pages/games/components/ClassicGuessTrail.tsx': 2,
  'pages/games/components/ClassicHintConfigSection.tsx': 6,
  'pages/games/components/ClassicHintsPanel.tsx': 3,
  'pages/games/components/ClassicUniverseSelector.tsx': 1,
  'pages/games/components/CovertestAttemptsLog.tsx': 1,
  'pages/games/components/CovertestGuessInput.tsx': 1,
  'pages/games/components/CovertestSessionSummary.tsx': 1,
  'pages/games/components/VsRosterPicker.tsx': 3,
  'pages/games/CovertestLobbyPage.tsx': 5,
  'pages/games/CovertestPage.tsx': 4,
  'pages/games/DuelArenaPage.tsx': 3,
  'pages/games/EmojiPage.tsx': 3,
  'pages/games/ForgePage.tsx': 13,
  'pages/games/QuiEstCePage.tsx': 3,
  'pages/games/TheaterPage.tsx': 1,
  'pages/games/UndercoverEntry.tsx': 4,
  'pages/games/UndercoverRoom.tsx': 4,
  'pages/games/VisionPage.tsx': 1,
  'pages/graph/components/MapPlate.tsx': 4,
  'pages/graph/LoreWorldMapPage.tsx': 8,
  'pages/labs/AudioLabPage.tsx': 1,
  'pages/labs/CinematicReconstructionPage.tsx': 4,
  'pages/labs/components/AudioLabRecordingPanel.tsx': 3,
  'pages/labs/components/AudioLabSynthesisForm.tsx': 2,
  'pages/labs/components/MoePrincipleModal.tsx': 1,
  'pages/labs/components/S2SCastingSidebar.tsx': 4,
  'pages/labs/components/S2SControlPanel.tsx': 1,
  'pages/labs/components/S2STranscriptConsole.tsx': 1,
  'pages/labs/components/SeiyuuIngestFormPanel.tsx': 1,
  'pages/labs/components/SeiyuuProfileCard.tsx': 3,
  'pages/labs/components/SeiyuuResultCard.tsx': 1,
  'pages/labs/components/SeiyuuSearchFiltersPanel.tsx': 2,
  'pages/labs/components/SingularityLabCard.tsx': 3,
  'pages/labs/components/ThemeCombobox.tsx': 1,
  'pages/labs/components/ToTNodeInspectionModal.tsx': 1,
  'pages/labs/DioramaGalleryPage.tsx': 2,
  'pages/labs/LatentSpacePage.tsx': 2,
  'pages/labs/LiquidNeuralNetworkLabPage.tsx': 1,
  'pages/labs/MangaLabPage.tsx': 1,
  'pages/labs/MangaVoicePage.tsx': 3,
  'pages/labs/multiverse-catalog/components/CatalogControls.tsx': 2,
  'pages/labs/multiverse-catalog/components/GenreSidebar.tsx': 2,
  'pages/labs/multiverse-catalog/components/ResultsPagination.tsx': 1,
  'pages/labs/MultiverseStudioPage.tsx': 1,
  'pages/labs/NeuralDiagnosticsPage.tsx': 3,
  'pages/labs/QuantumLabPage.tsx': 2,
  'pages/labs/SingularityCommandCenterPage.tsx': 3,
  'pages/labs/SoundscapeLabPage.tsx': 1,
  'pages/labs/SpatialLabPage.tsx': 3,
  'pages/labs/StrategyLabPage.tsx': 2,
  'pages/labs/SwarmLabPage.tsx': 1,
  'pages/labs/VideoLabPage.tsx': 1,
  'pages/labs/VoiceLabPage.tsx': 2,
  'pages/media/components/DetailHero.tsx': 3,
  'pages/search/components/ExpertNexusPanel.tsx': 1,
  'pages/search/CounterfactualSimulatorPage.tsx': 1,
  'pages/search/UniversalSearchHubPage.tsx': 3,
  'pages/social/AchievementsPage.tsx': 1,
  'pages/social/AIDebateArenaPage.tsx': 1,
  'pages/social/AIFeedbackHistoryPage.tsx': 3,
  'pages/social/ArchetypeNexusPage.tsx': 2,
  'pages/social/ClubDashboard.tsx': 1,
  'pages/social/ClubDiscoveryPage.tsx': 1,
  'pages/social/ClubEventPage.tsx': 2,
  'pages/social/CollectionPage.tsx': 2,
  'pages/social/CommunityFeedPage.tsx': 4,
  'pages/social/components/ModelComparisonCard.tsx': 2,
  'pages/social/components/ProfileAchievementsCard.tsx': 1,
  'pages/social/components/ProfileFusionsCard.tsx': 2,
  'pages/social/components/ProfileHeaderCard.tsx': 6,
  'pages/social/LeaderboardPage.tsx': 5,
  'pages/social/NeuroMemoryPage.tsx': 4,
  'pages/social/NotificationsPage.tsx': 1,
  'pages/social/OfflineSyncPage.tsx': 1,
  'pages/social/OpenDataPage.tsx': 3,
  'pages/social/SocialDashboard.tsx': 1,
  'pages/social/SocialHubPage.tsx': 1,
  'pages/utils/ArchetypeGuidePage.tsx': 1,
  'pages/utils/CustomConfigPage.tsx': 3,
  'pages/utils/DailyChallengePage.tsx': 1,
};

function scan() {
  const counts: Record<string, number> = {};
  for (const key of walk(SRC)) {
    if (ALLOWED.has(key)) continue;
    // Aucun garde ne surveille la documentation d'un autre. Ce fichier
    // s'excluait déjà lui-même, pour la raison qui vaut pour tous : un garde
    // CITE les motifs qu'il interdit. `colorDebt.guard` écrit la paire
    // `text-[#d97706] dark:text-[#fdb913]` afin d'expliquer la forme qu'il
    // traque — c'est l'exposé du défaut, pas le défaut. Aucun de ces fichiers
    // ne rend d'interface : un hex y est inerte.
    if (key.includes('__tests__/') && key.includes('.guard.')) continue;
    const text = readFileSync(join(SRC, key), 'utf8');
    let n = 0;
    // `lastIndex` persiste sur une regex /g réutilisée : on repart de zéro,
    // sinon un fichier sur deux serait scanné à partir du mauvais décalage.
    for (const { re } of NIGHT_INKS) {
      re.lastIndex = 0;
      n += (text.match(re) ?? []).length;
    }
    if (n > 0) counts[key] = n;
  }
  return counts;
}

describe('couleurs de l’édition de nuit', () => {
  it('n’apparaît dans aucun fichier hors liste blanche et compte figé', () => {
    const found = scan();
    const offenders: string[] = [];

    for (const [file, n] of Object.entries(found)) {
      const allowed = FROZEN[file] ?? 0;
      if (n > allowed) {
        offenders.push(
          `${file} : ${n} occurrence(s), ${allowed} tolérée(s).\n` +
            `  Une couleur de nuit codée en dur ne suit pas le thème et casse\n` +
            `  l'édition du matin. Utiliser une classe Tailwind tokenisée, ou\n` +
            `  rgb(var(--color-X)) en CSS, ou le hook useThemeInk pour un canvas,\n` +
            `  Plotly, Recharts ou une animation framer-motion.\n` +
            `  Voir docs/plans/2026-08-08-hex-hors-tailwind-design.md`,
        );
      }
    }

    expect(offenders.join('\n\n')).toBe('');
  });

  it('le compte figé ne contient pas d’entrée périmée', () => {
    // Si un fichier est nettoyé mais reste listé, l'entrée doit disparaître,
    // sinon le garde-fou se relâche en silence.
    const found = scan();
    const stale = Object.keys(FROZEN).filter((f) => (found[f] ?? 0) < FROZEN[f]);
    expect(stale).toEqual([]);
  });

  it('personne ne colle un suffixe alpha hexadécimal sur une couleur', () => {
    // `${ink}66` était valide tant que `ink` était un hex. Avec un token
    // `rgb(var(--x))`, cela produit `rgb(var(--x))66` — du CSS invalide que le
    // navigateur jette EN SILENCE : la bordure disparaît et aucun test ne le
    // voit. Ce chantier a trouvé trois sites de cette forme, dont un introduit
    // par sa propre conversion. La syntaxe correcte est la barre oblique :
    // `rgb(var(--x) / 0.4)`, que les triplets séparés par espaces permettent.
    const CONCAT = /\$\{[A-Za-z_][A-Za-z0-9_.]*\}[0-9a-fA-F]{2}\b/g;
    const offenders: string[] = [];

    for (const key of walk(SRC)) {
      if (key.includes('__tests__/') && key.includes('.guard.')) continue;
      const text = readFileSync(join(SRC, key), 'utf8');
      text.split('\n').forEach((line, i) => {
        CONCAT.lastIndex = 0;
        if (CONCAT.test(line)) offenders.push(`${key}:${i + 1} — ${line.trim()}`);
      });
    }

    expect(offenders.join('\n')).toBe('');
  });
});
