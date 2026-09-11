import React, { useCallback, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { AnimatedPage } from '../../components/ui/AnimatedPage';
import { useTachideskExplorer } from './tachidesk/hooks/useTachideskExplorer';
import { ExplorerHeader } from './tachidesk/components/ExplorerHeader';
import { ErrorPanel } from './tachidesk/components/ErrorPanel';
import { SuwayomiWakeNotice } from './tachidesk/components/SuwayomiWakeNotice';
import { SuwayomiWakePanel } from './tachidesk/components/SuwayomiWakePanel';
import { suwayomiWakeState, isTerminalWakeState } from './tachidesk/hooks/suwayomiWake';
import { useSuwayomiWakeRetry } from './tachidesk/hooks/useSuwayomiWakeRetry';
import { exploreService } from '../../features/explore/services/exploreService';
import { useAuthStore } from '../../store/authStore';
import { CatalogToolbar } from './tachidesk/components/CatalogToolbar';
import { MangaGrid } from './tachidesk/components/MangaGrid';
import { CatalogPagination } from './tachidesk/components/CatalogPagination';
import { MangaDetailModal } from './tachidesk/components/MangaDetailModal';
import { ExtensionsTab } from './tachidesk/components/ExtensionsTab';
import { SourceFiltersModal } from './tachidesk/filters/SourceFiltersModal';
import { useGlobalSearch } from './tachidesk/globalSearch/useGlobalSearch';
import { GlobalSearchResults } from './tachidesk/globalSearch/GlobalSearchResults';
import { isSearchSubmitBlocked } from './tachidesk/globalSearch/searchSubmitGuard';

const TachideskExplorerPage: React.FC = () => {
  const {
    activeTab,
    setActiveTab,
    sources,
    selectedSource,
    setSelectedSource,
    searchQuery,
    setSearchQuery,
    mangas,
    page,
    hasNextPage,
    lastPage,
    goToPage,
    seekLetter,
    isFiltersOpen,
    setIsFiltersOpen,
    filterSelection,
    activeFilterCount,
    showAlphabet,
    filtersUnavailable,
    onFiltersApplied,
    selectedManga,
    setSelectedManga,
    mangaDetails,
    chapters,
    extensions,
    extensionSearchQuery,
    setExtensionSearchQuery,
    actionProgress,
    loadingSources,
    loadingMangas,
    loadingDetails,
    loadingExtensions,
    importingChapter,
    error,
    wakeError,
    setError,
    importStatus,
    fetchSources,
    fetchExtensions,
    handleSearch,
    selectManga,
    handleReadChapter,
    handleExtensionAction,
    getProxiedImageUrl,
    filteredExtensions,
    updateExtensions,
    installedExtensions,
    availableExtensions,
    isFavorited,
    favoriteStatus,
    togglingFavorite,
    toggleFavorite,
    updateFavoriteStatus,
    progressByChapter,
    progressSummary,
    onToggleChapterRead,
    progressMediaId,
    mangaSource,
  } = useTachideskExplorer();

  const { i18n } = useTranslation();
  // Bascule mono-source / multi-source (Task 4) : `sections` porte les
  // résultats de l'éventail, un par extension distincte.
  const [globalSearch, setGlobalSearch] = useState(false);
  const {
    sections,
    run: runGlobalSearch,
    reset: resetGlobalSearch,
  } = useGlobalSearch(sources, i18n.language);

  // `e` reste optionnel : le bouton « Scanner » de CatalogToolbar appelle
  // `onSubmit()` sans argument, le <form> lui passe l'événement natif. Sans ce
  // `preventDefault`, valider au clavier (Entrée) rechargerait la page au lieu
  // de lancer la recherche — un piège qu'aurait laissé un simple relais vers
  // `runGlobalSearch`/`handleSearch` sans porter l'événement.
  //
  // Le <form> reste actif même quand CatalogToolbar désactive le bouton
  // « Scanner » sur `loadingMangas` : en mono-source, Entrée doit pourtant
  // PASSER — c'était déjà le comportement d'avant la branche, et le garder
  // est la seule chose qui distingue encore `isSearchSubmitBlocked` (ce
  // hook) de `isSearchButtonDisabled` (CatalogToolbar). Les deux partagent
  // en revanche la règle multi-source : d'où le prédicat commun plutôt
  // qu'une seconde copie de CETTE règle-là.
  const submitBlocked = isSearchSubmitBlocked({
    globalSearch,
    loadingSources,
    sourceCount: sources.length,
    loadingMangas,
  });
  const handleSubmit = useCallback(
    (e?: React.FormEvent) => {
      if (e) e.preventDefault();
      if (submitBlocked) return;
      if (globalSearch) runGlobalSearch(searchQuery);
      else void handleSearch(e);
    },
    [globalSearch, runGlobalSearch, searchQuery, handleSearch, submitBlocked],
  );

  // Basculer l'interrupteur périme les résultats des DEUX modes : la grille
  // mono affiche encore le catalogue chargé au montage (jamais « naruto »), et
  // les sections multi-source gardent la requête précédente — sans le moindre
  // état de chargement pour le signaler, donc rien ne distingue ces écrans
  // d'une réponse fraîche. On vide l'éventail dans les deux sens, et on relance
  // la recherche mono-source en revenant vers elle : l'utilisateur voit alors
  // soit ce qu'il a demandé, soit l'invite à lancer une recherche.
  //
  // `handleSeeAll` ne passe PAS par ici : il a déjà sa propre relance ciblée
  // (et changer de source y suffit), doubler la requête serait une régression.
  const handleToggleGlobalSearch = useCallback(
    (next: boolean) => {
      setGlobalSearch(next);
      resetGlobalSearch();
      if (!next) void handleSearch();
    },
    [resetGlobalSearch, handleSearch],
  );

  // Repasser en mono-source sur la source choisie, requête conservée : c'est là
  // que pagination et filtres redeviennent disponibles. Ne PAS remettre
  // `searchQuery` à zéro ici : c'est ce qui permet à l'utilisateur de retomber
  // sur son texte de recherche au lieu de le retaper.
  //
  // Le seul déclencheur de refetch mono-source est l'effet interne de
  // useTachideskExplorer, qui ne dépend que de `selectedSource` (entre autres).
  // Si la source cliquée est déjà la source sélectionnée (cas courant : la
  // première source chargée est aussi souvent celle qui répond), `setSelectedSource`
  // ne change rien et cet effet ne se redéclenche jamais — la grille resterait
  // sur l'ancien catalogue non filtré. On relance alors `handleSearch` nous-
  // mêmes, UNIQUEMENT dans ce cas : si la source change, l'effet interne s'en
  // charge déjà, et appeler `handleSearch` ici aussi doublerait la requête.
  const handleSeeAll = useCallback(
    (sourceId: string) => {
      setGlobalSearch(false);
      if (sourceId === selectedSource) handleSearch();
      else setSelectedSource(sourceId);
    },
    [selectedSource, setSelectedSource, handleSearch],
  );

  const handleSelectCatalogTab = useCallback(() => {
    setActiveTab('catalog');
  }, [setActiveTab]);

  const handleSelectExtensionsTab = useCallback(() => {
    setSelectedManga(null); // Close detail drawer
    setActiveTab('extensions');
  }, [setSelectedManga, setActiveTab]);

  const handleRefresh = useCallback(() => {
    if (activeTab === 'catalog') {
      void fetchSources();
    } else {
      void fetchExtensions();
    }
  }, [activeTab, fetchSources, fetchExtensions]);

  const handleDismissError = useCallback(() => {
    setError(null);
  }, [setError]);

  // La VM Suwayomi dort par défaut : un 503 « starting » n'est pas une panne,
  // c'est une attente. La reprise recharge les sources d'elle-même, plafonnée,
  // et `givenUp` fait dire à la page qu'elle a renoncé plutôt que de laisser
  // tourner une roue qui ne mène nulle part.
  const wakeState = suwayomiWakeState(wakeError);
  const isAuthenticated = useAuthStore((s) => s.isAuthenticated);
  const { givenUp } = useSuwayomiWakeRetry(wakeError, fetchSources);

  const handleWake = useCallback(() => {
    // Un POST réveille explicitement ; le GET d'état, lui, ne démarre rien.
    void exploreService.wakeSuwayomi().finally(() => {
      void fetchSources();
    });
  }, [fetchSources]);

  const handleCloseDrawer = useCallback(() => {
    setSelectedManga(null);
  }, [setSelectedManga]);

  const handleOpenFilters = useCallback(() => {
    setIsFiltersOpen(true);
  }, [setIsFiltersOpen]);

  const handleCloseFilters = useCallback(() => {
    setIsFiltersOpen(false);
  }, [setIsFiltersOpen]);

  return (
    <AnimatedPage>
      <div className="flex min-h-screen flex-col bg-surface-bg text-surface-text">
        {/* Header navigation bar */}
        <ExplorerHeader
          activeTab={activeTab}
          loadingSources={loadingSources}
          loadingExtensions={loadingExtensions}
          onSelectCatalogTab={handleSelectCatalogTab}
          onSelectExtensionsTab={handleSelectExtensionsTab}
          onRefresh={handleRefresh}
        />

        {/* La machine qui héberge Suwayomi dort par défaut : cet avis passe
            AVANT le panneau d'erreur, parce qu'un démarrage en cours n'est pas
            une erreur et n'appelle pas le même geste. */}
        <SuwayomiWakeNotice
          state={wakeState}
          authenticated={isAuthenticated}
          givenUp={givenUp}
          onWake={handleWake}
        />
        {error && !wakeState && <ErrorPanel error={error} onDismiss={handleDismissError} />}

        {/* États TERMINAUX : rien ne se rechargera tout seul et la grille
            resterait vide. On remplace donc la zone de contenu par un état
            vide centré, au lieu d'annoncer une panne au-dessus d'un vide. */}
        {isTerminalWakeState(wakeState, givenUp) ? (
          <SuwayomiWakePanel state={wakeState} givenUp={givenUp} onRetry={handleWake} />
        ) : (
          <div className="flex-1 flex overflow-hidden">
            {/* Main panel */}
            {activeTab === 'catalog' ? (
              /* CATALOG TAB VIEW */
              <>
                <main className="flex-1 overflow-y-auto px-8 py-8 space-y-8">
                  {/* Search and Source Selector */}
                  <CatalogToolbar
                    sources={sources}
                    selectedSource={selectedSource}
                    searchQuery={searchQuery}
                    loadingSources={loadingSources}
                    loadingMangas={loadingMangas}
                    activeFilterCount={activeFilterCount}
                    filtersUnavailable={filtersUnavailable}
                    globalSearch={globalSearch}
                    onSourceChange={setSelectedSource}
                    onSearchQueryChange={setSearchQuery}
                    onSubmit={handleSubmit}
                    onOpenFilters={handleOpenFilters}
                    onToggleGlobalSearch={handleToggleGlobalSearch}
                  />

                  {/* Résultats : un éventail de sections (une par extension) en
                    multi-source, ou la grille + pagination habituelles sinon. */}
                  {globalSearch ? (
                    <GlobalSearchResults
                      sections={sections}
                      onSelectManga={selectManga}
                      getProxiedImageUrl={getProxiedImageUrl}
                      onSeeAll={handleSeeAll}
                    />
                  ) : (
                    <>
                      <MangaGrid
                        mangas={mangas}
                        selectedManga={selectedManga}
                        loadingMangas={loadingMangas}
                        onSelectManga={selectManga}
                        getProxiedImageUrl={getProxiedImageUrl}
                      />

                      {/* Pagination + navigation alphabétique */}
                      {!loadingMangas && (mangas.length > 0 || page > 1) && (
                        <CatalogPagination
                          page={page}
                          hasNextPage={hasNextPage}
                          lastPage={lastPage}
                          onGoToPage={goToPage}
                          onSeekLetter={seekLetter}
                          showAlphabet={showAlphabet}
                        />
                      )}
                    </>
                  )}
                </main>

                {/* Panneau des filtres de la source Suwayomi */}
                <SourceFiltersModal
                  sourceId={selectedSource}
                  isOpen={isFiltersOpen}
                  onClose={handleCloseFilters}
                  selection={filterSelection}
                  onApplied={onFiltersApplied}
                />

                {/* Popup de détail de l'œuvre */}
                <MangaDetailModal
                  isOpen={!!selectedManga}
                  selectedManga={selectedManga}
                  mangaDetails={mangaDetails}
                  chapters={chapters}
                  loadingDetails={loadingDetails}
                  importStatus={importStatus}
                  importingChapter={importingChapter}
                  onClose={handleCloseDrawer}
                  onReadChapter={handleReadChapter}
                  getProxiedImageUrl={getProxiedImageUrl}
                  isFavorited={isFavorited}
                  favoriteStatus={favoriteStatus}
                  togglingFavorite={togglingFavorite}
                  onToggleFavorite={toggleFavorite}
                  onUpdateFavoriteStatus={updateFavoriteStatus}
                  progressByChapter={progressByChapter}
                  progressSummary={progressSummary}
                  onToggleChapterRead={onToggleChapterRead}
                  progressMediaId={progressMediaId}
                  // La source de l'ŒUVRE ouverte, pas celle du sélecteur : en
                  // multi-source, la carte cliquée vient de sa propre section.
                  mangaSource={mangaSource}
                />
              </>
            ) : (
              /* EXTENSIONS TAB VIEW */
              <ExtensionsTab
                extensions={extensions}
                filteredExtensions={filteredExtensions}
                updateExtensions={updateExtensions}
                installedExtensions={installedExtensions}
                availableExtensions={availableExtensions}
                extensionSearchQuery={extensionSearchQuery}
                loadingExtensions={loadingExtensions}
                actionProgress={actionProgress}
                onSearchQueryChange={setExtensionSearchQuery}
                onAction={handleExtensionAction}
                getProxiedImageUrl={getProxiedImageUrl}
              />
            )}
          </div>
        )}
      </div>
    </AnimatedPage>
  );
};

export default TachideskExplorerPage;
