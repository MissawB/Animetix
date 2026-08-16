import { readFileSync, readdirSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { describe, it, expect } from 'vitest';

// Le frontend est en `"type": "module"` : `__dirname` n'existe pas ici.
const SRC = join(dirname(fileURLToPath(import.meta.url)), '..');

/** Parcours maison, en chemins POSIX — même forme que `nightInks.guard`, et
 *  pour la même raison : les globbers de `node_modules` ne sont que des
 *  dépendances TRANSITIVES de Vite et peuvent disparaître à une montée. */
function walk(dir: string, prefix = ''): string[] {
  const out: string[] = [];
  for (const entry of readdirSync(dir, { withFileTypes: true })) {
    const rel = prefix ? `${prefix}/${entry.name}` : entry.name;
    if (entry.isDirectory()) out.push(...walk(join(dir, entry.name), rel));
    else if (/\.(ts|tsx|css)$/.test(entry.name)) out.push(rel);
  }
  return out;
}

/** Toute classe Tailwind arbitraire `-[#hex]`, quelle que soit la COULEUR.
 *
 *  C'est là qu'il diffère de `nightInks.guard`, et c'est la raison d'être de ce
 *  fichier. Le garde voisin surveille SEPT valeurs nommées, dans leurs deux
 *  notations (hex et `rgba()`), y compris hors classe Tailwind. Il les tient :
 *  314 occurrences le 2026-08-09, 314 le 2026-08-16, au chiffre près.
 *
 *  Mais le TODO en concluait que « leur nombre ne peut plus croître », et c'est
 *  faux de la DETTE. Un compte figé sur sept valeurs ne dit rien de la
 *  huitième. Mesuré sur ces deux mêmes dates, le total des classes arbitraires
 *  est passé de 436 à 492 : +56 en une semaine, dont la TOTALITÉ en
 *  `features/research/`, sous la forme d'une paire clair/sombre écrite à la
 *  main — `text-[#6B7280] dark:text-[#767C8C]` — posée 51 fois. `#767C8C` est
 *  un voisin immédiat du graphite gelé `#8F94A5` : assez proche pour se lire
 *  comme le même gris, assez différent pour être invisible au garde voisin.
 *
 *  La dette n'avait donc pas cessé de croître, elle avait changé de couleur.
 *  D'où ce garde-ci : il ne connaît aucune valeur, seulement la FORME.
 *
 *  Ce que la conversion de cette paire a corrigé au passage n'était pas
 *  cosmétique : sur `bg-surface-bg`, `#6B7280` mesurait 3.89:1 en édition
 *  claire — sous le plancher AA de 4.5:1 — et portait du texte de 10 à 11 px.
 *  `text-surface-muted` y mesure 5.05:1, et 6.47:1 en édition de nuit contre
 *  4.68:1 auparavant. La conversion améliore les quatre combinaisons. */
const ARBITRARY_HEX = /-\[#[0-9a-fA-F]{3,8}\]/g;

/** Compte FIGÉ par fichier, même contrat que `nightInks.guard` : toute nouvelle
 *  occurrence échoue, et une entrée qui ne correspond plus à la réalité échoue
 *  aussi (test « périmé » ci-dessous) — un garde qui se relâche en silence ne
 *  garde rien. Baisser un chiffre quand on en supprime ; ne jamais l'augmenter.
 *
 *  Un fichier ABSENT de cette table vaut zéro : introduire une classe
 *  arbitraire dans un fichier neuf échoue sans qu'il faille l'y inscrire.
 *
 *  Table produite par mesure, jamais à la main. */
const FROZEN: Record<string, number> = {
  'components/Layout.tsx': 1,
  'components/Navbar.tsx': 6,
  'components/forge/CyberButton.tsx': 2,
  'components/forge/ForgeReactorPanel.tsx': 2,
  'components/forge/ForgeResultDisplay.tsx': 7,
  'components/layout/Footer.tsx': 4,
  'components/layout/SettingsDrawer.tsx': 1,
  'components/layout/SidebarDrawer.tsx': 4,
  'components/shared/PersonalizationPanel.tsx': 3,
  'components/ui/Modal.tsx': 1,
  'components/ui/__tests__/Modal.test.tsx': 1,
  'components/video/Inspector.tsx': 2,
  'features/billing/components/GameLayout.tsx': 1,
  'features/home/components/CreativeForge.tsx': 2,
  'features/home/components/HeroSection.tsx': 1,
  'features/home/components/MultiplayerModes.tsx': 1,
  'features/home/components/WorldBossBanner.tsx': 2,
  'features/manga-reader/components/ChapterBookmarkButton.tsx': 1,
  'features/manga-reader/components/ChapterList.tsx': 2,
  'features/manga-reader/components/ChapterReadBadge.tsx': 1,
  'features/manga-reader/components/MangaReader.tsx': 2,
  'features/manga-reader/offline/QueueBadge.tsx': 1,
  'features/media/library/LibraryBackupPanel.tsx': 1,
  'features/media/library/MigrationCandidateList.tsx': 3,
  'features/media/library/MigrationDialog.tsx': 1,
  'features/research/components/CorpusStrip.tsx': 1,
  'index.css': 4,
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
  'pages/auth/AIUsagePage.tsx': 3,
  'pages/auth/AccountSettingsPage.tsx': 1,
  'pages/auth/LoginPage.tsx': 4,
  'pages/auth/RegisterPage.tsx': 3,
  'pages/billing/PricingPage.tsx': 6,
  'pages/companion/CompanionChatPage.tsx': 1,
  'pages/explore/ExplorePage.tsx': 3,
  'pages/explore/SeichijunreiMapPage.tsx': 1,
  'pages/explore/components/ExploreToolbar.tsx': 1,
  'pages/explore/components/FeedRow.tsx': 2,
  'pages/explore/components/HeroBanner.tsx': 3,
  'pages/explore/components/MediaCard.tsx': 4,
  'pages/explore/tachidesk/components/CatalogToolbar.tsx': 1,
  'pages/explore/tachidesk/components/ExtensionRow.tsx': 3,
  'pages/explore/tachidesk/components/MangaDetailDrawer.tsx': 3,
  'pages/explore/tachidesk/components/MangaDetailModal.tsx': 9,
  'pages/explore/tachidesk/components/MangaGrid.tsx': 1,
  'pages/explore/tachidesk/filters/FilterControl.tsx': 5,
  'pages/explore/tachidesk/filters/SourceFiltersModal.tsx': 2,
  'pages/games/AkinetixLobbyPage.tsx': 4,
  'pages/games/AkinetixPage.tsx': 11,
  'pages/games/AkinetixRLPage.tsx': 6,
  'pages/games/AniminatorPage.tsx': 4,
  'pages/games/BlindtestLobbyPage.tsx': 4,
  'pages/games/BlindtestPage.tsx': 6,
  'pages/games/ClassicGamePage.tsx': 5,
  'pages/games/ClassicLobbyPage.tsx': 2,
  'pages/games/CodeMangaRoom.tsx': 2,
  'pages/games/CovertestLobbyPage.tsx': 5,
  'pages/games/CovertestPage.tsx': 4,
  'pages/games/DuelArenaPage.tsx': 3,
  'pages/games/EmojiPage.tsx': 3,
  'pages/games/ForgePage.tsx': 13,
  'pages/games/QuiEstCePage.tsx': 3,
  'pages/games/QuizWhoDuelArenaPage.tsx': 2,
  'pages/games/TheaterPage.tsx': 2,
  'pages/games/UndercoverEntry.tsx': 5,
  'pages/games/UndercoverRoom.tsx': 4,
  'pages/games/VisionPage.tsx': 1,
  'pages/games/VsBattlePage.tsx': 6,
  'pages/games/components/BlindtestPlayer.tsx': 3,
  'pages/games/components/ClassicGuessTrail.tsx': 2,
  'pages/games/components/ClassicHintConfigSection.tsx': 6,
  'pages/games/components/ClassicHintsPanel.tsx': 4,
  'pages/games/components/ClassicUniverseSelector.tsx': 1,
  'pages/games/components/CovertestAttemptsLog.tsx': 1,
  'pages/games/components/CovertestGuessInput.tsx': 1,
  'pages/games/components/CovertestSessionSummary.tsx': 1,
  'pages/games/components/VsBattleResult.tsx': 2,
  'pages/games/components/VsRosterPicker.tsx': 3,
  'pages/graph/LoreWorldMapPage.tsx': 8,
  'pages/graph/components/MapPlate.tsx': 4,
  'pages/labs/AudioLabPage.tsx': 1,
  'pages/labs/CinematicReconstructionPage.tsx': 4,
  'pages/labs/CognitionHubPage.tsx': 4,
  'pages/labs/DioramaGalleryPage.tsx': 2,
  'pages/labs/LatentSpacePage.tsx': 2,
  'pages/labs/LiquidNeuralNetworkLabPage.tsx': 1,
  'pages/labs/MangaLabPage.tsx': 1,
  'pages/labs/MangaVoicePage.tsx': 3,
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
  'pages/labs/components/AudioLabRecordingPanel.tsx': 3,
  'pages/labs/components/AudioLabSynthesisForm.tsx': 3,
  'pages/labs/components/MoePrincipleModal.tsx': 1,
  'pages/labs/components/S2SCastingSidebar.tsx': 4,
  'pages/labs/components/S2SControlPanel.tsx': 1,
  'pages/labs/components/S2STranscriptConsole.tsx': 1,
  'pages/labs/components/SeiyuuIngestFormPanel.tsx': 1,
  'pages/labs/components/SeiyuuProfileCard.tsx': 3,
  'pages/labs/components/SeiyuuResultCard.tsx': 1,
  'pages/labs/components/SeiyuuSearchFiltersPanel.tsx': 2,
  'pages/labs/components/SingularityLabCard.tsx': 4,
  'pages/labs/components/ThemeCombobox.tsx': 1,
  'pages/labs/components/ToTNodeInspectionModal.tsx': 1,
  'pages/labs/multiverse-catalog/components/CatalogControls.tsx': 2,
  'pages/labs/multiverse-catalog/components/GenreSidebar.tsx': 2,
  'pages/labs/multiverse-catalog/components/ResultsPagination.tsx': 1,
  'pages/media/components/DetailHero.tsx': 4,
  'pages/search/CounterfactualSimulatorPage.tsx': 1,
  'pages/search/ExpertNexusPage.tsx': 1,
  'pages/search/UniversalSearchHubPage.tsx': 3,
  'pages/search/components/ExpertNexusPanel.tsx': 3,
  'pages/social/AIDebateArenaPage.tsx': 1,
  'pages/social/AIFeedbackHistoryPage.tsx': 3,
  'pages/social/AchievementsPage.tsx': 1,
  'pages/social/ArchetypeNexusPage.tsx': 2,
  'pages/social/ClubDashboard.tsx': 1,
  'pages/social/ClubDiscoveryPage.tsx': 2,
  'pages/social/ClubEventPage.tsx': 4,
  'pages/social/CollectionPage.tsx': 3,
  'pages/social/CommunityFeedPage.tsx': 4,
  'pages/social/FriendsPage.tsx': 1,
  'pages/social/LeaderboardPage.tsx': 5,
  'pages/social/NeuroMemoryPage.tsx': 4,
  'pages/social/NotificationsPage.tsx': 1,
  'pages/social/OfflineSyncPage.tsx': 1,
  'pages/social/OpenDataPage.tsx': 4,
  'pages/social/SocialDashboard.tsx': 1,
  'pages/social/SocialHubPage.tsx': 1,
  'pages/social/TransparencyPage.tsx': 1,
  'pages/social/components/ModelComparisonCard.tsx': 2,
  'pages/social/components/ProfileAchievementsCard.tsx': 1,
  'pages/social/components/ProfileFusionsCard.tsx': 2,
  'pages/social/components/ProfileHeaderCard.tsx': 6,
  'pages/utils/ArchetypeGuidePage.tsx': 1,
  'pages/utils/CustomConfigPage.tsx': 3,
  'pages/utils/DailyChallengePage.tsx': 1,
};

function scan() {
  const counts: Record<string, number> = {};
  for (const key of walk(SRC)) {
    // Les gardes ne se surveillent pas eux-memes : leur documentation cite les
    // motifs qu'ils interdisent. `nightInks.guard` s'exclut de la meme facon.
    if (key.includes('__tests__/') && key.includes('.guard.')) continue;
    const text = readFileSync(join(SRC, key), 'utf8');
    // `lastIndex` persiste sur une regex /g reutilisee : on repart de zero.
    ARBITRARY_HEX.lastIndex = 0;
    const n = (text.match(ARBITRARY_HEX) ?? []).length;
    if (n > 0) counts[key] = n;
  }
  return counts;
}

describe('classes Tailwind arbitraires -[#hex]', () => {
  it('n_apparaissent pas au-dela du compte fige', () => {
    const found = scan();
    const offenders: string[] = [];

    for (const [file, n] of Object.entries(found)) {
      const allowed = FROZEN[file] ?? 0;
      if (n > allowed) {
        offenders.push(
          `${file} : ${n} classe(s) arbitraire(s), ${allowed} toleree(s).\n` +
            `  Une couleur codee en dur dans un className ne suit pas le theme.\n` +
            `  Utiliser un token (text-surface-muted, bg-surface-card...).\n` +
            `  Mesurer le contraste SUR LA SURFACE REELLE avant de convertir :\n` +
            `  une meme classe est juste sur un fond et fausse sur un autre.\n` +
            `  Voir TODO.md, item « classes Tailwind arbitraires ».`,
        );
      }
    }

    expect(offenders.join('\n\n')).toBe('');
  });

  it('le compte fige ne contient pas d_entree perimee', () => {
    // Un fichier nettoye mais toujours liste relacherait le garde en silence.
    const found = scan();
    const stale = Object.keys(FROZEN).filter((f) => (found[f] ?? 0) < FROZEN[f]);
    expect(stale).toEqual([]);
  });
});
