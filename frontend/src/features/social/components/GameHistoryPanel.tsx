import React from 'react';
import { useQuery } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { Check, X } from 'lucide-react';
import { socialService } from '../services/socialService';
import { ProfileSectionTitle } from '../../../pages/social/components/ProfileSectionTitle';

interface GameSession {
  id: number;
  game_mode: string;
  media_type: string;
  target_item: string;
  was_won: boolean;
  history: Record<string, unknown>[];
  created_at: string;
}

const HISTORY_LIMIT = 10;

/** Dix dernières parties du VISITEUR connecté — l'API ne sait rien du profil
 *  consulté (`GameplaySessionListView` filtre sur `request.user`). La page ne
 *  monte donc ce panneau que sur son propre profil. */
export const GameHistoryPanel: React.FC = () => {
  const { t, i18n } = useTranslation();
  const {
    data: sessions,
    isLoading,
    isError,
  } = useQuery<GameSession[]>({
    queryKey: ['gameplay-history'],
    queryFn: () => socialService.getGameplayHistory(HISTORY_LIMIT),
  });

  const title = (
    <ProfileSectionTitle
      id="profile-history"
      title={t('social.profile.game_history', 'Historique de jeu')}
      aside={t('social.profile.only_you', 'visible par vous seul')}
    />
  );

  if (isLoading) {
    return (
      <section aria-labelledby="profile-history">
        {title}
        <div className="h-40 animate-pulse rounded-lg bg-surface-text/5" />
      </section>
    );
  }

  if (isError || !sessions) {
    return (
      <section aria-labelledby="profile-history">
        {title}
        <p className="py-6 text-sm text-surface-muted">
          {t(
            'social.profile.history_error',
            'Impossible de charger l’historique — recharge la page pour réessayer.',
          )}
        </p>
      </section>
    );
  }

  const dateFmt = new Intl.DateTimeFormat(i18n.language, { day: 'numeric', month: 'short' });

  return (
    <section aria-labelledby="profile-history">
      {title}
      {sessions.length === 0 ? (
        <p className="py-6 text-sm text-surface-muted">
          {t('social.profile.no_games', 'Aucune partie jouée récemment.')}
        </p>
      ) : (
        <ul className="max-h-[400px] divide-y divide-surface-text/10 overflow-y-auto pr-1">
          {sessions.map((session) => {
            const turns = session.history?.length || 0;
            return (
              <li
                key={session.id}
                className="flex flex-wrap items-center gap-x-4 gap-y-1 py-3 text-sm text-surface-text"
              >
                <span
                  className={`grid h-7 w-7 shrink-0 place-items-center rounded-md ${
                    session.was_won
                      ? 'bg-warning-ink/15 text-warning-ink'
                      : 'bg-shu/10 text-accent-ink'
                  }`}
                  aria-label={
                    session.was_won
                      ? t('social.profile.won', 'Gagnée')
                      : t('social.profile.lost', 'Perdue')
                  }
                  role="img"
                >
                  {session.was_won ? <Check className="h-4 w-4" /> : <X className="h-4 w-4" />}
                </span>
                <span className="w-24 shrink-0 truncate font-manga text-xs font-black uppercase italic tracking-wide">
                  {session.game_mode}
                </span>
                <span className="min-w-0 basis-full truncate pl-11 sm:flex-1 sm:basis-40 sm:pl-0">
                  <span className="font-semibold">{session.target_item}</span>
                  <span className="text-surface-muted"> · {session.media_type}</span>
                </span>
                <span className="flex w-full gap-4 pl-11 text-xs tabular-nums text-surface-muted sm:w-auto sm:pl-0">
                  <span>{t('social.profile.turns', '{{count}} tours', { count: turns })}</span>
                  <time dateTime={session.created_at} className="sm:w-16 sm:text-right">
                    {dateFmt.format(new Date(session.created_at))}
                  </time>
                </span>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
};
