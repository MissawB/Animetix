import React from 'react';
import { Link } from 'react-router-dom';
import { Bookmark } from 'lucide-react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { apiClient } from '../../../utils/apiClient';
import { useAuthStore } from '../../../store/authStore';
import { mangaCategoriesKey } from '../../../features/media/categories/useCategories';
import { mangaFavoriteKey } from '../../../features/manga-reader/progress/useMangaProgress';

const BTN_CLASS =
  'inline-flex items-center gap-2 px-5 py-2.5 bg-surface-text/10 text-surface-text rounded-lg font-black uppercase italic text-sm border-none cursor-pointer';

export const LibraryButton: React.FC<{ mediaId: string }> = ({ mediaId }) => {
  const { t } = useTranslation();
  const { isAuthenticated } = useAuthStore();
  const queryClient = useQueryClient();
  const [showLogin, setShowLogin] = React.useState(false);

  const favUrl = `/api/v1/media/Manga/${mediaId}/favorite/`;
  const { data } = useQuery<{ is_favorite: boolean; status: string | null }>({
    queryKey: mangaFavoriteKey(mediaId),
    queryFn: () => apiClient(favUrl),
    enabled: isAuthenticated,
  });

  const mutation = useMutation({
    mutationFn: () =>
      apiClient(favUrl, {
        method: 'POST',
        body: JSON.stringify({ status: 'plan_to_read' }),
      }),
    // Le toggle change l'appartenance à la bibliothèque, donc aussi la ligne
    // « Catégories » du même en-tête : retirer l'œuvre supprime le favori et
    // toutes ses affectations côté serveur. Sans cette seconde invalidation,
    // la ligne survit sous un signet vide et le sélecteur cesse d'avertir de
    // l'ajout implicite — or c'est cet avertissement qui le rendait acceptable.
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['manga-favorite', mediaId] });
      queryClient.invalidateQueries({ queryKey: mangaCategoriesKey(mediaId) });
    },
  });

  const inLibrary = data?.is_favorite ?? false;

  const onClick = () => {
    if (!isAuthenticated) {
      setShowLogin(true);
      return;
    }
    mutation.mutate();
  };

  return (
    <span className="inline-flex items-center gap-3">
      <button onClick={onClick} className={BTN_CLASS} aria-pressed={inLibrary}>
        <Bookmark className="w-5 h-5" fill={inLibrary ? 'currentColor' : 'none'} />{' '}
        {t('media.detail.library', 'Bibliothèque')}
      </button>
      {showLogin && (
        <Link
          to="/auth/login/"
          className="text-[10px] font-black uppercase tracking-widest text-yellow-400 no-underline"
        >
          {t('media.detail.login_required', 'Connexion requise')}
        </Link>
      )}
    </span>
  );
};
