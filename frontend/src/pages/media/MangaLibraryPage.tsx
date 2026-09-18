import React, { useState } from 'react';
import { useNavigate, Link } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { useQuery, useMutation } from '@tanstack/react-query';
import {
  ArrowLeft,
  Compass,
  Loader2,
  Folder,
  Search,
  SlidersHorizontal,
  BookmarkCheck,
  WifiOff,
} from 'lucide-react';
import { AnimatedPage } from '../../components/ui/AnimatedPage';
import { FavoriteManga } from '../../types';
import { apiClient } from '../../utils/apiClient';
import { mangaFavoritesKey } from '../../features/manga-reader/progress/useMangaProgress';
import { useAuthStore } from '../../store/authStore';
import { useCategories } from '../../features/media/categories/useCategories';
import { CategoryManagerModal } from '../../features/media/categories/CategoryManagerModal';
import { CategoryPicker } from '../../features/media/categories/CategoryPicker';
import {
  CategoryFilterRow,
  type ActiveCategory,
} from '../../features/media/categories/CategoryFilterRow';
import { LibraryBackupPanel } from '../../features/media/library/LibraryBackupPanel';
import { LibraryFavoriteCard } from '../../features/media/library/LibraryFavoriteCard';
import { OrphanedSourcesBanner } from '../../features/media/library/OrphanedSourcesBanner';

