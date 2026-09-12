import React from 'react';
import { useTranslation } from 'react-i18next';
import { ProfileSectionTitle } from './ProfileSectionTitle';

interface FigureProps {
  value: React.ReactNode;
  label: string;
}

/** Un chiffre du palmarès : le nombre en titrage manga, son libellé en
 *  dessous, en bas de casse. Pas de boîte — les figures se partagent une
 *  ligne et se séparent par un filet. */
const Figure: React.FC<FigureProps> = ({ value, label }) => (
  <div className="px-5 py-2 first:pl-0 last:pr-0">
    <div className="font-manga text-4xl font-black italic leading-none tabular-nums text-surface-text">
      {value}
    </div>
    <div className="mt-2 text-xs text-surface-muted">{label}</div>
  </div>
);

interface ProfileStatsSectionProps {
  totalWins?: number;
  totalGames?: number;
  currentStreak?: number;
  maxStreak?: number;
}

export const ProfileStatsSection: React.FC<ProfileStatsSectionProps> = ({
  totalWins = 0,
  totalGames = 0,
  currentStreak = 0,
  maxStreak = 0,
}) => {
  const { t, i18n } = useTranslation();
  const fmt = (n: number) => n.toLocaleString(i18n.language);
  const winRate = totalGames > 0 ? Math.round((totalWins / totalGames) * 100) : null;

  return (
    <section aria-labelledby="profile-record">
      <ProfileSectionTitle id="profile-record" title={t('social.profile.record', 'Palmarès')} />
      <div className="grid grid-cols-2 gap-y-6 divide-surface-text/10 sm:grid-cols-4 sm:gap-y-0 sm:divide-x">
        <Figure value={fmt(totalWins)} label={t('social.profile.wins', 'victoires')} />
        <Figure value={fmt(totalGames)} label={t('social.profile.games', 'parties jouées')} />
        <Figure
          value={winRate === null ? '—' : `${winRate} %`}
          label={t('social.profile.win_rate', 'de réussite')}
        />
        <Figure
          value={
            <>
              <span>{fmt(currentStreak)}</span>
              <span className="mx-1.5 text-lg font-bold not-italic text-surface-muted">/</span>
              <span className="text-lg font-bold not-italic text-surface-muted">
                {fmt(maxStreak)}
              </span>
            </>
          }
          label={t('social.profile.streak', 'série en cours / record')}
        />
      </div>
    </section>
  );
};
