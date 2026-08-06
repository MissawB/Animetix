import React from 'react';
import { Link } from 'react-router-dom';
import { Users, UserMinus, UserPlus, Search, Heart, ArrowLeft } from 'lucide-react';
import { useSocialDashboard } from '../../features/social/hooks/useSocialDashboard';
import { Button } from '../../components/ui/Button';
import { AnimatedPage } from '../../components/ui/AnimatedPage';
import { CardSkeleton } from '../../components/ui/Skeleton';
import { useTranslation } from 'react-i18next';
import { Friendship } from '../../types';

const FriendCard: React.FC<{
  friend: Friendship;
  type: 'following' | 'follower';
  onUnfollow?: (userId: number) => void;
}> = ({ friend, type, onUnfollow }) => {
  const { t } = useTranslation();
  return (
    <div className="group flex items-center justify-between rounded-2xl border border-surface-text/10 bg-surface-card p-5 transition-colors hover:border-surface-text/20">
      <Link
        to={`/profile/${friend.username}/`}
        className="flex min-w-0 flex-1 items-center gap-4 text-current no-underline"
      >
        <div className="flex h-14 w-14 shrink-0 items-center justify-center rounded-2xl bg-shu/15 text-xl font-black italic text-accent-ink transition-transform group-hover:scale-110">
          {friend.username[0].toUpperCase()}
        </div>
        <div className="min-w-0">
          <div className="truncate text-lg font-black text-surface-text">{friend.username}</div>
          <div className="text-[10px] font-black uppercase tracking-widest text-surface-muted">
            {t('social.friends.level_since', 'Niveau {{level}} • Depuis {{date}}', {
              level: friend.level,
              date: new Date(friend.created_at).toLocaleDateString('fr-FR', {
                month: 'short',
                year: 'numeric',
              }),
            })}
          </div>
        </div>
      </Link>
      {type === 'following' && onUnfollow && (
        <Button
          variant="danger"
          size="sm"
          className="ml-4 shrink-0 rounded-full px-4 opacity-0 transition-opacity group-hover:opacity-100 !bg-shu hover:!bg-[#c93a24] !text-on-accent"
          onClick={() => onUnfollow(friend.to_user)}
        >
          <UserMinus className="w-4 h-4" /> Unfollow
        </Button>
      )}
    </div>
  );
};

