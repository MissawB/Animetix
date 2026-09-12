import React from 'react';
import { useParams, Link, useNavigate } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useProfile } from '../../features/social/hooks/useProfile';
import { socialService } from '../../features/social/services/socialService';
import { useAuthStore } from '../../store/authStore';
import { useToastStore } from '../../store/toastStore';
import { CardSkeleton } from '../../components/ui/Skeleton';
import { AnimatedPage } from '../../components/ui/AnimatedPage';
import { GameHistoryPanel } from '../../features/social/components/GameHistoryPanel';

import { ProfileHeaderCard } from './components/ProfileHeaderCard';
import { ProfileStatsSection } from './components/ProfileStatsSection';
import { ProfileAchievementsCard } from './components/ProfileAchievementsCard';
import { ProfileFusionsCard } from './components/ProfileFusionsCard';
import { TrackerSyncPanel } from './components/TrackerSyncPanel';

const ProfilePage: React.FC = () => {
  const { t } = useTranslation();
  const { username } = useParams<{ username: string }>();
  const navigate = useNavigate();
  const { data: profile, isLoading, isError } = useProfile(username);

  const { user: currentUser, refetchUser } = useAuthStore();
  const isOwnProfile = Boolean(currentUser && currentUser.username === username);
  const { addToast } = useToastStore();
  const queryClient = useQueryClient();
  const [isUploadingAvatar, setIsUploadingAvatar] = React.useState(false);

  const { data: connections } = useQuery({
    queryKey: ['trackerConnections'],
    queryFn: socialService.getTrackerConnections,
    enabled: isOwnProfile,
  });

  const handleAvatarChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    if (!file.type.startsWith('image/')) {
      addToast(t('auth.settings.avatar_type_error', 'Le fichier doit être une image.'), 'error');
      return;
    }
    if (file.size > 5 * 1024 * 1024) {
      addToast(t('auth.settings.avatar_size_error', 'Image trop lourde (max 5 Mo).'), 'error');
      return;
    }
    setIsUploadingAvatar(true);
    try {
      await socialService.uploadAvatar(file);
      await refetchUser?.();
      await queryClient.invalidateQueries({ queryKey: ['profile', username] });
      addToast(t('auth.settings.avatar_updated', 'Photo de profil mise à jour !'), 'success');
    } catch (error) {
      console.error(error);
      addToast(
        t('auth.settings.avatar_update_error', 'Erreur lors de la mise à jour de la photo.'),
        'error',
      );
    } finally {
      setIsUploadingAvatar(false);
      e.target.value = '';
    }
  };

  // Le pseudo est aussi l'URL du profil : après renommage on se déplace vers
  // la nouvelle adresse, sinon la page continuerait d'interroger l'ancienne.
  const handleUsernameSubmit = async (newUsername: string) => {
    const result = await socialService.updateAccountSettings({ username: newUsername });
    await refetchUser?.();
    await queryClient.invalidateQueries({ queryKey: ['profile'] });
    addToast(t('social.profile.username_updated', 'Pseudo mis à jour !'), 'success');
    navigate(`/profile/${encodeURIComponent(result.username)}/`, { replace: true });
  };

  if (isLoading)
    return (
      <div className="min-h-[calc(100vh-64px)] bg-surface-bg flex items-center justify-center">
        <div className="max-w-4xl w-full mx-auto px-6 py-16">
          <CardSkeleton />
        </div>
      </div>
    );

  if (isError)
    return (
      <div className="min-h-[calc(100vh-64px)] bg-surface-bg flex items-center justify-center">
        <div className="text-center py-20 text-accent-ink font-bold">{t('common.error')}</div>
      </div>
    );

  if (!profile) return null;

  return (
    <AnimatedPage>
      <div className="relative min-h-[calc(100vh-64px)] bg-surface-bg text-surface-text transition-colors duration-500 bg-manga-overlay">
        <span className="explore-stamp absolute right-6 top-6 -rotate-2 z-10" aria-hidden>
          印
        </span>
        <div className="max-w-5xl mx-auto px-6 py-16">
          {/* Une seule feuille : le dossier. Les rubriques se suivent séparées
              par un filet, elles ne s'empilent pas en cartes. */}
          <article className="overflow-hidden rounded-2xl border border-surface-text/10 bg-surface-card shadow-2xl">
            <ProfileHeaderCard
              username={username}
              avatar={profile.avatar}
              rank={profile.rank}
              rankedPoints={profile.ranked_points}
              level={profile.level}
              levelTitle={profile.level_title}
              levelProgress={profile.level_xp_progress}
              xp={profile.xp}
              customUsernameColor={profile.custom_username_color}
              unlockedBadges={profile.unlocked_badges}
              isOwnProfile={isOwnProfile}
              isUploadingAvatar={isUploadingAvatar}
              onAvatarSelected={handleAvatarChange}
              onUsernameSubmit={handleUsernameSubmit}
            />

            <div className="divide-y divide-surface-text/10 border-t border-surface-text/10 text-surface-text">
              <div className="px-8 py-10 md:px-12">
                <ProfileStatsSection
                  totalWins={profile.total_wins}
                  totalGames={profile.total_games}
                  currentStreak={profile.current_streak}
                  maxStreak={profile.max_streak}
                />
              </div>

              <div className="grid grid-cols-1 gap-x-12 gap-y-10 px-8 py-10 md:px-12 lg:grid-cols-2">
                <ProfileAchievementsCard
                  recentAchievements={profile.recent_achievements}
                  achievementsCount={profile.achievements_count}
                />
                <ProfileFusionsCard
                  topFusions={profile.top_fusions}
                  collectionCount={profile.collection_count}
                />
              </div>

              {/* L'API d'historique ne connaît que le visiteur : ce panneau
                  n'a de sens que sur son propre dossier, comme les trackers. */}
              {isOwnProfile && (
                <div className="px-8 py-10 md:px-12">
                  <GameHistoryPanel />
                </div>
              )}

              {isOwnProfile && (
                <div className="px-8 py-10 md:px-12">
                  <TrackerSyncPanel connections={connections} />
                </div>
              )}

              <div className="px-8 py-6 md:px-12">
                <Link
                  to="/social/dashboard/"
                  className="text-sm font-semibold text-surface-muted underline-offset-4 transition-colors hover:text-surface-text hover:underline"
                >
                  {t('social.profile.back_dashboard', 'Retour au tableau de bord')}
                </Link>
              </div>
            </div>
          </article>
        </div>
      </div>
    </AnimatedPage>
  );
};

export default ProfilePage;
