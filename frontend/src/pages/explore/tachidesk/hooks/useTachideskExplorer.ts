import { useState, useEffect, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import { useQueryClient } from '@tanstack/react-query';
import type { Source, Manga, Chapter, MangaDetails } from '../types';
import { apiClient } from '../../../../utils/apiClient';
import { useAuthStore } from '../../../../store/authStore';
import { exploreService } from '../../../../features/explore/services/exploreService';
import {
  useMangaProgress,
  mangaProgressKey,
} from '../../../../features/manga-reader/progress/useMangaProgress';
import { markChaptersRead } from '../../../../features/manga-reader/progress/progressService';
import { useCatalogFilters } from './useCatalogFilters';
import { useSourceExtensions } from './useSourceExtensions';
// `suwayomiErrorMessage` vivait ici, ce qui créait un cycle d'import avec
// `useSourceExtensions` (lui-même importé ci-dessus) : extrait dans son propre
// module partagé, qui ne dépend d'aucun des deux hooks.
import { suwayomiErrorMessage } from './suwayomiErrorMessage';

export const useTachideskExplorer = () => {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [activeTab, setActiveTab] = useState<'catalog' | 'extensions'>('catalog');

  // Catalog States
  const [sources, setSources] = useState<Source[]>([]);
  const [selectedSource, setSelectedSource] = useState<string>('');
  const [searchQuery, setSearchQuery] = useState<string>('');
  const [mangas, setMangas] = useState<Manga[]>([]);
  const [loadingSources, setLoadingSources] = useState<boolean>(false);
  const [loadingMangas, setLoadingMangas] = useState<boolean>(false);
  // Pagination du catalogue (fetchSourceManga est paginé côté Suwayomi).
  const [page, setPage] = useState<number>(1);
  const [hasNextPage, setHasNextPage] = useState<boolean>(false);
  // Dernière page (calculée en fond) : permet « aller à la fin » et de borner.
  const [lastPage, setLastPage] = useState<number | null>(null);

  const [isFiltersOpen, setIsFiltersOpen] = useState(false); // voir useCatalogFilters (Task 5-9)
  const catalogFilters = useCatalogFilters(selectedSource, setPage);
  const { withFilters, appliedFiltersParam } = catalogFilters;

  // Details Modal States
  const [selectedManga, setSelectedManga] = useState<Manga | null>(null);
  const [mangaDetails, setMangaDetails] = useState<MangaDetails | null>(null);
  const [chapters, setChapters] = useState<Chapter[]>([]);
  const [loadingDetails, setLoadingDetails] = useState<boolean>(false);
  const [isFavorited, setIsFavorited] = useState<boolean>(false);
  const [favoriteStatus, setFavoriteStatus] = useState<
    'reading' | 'completed' | 'plan_to_read' | null
  >(null);
  const [togglingFavorite, setTogglingFavorite] = useState<boolean>(false);
  const [importingChapter, setImportingChapter] = useState<string | null>(null);

  // General States
  const [error, setError] = useState<string | null>(null);
  // L'erreur BRUTE, en plus de son message. `suwayomiErrorMessage` n'en garde
  // que le texte, or c'est l'objet qui porte `state` et `retryAfter` : sans
  // cette seconde variable, la page ne peut pas distinguer « la machine
  // démarre » de « c'est cassé ».
  const [wakeError, setWakeError] = useState<unknown>(null);
  const [importStatus, setImportStatus] = useState<string | null>(null);

  // Progression de lecture (Task 7/9) : popup présentationnelle, appel réseau
  // (et gating anonyme) ici. Sélecteur réactif (pas `.getState()`) : sinon une
  // connexion pendant que la popup est déjà montée laisse le suivi invisible
  // jusqu'au prochain re-render sans rapport (cf. ChapterList.tsx, idem).
  const isAuthenticated = useAuthStore((s) => s.isAuthenticated);
  // Source de l'ŒUVRE OUVERTE, distincte de la source du sélecteur. En
  // recherche multi-source, la carte cliquée appartient à la section de SA
  // source, qui n'est presque jamais `selectedSource` (le sélecteur reste sur
  // la première source installée). Bâtir le composite sur `selectedSource`
  // enregistrerait l'œuvre sous une source qui n'est pas la sienne : la
  // lecture marcherait quand même (chapitres et pages se résolvent sur le seul
  // id Suwayomi), donc la corruption serait silencieuse — jusqu'à ce que la
  // même œuvre, rouverte en mono-source depuis sa vraie source, produise une
  // SECONDE entrée de bibliothèque : favori perdu, progression à zéro,
  // chapitres hors-ligne rangés sous l'autre clé et donc invisibles.
  const [mangaSource, setMangaSource] = useState<string>('');
  const progressMediaId = selectedManga ? `suwayomi:${mangaSource}:${selectedManga.id}` : undefined;
  const { data: progressSummary, byChapter: progressByChapter } = useMangaProgress(
    progressMediaId,
    isAuthenticated,
  );

  const onToggleChapterRead = useCallback(
    (chapterNumber: number, next: boolean) => {
      if (!progressMediaId) return;
      void markChaptersRead(progressMediaId, [chapterNumber], next).then(() =>
        queryClient.invalidateQueries({ queryKey: mangaProgressKey(progressMediaId) }),
      );
    },
    [progressMediaId, queryClient],
  );

  const fetchSources = useCallback(async () => {
    setLoadingSources(true);
    setError(null);
    setWakeError(null);
    try {
      const data = await exploreService.getSuwayomiSources();
      setSources(data as unknown as Source[]);
      if (data.length > 0 && !selectedSource) {
        setSelectedSource(data[0].id);
      }
    } catch (err) {
      setWakeError(err);
      setError(suwayomiErrorMessage(err, 'Impossible de charger les sources Suwayomi'));
    } finally {
      setLoadingSources(false);
    }
  }, [selectedSource]);

  // Fetch available sources on mount. Defer in a microtask so the effect body
  // does not synchronously reach setState (avoids cascading renders).
  useEffect(() => {
    queueMicrotask(() => {
      void fetchSources();
    });
  }, [fetchSources]);

  // Extensions Suwayomi : état, chargement, action d'installation et listes
  // dérivées, extraites (voir useSourceExtensions.ts) pour la même raison que
  // useCatalogFilters — garder ce fichier sous le plafond de lignes du repo.
  // `fetchSources` lui est passé : une installation d'extension peut faire
  // apparaître de nouvelles sources.
  const sourceExtensions = useSourceExtensions(activeTab, setError, fetchSources);

  const fetchMangas = useCallback(
    async (pageNum: number) => {
      if (!selectedSource) return;
      setLoadingMangas(true);
      setError(null);
      try {
        const data: { mangas?: Manga[]; hasNextPage?: boolean } = await apiClient(
          withFilters(
            `/api/v1/explore/suwayomi/search/?source_id=${selectedSource}&q=${encodeURIComponent(searchQuery)}&page=${pageNum}`,
          ),
          { skipToast: true },
        );
        setMangas(data?.mangas ?? []);
        setHasNextPage(!!data?.hasNextPage);
      } catch (err) {
        setMangas([]);
        setHasNextPage(false);
        setError(suwayomiErrorMessage(err, 'La recherche a échoué'));
      } finally {
        setLoadingMangas(false);
      }
    },
    [selectedSource, searchQuery, withFilters],
  );

  // Dernière page, calculée en fond (le seek coûte quelques requêtes, mis en
  // cache côté backend). Débloque « aller à la fin » + affiche « / N ».
  const fetchLastPage = useCallback(async () => {
    if (!selectedSource) return;
    try {
      const d: { lastPage?: number } = await apiClient(
        withFilters(
          `/api/v1/explore/suwayomi/last-page/?source_id=${selectedSource}&q=${encodeURIComponent(searchQuery)}`,
        ),
        { skipToast: true },
      );
      setLastPage(typeof d?.lastPage === 'number' ? d.lastPage : null);
    } catch {
      setLastPage(null);
    }
  }, [selectedSource, searchQuery, withFilters]);

  // Nouvelle recherche : on repart page 1 et on recalcule la dernière page.
  const handleSearch = useCallback(
    async (e?: React.FormEvent) => {
      if (e) e.preventDefault();
      setPage(1);
      setLastPage(null);
      await fetchMangas(1);
      void fetchLastPage();
    },
    [fetchMangas, fetchLastPage],
  );

  // Navigation de page (précédent / suivant / n° / première / dernière).
  const goToPage = useCallback(
    (pageNum: number) => {
      const target = Math.max(1, pageNum);
      setPage(target);
      void fetchMangas(target);
    },
    [fetchMangas],
  );

  // Saut alphabétique : va à la page où commence une lettre (catalogue trié).
  const seekLetter = useCallback(
    async (letter: string) => {
      if (!selectedSource) return;
      setLoadingMangas(true);
      try {
        const d: { page?: number; lastPage?: number } = await apiClient(
          withFilters(
            `/api/v1/explore/suwayomi/seek-letter/?source_id=${selectedSource}&q=${encodeURIComponent(searchQuery)}&letter=${encodeURIComponent(letter)}`,
          ),
          { skipToast: true },
        );
        if (typeof d?.lastPage === 'number') setLastPage(d.lastPage);
        const target = Math.max(1, d?.page ?? 1);
        setPage(target);
        await fetchMangas(target);
      } catch (err) {
        setError(suwayomiErrorMessage(err, 'Saut alphabétique impossible'));
        setLoadingMangas(false);
      }
    },
    [selectedSource, searchQuery, fetchMangas, withFilters],
  );

  // Recharge la page 1 quand la source, l'onglet, ou la sélection de filtres
  // appliquée change (`apply()` seul rejoue déjà le catalogue).
  useEffect(() => {
    if (selectedSource && activeTab === 'catalog') {
      queueMicrotask(() => {
        setPage(1);
        setLastPage(null);
        void fetchMangas(1);
        void fetchLastPage();
      });
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedSource, activeTab, appliedFiltersParam]);

  // `sourceId` est la source de la SECTION d'où vient la carte cliquée (voir
  // `GlobalSearchResults`). Omis en mono-source : on retombe alors sur la
  // source du sélecteur, donc ce mode ne change pas d'un iota.
  const selectManga = useCallback(
    async (manga: Manga, sourceId?: string) => {
      const source = sourceId || selectedSource;
      setMangaSource(source);
      setSelectedManga(manga);
      setChapters([]);
      setMangaDetails(null);
      setLoadingDetails(true);
      setError(null);
      setIsFavorited(false);
      setFavoriteStatus(null);

      // Fiche complète (description, titre, auteur, genres) en parallèle,
      // non bloquant : la popup s'ouvre tout de suite avec ce qu'on a.
      void apiClient(`/api/v1/explore/suwayomi/manga-details/?suwayomi_manga_id=${manga.id}`, {
        skipToast: true,
      })
        .then((data: MangaDetails) => setMangaDetails(data || null))
        .catch(() => setMangaDetails(null));

      try {
        // `source` (local), pas l'état `mangaSource` : celui-ci ne sera à jour
        // qu'au rendu suivant, alors que cette requête part maintenant.
        const extId = `suwayomi:${source}:${manga.id}`;
        void apiClient(`/api/v1/media/Manga/${extId}/favorite/`, { skipToast: true })
          .then(
            (data: {
              is_favorite: boolean;
              status: 'reading' | 'completed' | 'plan_to_read' | null;
            }) => {
              setIsFavorited(data.is_favorite);
              setFavoriteStatus(data.status);
            },
          )
          .catch(() => {
            setIsFavorited(false);
            setFavoriteStatus(null);
          });
        // Chapitres lus DIRECTEMENT depuis Suwayomi (public, pas d'import :
        // l'import dans le catalogue local n'a lieu qu'à la lecture d'un chapitre).
        const chData: Chapter[] = await apiClient(
          `/api/v1/explore/suwayomi/manga-chapters/?suwayomi_manga_id=${manga.id}`,
          { skipToast: true },
        );
        setChapters(Array.isArray(chData) ? chData : []);
      } catch {
        // best-effort: the details panel simply stays empty on failure
      } finally {
        setLoadingDetails(false);
      }
    },
    [selectedSource],
  );

  const toggleFavorite = useCallback(async () => {
    if (!selectedManga) return;
    const extId = `suwayomi:${mangaSource}:${selectedManga.id}`;
    setTogglingFavorite(true);
    try {
      const data: {
        is_favorite: boolean;
        status: 'reading' | 'completed' | 'plan_to_read' | null;
      } = await apiClient(`/api/v1/media/Manga/${extId}/favorite/`, {
        method: 'POST',
        body: JSON.stringify({ source_id: mangaSource, suwayomi_manga_id: selectedManga.id }),
        skipToast: true,
      });
      setIsFavorited(data.is_favorite);
      setFavoriteStatus(data.status);
    } catch {
      setError('Impossible de mettre à jour le statut favori');
    } finally {
      setTogglingFavorite(false);
    }
  }, [selectedManga, mangaSource]);

  const updateFavoriteStatus = useCallback(
    async (status: 'reading' | 'completed' | 'plan_to_read') => {
      if (!selectedManga) return;
      const extId = `suwayomi:${mangaSource}:${selectedManga.id}`;
      setTogglingFavorite(true);
      try {
        const data: {
          is_favorite: boolean;
          status: 'reading' | 'completed' | 'plan_to_read' | null;
        } = await apiClient(`/api/v1/media/Manga/${extId}/favorite/`, {
          method: 'POST',
          body: JSON.stringify({
            source_id: mangaSource,
            suwayomi_manga_id: selectedManga.id,
            status,
          }),
          skipToast: true,
        });
        setIsFavorited(data.is_favorite);
        setFavoriteStatus(data.status);
      } catch {
        setError('Impossible de mettre à jour le statut favori');
      } finally {
        setTogglingFavorite(false);
      }
    },
    [selectedManga, mangaSource],
  );

  const handleReadChapter = useCallback(
    async (chapter: Chapter) => {
      if (!selectedManga) return;
      setImportingChapter(String(chapter.id));
      setImportStatus('Synchronisation en cours...');

      const extId = `suwayomi:${mangaSource}:${selectedManga.id}`;

      try {
        await exploreService.importSuwayomiManga({
          sourceId: mangaSource,
          suwayomiMangaId: selectedManga.id,
        });

        setImportStatus('Redirection vers le lecteur...');
        navigate(`/media/manga/${extId}/${chapter.chapterNumber}/`);
      } catch {
        setError("Impossible d'importer le chapitre. Vérifiez votre connexion Suwayomi.");
        setImportStatus(null);
      } finally {
        setImportingChapter(null);
      }
    },
    [selectedManga, mangaSource, navigate],
  );

  const getProxiedImageUrl = useCallback((url: string) => {
    if (!url) return 'https://via.placeholder.com/300x450';
    // Ne PAS re-proxifier une URL déjà servie par l'app (manga importé). En
    // revanche, les vignettes Suwayomi (`/api/v1/manga/{id}/thumbnail`) et icônes
    // d'extensions commencent aussi par `/api/` : elles DOIVENT passer par le proxy.
    if (url.startsWith('/api/v1/media/')) return url;
    try {
      const utf8Bytes = new TextEncoder().encode(url);
      const binaryString = Array.from(utf8Bytes, (byte) => String.fromCharCode(byte)).join('');
      const encoded = btoa(binaryString);
      return `/api/v1/media/Manga/suwayomi-image/?page_url=${encoded}`;
    } catch {
      return url;
    }
  }, []);

  return {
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
    filterSelection: catalogFilters.filterSelection,
    activeFilterCount: catalogFilters.activeFilterCount,
    showAlphabet: catalogFilters.showAlphabet,
    filtersUnavailable: catalogFilters.filtersUnavailable,
    onFiltersApplied: catalogFilters.onFiltersApplied,
    selectedManga,
    // Réservé à la FERMETURE (`setSelectedManga(null)`) : ouvrir une œuvre par
    // ici court-circuiterait `selectManga`, seule à retenir la source de
    // l'œuvre, et rendrait un composite `suwayomi::<id>` sans source.
    setSelectedManga,
    mangaDetails,
    chapters,
    // Extensions Suwayomi (état, listes dérivées, action d'installation) :
    // même noms qu'avant l'extraction, voir useSourceExtensions.ts.
    ...sourceExtensions,
    loadingSources,
    loadingMangas,
    loadingDetails,
    importingChapter,
    error,
    wakeError,
    setError,
    importStatus,
    fetchSources,
    handleSearch,
    selectManga,
    handleReadChapter,
    getProxiedImageUrl,
    isFavorited,
    favoriteStatus,
    togglingFavorite,
    toggleFavorite,
    updateFavoriteStatus,
    // Visiteur anonyme : ces trois props restent `undefined`, c'est le signal
    // que consomme MangaDetailModal (purement présentationnel) pour afficher
    // l'invite « Connecte-toi » à la place du suivi de lecture.
    progressByChapter: isAuthenticated ? progressByChapter : undefined,
    progressSummary: isAuthenticated ? (progressSummary ?? null) : undefined,
    onToggleChapterRead: isAuthenticated ? onToggleChapterRead : undefined,
    progressMediaId, // même composite que la progression, consommé par MangaDetailModal pour la mise en file
    // La source de l'œuvre ouverte, que la popup réutilise pour l'import
    // préalable à la mise en file : sous `selectedSource`, le manga serait
    // importé au nom d'une autre source que celle où l'utilisateur l'a trouvé.
    mangaSource,
  };
};