const FriendsPage: React.FC = () => {
  const { t } = useTranslation();
  const { data, isLoading, isError, toggleFollow } = useSocialDashboard();

  if (isLoading)
    return (
      <div className="min-h-screen bg-surface-bg max-w-5xl mx-auto px-6 py-16 space-y-12">
        <div className="space-y-4">
          <CardSkeleton />
          <CardSkeleton />
          <CardSkeleton />
        </div>
      </div>
    );

  if (isError || !data)
    return (
      <div className="min-h-screen bg-surface-bg text-center py-20 text-accent-ink font-bold">
        {t('common.error')}
      </div>
    );

  return (
    <AnimatedPage>
      <div className="min-h-screen w-full bg-surface-bg pt-20 text-surface-text">
        <div className="max-w-5xl mx-auto px-6 py-16">
          {/* Header */}
          <header className="relative mb-16">
            <div
              className="explore-halftone pointer-events-none absolute -inset-x-6 -top-12 h-48"
              aria-hidden
            />
            <Link
              to="/social/dashboard/"
              className="relative inline-flex items-center gap-2 text-xs font-black uppercase tracking-widest text-surface-muted hover:text-surface-text transition-colors mb-8 no-underline"
            >
              <ArrowLeft className="w-4 h-4" />{' '}
              {t('social.friends.back_to_dashboard', 'Retour au Dashboard')}
            </Link>
            <div className="relative flex items-center gap-3">
              <span className="explore-stamp -rotate-2" aria-hidden>
                友
              </span>
              <span className="text-[10px] font-black uppercase tracking-[0.3em] text-accent-ink">
                Nexus social · Réseau
              </span>
            </div>
            <h1 className="font-manga relative mt-4 text-5xl md:text-7xl font-black italic tracking-tighter uppercase text-surface-text">
              {t('social.friends.title_my', 'MON')}{' '}
              <span className="text-accent-ink">{t('social.friends.title_network', 'RÉSEAU')}</span>
            </h1>
            <p className="relative mt-4 text-base font-medium text-surface-muted uppercase tracking-[0.2em]">
              {t('social.friends.subtitle', 'Gérez vos abonnements et vos abonnés.')}
            </p>
          </header>

          {/* Stats */}
          <div className="grid grid-cols-2 gap-6 mb-16">
            <div className="rounded-2xl border border-surface-text/10 bg-surface-card px-6 py-8 text-center">
              <Users className="mx-auto mb-4 h-10 w-10 text-warning-ink" />
              <div className="font-manga text-4xl font-black italic text-warning-ink">
                {data.following.length}
              </div>
              <div className="mt-2 text-[10px] font-black uppercase tracking-widest text-surface-muted">
                {t('social.friends.following', 'Abonnements')}
              </div>
            </div>
            <div className="rounded-2xl border border-surface-text/10 bg-surface-card px-6 py-8 text-center">
              <Heart className="mx-auto mb-4 h-10 w-10 text-accent-ink" />
              <div className="font-manga text-4xl font-black italic text-accent-ink">
                {data.followers.length}
              </div>
              <div className="mt-2 text-[10px] font-black uppercase tracking-widest text-surface-muted">
                {t('social.friends.followers', 'Abonnés')}
              </div>
            </div>
          </div>

          {/* Following */}
          <section className="mb-16">
            <h2 className="mb-8 flex items-center gap-2 px-4 text-xs font-black uppercase tracking-[0.3em] text-surface-muted">
              <UserPlus className="w-4 h-4 text-warning-ink" />{' '}
              {t('social.friends.following_count', 'Abonnements ({{count}})', {
                count: data.following.length,
              })}
            </h2>
            <div className="space-y-4">
              {data.following.map((f: Friendship) => (
                <FriendCard key={f.id} friend={f} type="following" onUnfollow={toggleFollow} />
              ))}
              {data.following.length === 0 && (
                <div className="rounded-2xl border border-dashed border-surface-text/15 py-16 text-center">
                  <Search className="mx-auto mb-4 h-16 w-16 text-surface-muted/30" />
                  <p className="font-manga text-lg font-black italic uppercase text-surface-muted">
                    {t('social.friends.no_following', "Vous ne suivez personne pour l'instant.")}
                  </p>
                  <p className="mt-2 text-xs text-surface-muted">
                    {t(
                      'social.friends.no_following_desc',
                      "Explorez les profils et commencez à suivre d'autres joueurs !",
                    )}
                  </p>
                </div>
              )}
            </div>
          </section>

          {/* Followers */}
          <section>
            <h2 className="mb-8 flex items-center gap-2 px-4 text-xs font-black uppercase tracking-[0.3em] text-surface-muted">
              <Heart className="w-4 h-4 text-accent-ink" />{' '}
              {t('social.friends.followers_count', 'Abonnés ({{count}})', {
                count: data.followers.length,
              })}
            </h2>
            <div className="space-y-4">
              {data.followers.map((f: Friendship) => (
                <FriendCard key={f.id} friend={f} type="follower" />
              ))}
              {data.followers.length === 0 && (
                <div className="rounded-2xl border border-dashed border-surface-text/15 py-16 text-center">
                  <Users className="mx-auto mb-4 h-16 w-16 text-surface-muted/30" />
                  <p className="font-manga text-lg font-black italic uppercase text-surface-muted">
                    {t('social.friends.no_followers', "Pas encore d'abonnés.")}
                  </p>
                  <p className="mt-2 text-xs text-surface-muted">
                    {t(
                      'social.friends.no_followers_desc',
                      'Jouez, créez des fusions et grimpez le classement pour attirer des abonnés !',
                    )}
                  </p>
                </div>
              )}
            </div>
          </section>
        </div>
      </div>
    </AnimatedPage>
  );
};

export default FriendsPage;