export const MangaLibraryPage: React.FC = () => {
  const { t } = useTranslation();
  const navigate = useNavigate();

  const isAuthenticated = useAuthStore((s) => s.isAuthenticated);
  // L'auth est un état transitoire, pas un fait acquis : le store démarre à
  // `{ isAuthenticated: false, isLoading: true }` et Firebase tranche de façon
  // asynchrone. Sans distinguer « pas connecté » de « pas encore su », la
  // surface catégories se comporte comme pour un anonyme pendant ce laps.
  const isAuthLoading = useAuthStore((s) => s.isLoading);
  const { categories, isLoading: categoriesLoading } = useCategories(isAuthenticated);

  const [activeTab, setActiveTab] = useState<'all' | 'reading' | 'plan_to_read' | 'completed'>(
    'all',
  );
  const [activeCategory, setActiveCategory] = useState<ActiveCategory>('all');
  const [isManagerOpen, setIsManagerOpen] = useState(false);
  const [categoryPickerMediaId, setCategoryPickerMediaId] = useState<string | null>(null);
  const [searchQuery, setSearchQuery] = useState('');
  const [sortBy, setSortBy] = useState<'title' | 'unread' | 'date_added'>('title');

  // react-query gère cache/dédup/retry. skipToast: le chargement est
  // best-effort (anonymes) — on affiche un état d'erreur inline plutôt qu'un
  // toast, mais on ne masque plus l'échec derrière une "bibliothèque vide".
  const {
    data: favorites = [],
    isPending: loading,
    isError,
    refetch,
  } = useQuery<FavoriteManga[]>({
    // Clé partagée : c'est cette liste qui porte read_count/total_chapters/
    // has_started, donc le lecteur l'invalide après une écriture terminale.
    queryKey: mangaFavoritesKey,
    queryFn: () => apiClient('/api/v1/media/favorites/', { skipToast: true }),
  });

  // apiClient (sans skipToast) surface l'échec de la mutation via un toast.
  const updateStatus = useMutation({
    mutationFn: ({ mediaId, status }: { mediaId: string; status: string | null }) =>
      apiClient(`/api/v1/media/Manga/${mediaId}/favorite/`, {
        method: 'POST',
        body: status ? JSON.stringify({ status }) : undefined,
      }),
    onSuccess: () => refetch(),
  });

  const handleUpdateStatus = (mediaId: string, status: string | null) =>
    updateStatus.mutate({ mediaId, status });

  const getCount = (tab: 'all' | 'reading' | 'plan_to_read' | 'completed') => {
    if (tab === 'all') return favorites.length;
    return favorites.filter((f) => f.status === tab).length;
  };

  // Le pastille de catégorie doit refléter l'onglet de statut actif — pas un
  // total global — sans quoi le compteur promet plus de lignes que le
  // croisement des deux filtres n'en ouvre réellement.
  const byStatus = favorites.filter((f) => activeTab === 'all' || f.status === activeTab);

  const countFor = (id: number | 'uncategorized') =>
    byStatus.filter((f) =>
      id === 'uncategorized'
        ? (f.category_ids ?? []).length === 0
        : (f.category_ids ?? []).includes(id),
    ).length;

  const byCategory = byStatus.filter((f) => {
    if (activeCategory === 'all') return true;
    if (activeCategory === 'uncategorized') return (f.category_ids ?? []).length === 0;
    return (f.category_ids ?? []).includes(activeCategory);
  });

  // Si la catégorie sélectionnée vient de disparaître (supprimée depuis la
  // modale de gestion), on retombe sur « Toutes » plutôt que de figer
  // l'affichage sur un filtre mort. Ajustement pendant le rendu (pattern React
  // officiel pour dériver un état) : la condition est auto-terminante — une
  // fois `setActiveCategory('all')` appelé, `typeof activeCategory ===
  // 'number'` devient faux au rendu suivant, sans besoin de comparer
  // `categories` à sa valeur précédente pour couper la boucle.
  if (
    typeof activeCategory === 'number' &&
    !categories.some((category) => category.id === activeCategory)
  ) {
    setActiveCategory('all');
  }

  const filteredFavorites = byCategory
    .filter((f) => {
      if (searchQuery) {
        const title = f.manga.title.toLowerCase();
        return title.includes(searchQuery.toLowerCase());
      }
      return true;
    })
    .sort((a, b) => {
      if (sortBy === 'title') {
        return a.manga.title.localeCompare(b.manga.title);
      }
      if (sortBy === 'unread') {
        return b.unread_chapters_count - a.unread_chapters_count;
      }
      if (sortBy === 'date_added') {
        return new Date(b.created_at).getTime() - new Date(a.created_at).getTime();
      }
      return 0;
    });

  const categoryPickerFav = favorites.find((f) => f.manga.id === categoryPickerMediaId) ?? null;

  return (
    <AnimatedPage>
      <div className="min-h-screen bg-surface-bg text-surface-text">
        <header className="sticky top-0 z-50 bg-surface-bg/80 backdrop-blur-xl border-b border-surface-text/5 px-6 py-4 flex items-center justify-between">
          <div className="flex items-center gap-6">
            <button
              onClick={() => navigate(-1)}
              aria-label={t('common.back', 'Retour')}
              className="p-2 hover:bg-surface-text/5 rounded-full transition-colors animate-hover"
            >
              <ArrowLeft className="w-6 h-6" />
            </button>
            <div className="flex flex-col">
              <div className="flex items-center gap-2 text-[13px] font-semibold text-warning-ink mb-0.5">
                <BookmarkCheck className="w-3 h-3 text-yellow-400" />
                {t('library.nav_category', 'Ma Bibliothèque')}
              </div>
              <h1 className="text-lg font-black italic manga-font uppercase flex items-center gap-2">
                {t('library.title', 'Bibliothèque Manga')}
              </h1>
            </div>
          </div>
        </header>

        <main className="container mx-auto px-6 py-8">
          {/* La garde d'authentification vit DANS le panneau, pas ici : un
              `isAuthenticated` seul posé à ce niveau le ferait apparaître
              APRÈS Firebase, une fois la grille déjà peinte depuis le cache
              persisté 24h — le même décalage que documenté plus bas sur le
              bouton catégories des cartes, en pire (un bloc entier qui
              pousse tout le contenu). */}
          <OrphanedSourcesBanner />
          <LibraryBackupPanel />

          {/* Tabs and Controls */}
          <div className="flex flex-col md:flex-row gap-6 justify-between items-center mb-8 border-b border-surface-text/5 pb-6">
            {/* Tabs */}
            <div className="flex bg-surface-text/5 p-1.5 rounded-2xl gap-1 w-full md:w-auto">
              {(['all', 'reading', 'plan_to_read', 'completed'] as const).map((tab) => (
                <button
                  key={tab}
                  onClick={() => setActiveTab(tab)}
                  className={`flex-grow md:flex-grow-0 px-5 py-2.5 rounded-xl text-xs font-black uppercase tracking-wider transition-all duration-300 ${
                    activeTab === tab
                      ? 'bg-gradient-to-r from-yellow-400 to-orange-500 text-black shadow-lg font-black scale-105'
                      : 'text-surface-muted hover:text-surface-text hover:bg-surface-text/5'
                  }`}
                >
                  {tab === 'all' && t('library.tab_all', 'Tous')}
                  {tab === 'reading' && t('library.tab_reading', 'En cours')}
                  {tab === 'plan_to_read' && t('library.tab_plan', 'À lire')}
                  {tab === 'completed' && t('library.tab_completed', 'Terminés')}
                  <span
                    className={`ml-2 px-1.5 py-0.5 rounded-md text-[9px] ${activeTab === tab ? 'bg-black/20 text-black' : 'bg-surface-text/10 text-surface-muted'}`}
                  >
                    {getCount(tab)}
                  </span>
                </button>
              ))}
            </div>

            {/* Filters */}
            <div className="flex flex-col sm:flex-row gap-4 w-full md:w-auto items-center">
              {/* Search */}
              <div className="relative w-full sm:w-64">
                <Search className="absolute left-4 top-1/2 -translate-y-1/2 w-4 h-4 text-surface-muted" />
                <input
                  type="text"
                  aria-label={t('library.search_placeholder', 'Rechercher un manga...')}
                  placeholder={t('library.search_placeholder', 'Rechercher un manga...')}
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  className="w-full pl-11 pr-4 py-2.5 bg-surface-text/5 border border-surface-text/5 hover:border-surface-text/10 focus:border-yellow-400/50 outline-none rounded-2xl text-xs transition-all text-surface-text placeholder-white/40"
                />
              </div>

              {/* Sort Dropdown */}
              <div className="flex items-center gap-2 bg-surface-text/5 border border-surface-text/5 rounded-2xl px-4 py-2.5 w-full sm:w-auto justify-between">
                <SlidersHorizontal className="w-4 h-4 text-surface-muted" />
                <select
                  aria-label={t('library.sort_label', 'Trier par')}
                  value={sortBy}
                  onChange={(e) => setSortBy(e.target.value as 'title' | 'unread' | 'date_added')}
                  className="bg-transparent text-xs font-black uppercase tracking-wider text-surface-text border-none outline-none cursor-pointer"
                >
                  <option value="title" className="bg-surface-bg">
                    {t('library.sort_title', 'Titre')}
                  </option>
                  <option value="unread" className="bg-surface-bg">
                    {t('library.sort_unread', 'Non lus')}
                  </option>
                  <option value="date_added" className="bg-surface-bg">
                    {t('library.sort_date', 'Ajoutés')}
                  </option>
                </select>
              </div>
            </div>
          </div>

          {/* Toute la surface « catégories » est montée derrière
              `isAuthenticated` — rangée, modale de gestion ET sélecteur. La
              garde ne doit pas être transitive : la modale et le sélecteur
              n'émettent aujourd'hui aucune requête pour un anonyme seulement
              parce qu'il n'a aucune carte à cliquer, ce qui ne retient aucune
              régression. Montés ici, ils ne peuvent pas fetcher /library/
              categories/ sans session. */}
          {isAuthenticated && (
            <>
              <CategoryFilterRow
                categories={categories}
                isLoading={categoriesLoading}
                activeCategory={activeCategory}
                onSelectCategory={setActiveCategory}
                onManage={() => setIsManagerOpen(true)}
                countFor={countFor}
              />

              <CategoryManagerModal
                isOpen={isManagerOpen}
                onClose={() => setIsManagerOpen(false)}
              />

              {/* Une carte de bibliothèque est par définition dans la
                  bibliothèque : `isInLibrary` est toujours vrai ici,
                  l'avertissement ne peut donc jamais s'afficher depuis cette
                  surface. */}
              <CategoryPicker
                key={categoryPickerMediaId ?? 'none'}
                mediaId={categoryPickerMediaId ?? ''}
                isOpen={categoryPickerMediaId !== null}
                onClose={() => setCategoryPickerMediaId(null)}
                selected={categoryPickerFav?.category_ids ?? []}
                isInLibrary
              />
            </>
          )}

          {loading ? (
            <div className="flex flex-col items-center justify-center py-32 gap-4">
              <Loader2 className="w-8 h-8 animate-spin text-yellow-400" />
              <p className="text-xs font-black uppercase tracking-widest text-surface-muted">
                {t('library.loading', 'Synchronisation de la bibliothèque...')}
              </p>
            </div>
          ) : isError && favorites.length === 0 ? (
            <div className="flex flex-col items-center justify-center py-24 text-center gap-6 bg-red-500/5 border border-red-500/20 rounded-3xl p-8">
              <WifiOff className="w-16 h-16 text-red-400/60" />
              <div>
                <h2 className="text-xl font-black uppercase tracking-widest text-red-400 mb-2">
                  {t('library.error_title', 'Bibliothèque indisponible')}
                </h2>
                <p className="text-sm text-surface-muted max-w-md mx-auto">
                  {t(
                    'library.error_subtitle',
                    'Impossible de charger vos mangas. Vérifiez votre connexion ou reconnectez-vous, puis réessayez.',
                  )}
                </p>
              </div>
              <button
                onClick={() => void refetch()}
                className="flex items-center gap-2 px-6 py-3 bg-red-500/10 hover:bg-red-500/20 border border-red-500/20 text-red-300 text-xs font-black uppercase tracking-wider rounded-2xl transition-all active:scale-95"
              >
                {t('library.error_retry', 'Réessayer')}
              </button>
            </div>
          ) : filteredFavorites.length === 0 ? (
            <div className="flex flex-col items-center justify-center py-24 text-center gap-6 bg-surface-text/5 border border-surface-text/5 backdrop-blur-xl rounded-3xl p-8">
              <Folder className="w-16 h-16 text-surface-muted animate-pulse" />
              <div>
                <h2 className="text-xl font-black uppercase tracking-widest text-surface-text mb-2">
                  {t('library.empty_title', 'Bibliothèque vide')}
                </h2>
                <p className="text-sm text-surface-muted max-w-md mx-auto">
                  {t(
                    'library.empty_subtitle',
                    "Ajoutez des mangas à votre bibliothèque depuis l'explorateur pour les organiser et suivre votre lecture.",
                  )}
                </p>
              </div>
              <Link
                to="/explore/tachidesk/"
                className="flex items-center gap-2 px-6 py-3 bg-gradient-to-r from-yellow-400 to-orange-500 hover:from-yellow-300 hover:to-orange-400 text-black text-xs font-black uppercase tracking-wider rounded-2xl transition-all shadow-lg active:scale-95 border-b-4 border-orange-700"
              >
                <Compass className="w-4 h-4" />
                {t('library.btn_explore', 'Découvrir des mangas')}
              </Link>
            </div>
          ) : (
            <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-6">
              {filteredFavorites.map((fav) => (
                <LibraryFavoriteCard
                  key={fav.id}
                  fav={fav}
                  isAuthenticated={isAuthenticated}
                  isAuthLoading={isAuthLoading}
                  onOpenCategories={setCategoryPickerMediaId}
                  onUpdateStatus={handleUpdateStatus}
                />
              ))}
            </div>
          )}
        </main>
      </div>
    </AnimatedPage>
  );
};

export default MangaLibraryPage;
