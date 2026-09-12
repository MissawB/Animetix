import React from 'react';
import { Award } from 'lucide-react';
import { Link } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { ApiAchievement } from '../../../features/social/types/profileTypes';
import { ProfileSectionTitle } from './ProfileSectionTitle';

interface ProfileAchievementsCardProps {
  recentAchievements?: ApiAchievement[];
  achievementsCount?: number;
}

export const ProfileAchievementsCard: React.FC<ProfileAchievementsCardProps> = ({
  recentAchievements,
  achievementsCount,
}) => {
  const { t } = useTranslation();
  const items = recentAchievements ?? [];

  return (
    <section aria-labelledby="profile-achievements">
      <ProfileSectionTitle
        id="profile-achievements"
        title={t('social.profile.recent_achievements', 'Succès récents')}
        count={achievementsCount}
      />
      {items.length > 0 ? (
        <ul className="divide-y divide-surface-text/10">
          {items.map((ach: ApiAchievement, i: number) => (
            <li key={i} className="flex items-start gap-4 py-3.5">
              <Award className="mt-0.5 h-4 w-4 shrink-0 text-warning-ink" aria-hidden />
              <div className="min-w-0">
                <p className="truncate text-sm font-semibold text-surface-text">{ach.name}</p>
                <p className="truncate text-xs text-surface-muted">{ach.description}</p>
              </div>
            </li>
          ))}
        </ul>
      ) : (
        <p className="py-6 text-sm text-surface-muted">
          {t(
            'social.profile.no_achievements',
            'Aucun succès pour l’instant — chaque partie gagnée peut en débloquer un.',
          )}
        </p>
      )}
      <Link
        to="/achievements/"
        className="mt-5 inline-block text-sm font-semibold text-accent-ink underline-offset-4 hover:underline"
      >
        {t('social.profile.view_all_achievements', 'Voir tous les succès')}
      </Link>
    </section>
  );
};
