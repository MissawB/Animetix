import React, { useEffect, useMemo } from 'react';
import { Link } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { Notification } from '../../types';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { apiClient } from '../../utils/apiClient';
import { CardSkeleton } from '../../components/ui/Skeleton';
import { useNotificationStore } from '../../store/notificationStore';

/** Un glyphe par nature d'entrée — la marge du journal dit d'un coup d'œil
 *  ce qui est arrivé, sans icône générique. Clés = `Notification.TYPES`. */
const GLYPHS: Record<string, string> = {
  achievement: '功',
  duel: '闘',
  social: '会',
  system: '報',
  info: '知',
};

interface DayGroup {
  key: string;
  label: string;
  items: Notification[];
}

const startOfDay = (d: Date) => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();

/** Regroupe par jour, du plus récent au plus ancien : « Aujourd'hui »,
 *  « Hier », puis la date en toutes lettres. */
const groupByDay = (
  items: Notification[],
  t: (key: string, def: string) => string,
  locale: string,
  now = new Date(),
): DayGroup[] => {
  const today = startOfDay(now);
  const oneDay = 24 * 3600 * 1000;
  const dateFmt = new Intl.DateTimeFormat(locale, { day: 'numeric', month: 'long' });
  const groups = new Map<string, DayGroup>();
  for (const n of items) {
    const day = startOfDay(new Date(n.created_at));
    const key = String(day);
    if (!groups.has(key)) {
      const label =
        day === today
          ? t('social.notifications.today', 'Aujourd’hui')
          : day === today - oneDay
            ? t('social.notifications.yesterday', 'Hier')
            : dateFmt.format(new Date(day));
      groups.set(key, { key, label, items: [] });
    }
    groups.get(key)!.items.push(n);
  }
  return [...groups.values()].sort((a, b) => Number(b.key) - Number(a.key));
};

const NotificationsPage: React.FC = () => {
  const { t, i18n } = useTranslation();
  const queryClient = useQueryClient();
  const { clearUnread } = useNotificationStore();

  const { data: notifications, isLoading } = useQuery<Notification[]>({
    queryKey: ['notifications'],
    queryFn: () => apiClient('/api/v1/social/notifications/'),
  });

  const markAllReadMutation = useMutation({
    mutationFn: () => apiClient('/api/v1/social/notifications/', { method: 'POST' }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['notifications'] });
      clearUnread();
    },
  });

  useEffect(() => {
    const handleNewNotification = () => {
      queryClient.invalidateQueries({ queryKey: ['notifications'] });
    };

    window.addEventListener('animetix:new_notification', handleNewNotification);
    return () => {
      window.removeEventListener('animetix:new_notification', handleNewNotification);
    };
  }, [queryClient]);

  const groups = useMemo(
    () => groupByDay(notifications ?? [], t, i18n.language),
    [notifications, t, i18n.language],
  );
  const unreadCount = notifications?.filter((n) => !n.is_read).length ?? 0;
  const timeFmt = new Intl.DateTimeFormat(i18n.language, { hour: '2-digit', minute: '2-digit' });

  if (isLoading)
    return (
      <div className="min-h-screen w-full bg-surface-bg pt-20">
        <div className="mx-auto max-w-3xl px-6 py-16">
          <CardSkeleton />
          <div className="mt-6 space-y-6">
            <CardSkeleton />
            <CardSkeleton />
          </div>
        </div>
      </div>
    );

  return (
    <div className="min-h-screen w-full bg-surface-bg pt-20 text-surface-text">
      <div className="mx-auto max-w-3xl px-6 py-16">
        <header className="relative mb-10">
          <div
            className="explore-halftone pointer-events-none absolute -inset-x-6 -top-10 h-40"
            aria-hidden
          />
          <div className="relative flex flex-wrap items-end justify-between gap-x-6 gap-y-4">
            <div className="flex items-center gap-4">
              <span className="explore-stamp -rotate-2 text-base" aria-hidden>
                報
              </span>
              <div>
                <h1 className="font-manga text-4xl font-black uppercase italic leading-none tracking-tighter text-surface-text md:text-5xl">
                  {t('social.notifications.title', 'Notifications')}
                </h1>
                <p className="mt-2 text-sm text-surface-muted">
                  {unreadCount === 0
                    ? t('social.notifications.all_read', 'Tout est lu')
                    : unreadCount === 1
                      ? t('social.notifications.unread_one', '1 non lue')
                      : t('social.notifications.unread_other', '{{count}} non lues', {
                          count: unreadCount,
                        })}
                </p>
              </div>
            </div>
            {unreadCount > 0 && (
              <button
                type="button"
                className="text-sm font-semibold text-accent-ink underline-offset-4 hover:underline focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-warning-ink disabled:opacity-50"
                onClick={() => markAllReadMutation.mutate()}
                disabled={markAllReadMutation.isPending}
              >
                {t('social.notifications.mark_all_read', 'Tout marquer comme lu')}
              </button>
            )}
          </div>
          <span className="relative mt-6 block h-px bg-surface-text/10" aria-hidden />
        </header>

        {groups.length === 0 ? (
          <div className="py-16">
            <p className="font-manga text-2xl font-black uppercase italic tracking-tight text-surface-text">
              {t('social.notifications.empty_title', 'Rien de nouveau')}
            </p>
            <p className="mt-2 max-w-prose text-sm text-surface-muted">
              {t(
                'social.notifications.empty_hint',
                'Succès débloqués, défis reçus et réponses de la communauté arriveront ici.',
              )}
            </p>
            <Link
              to="/games/hub/"
              className="mt-6 inline-block text-sm font-semibold text-accent-ink underline-offset-4 hover:underline"
            >
              {t('social.notifications.empty_cta', 'Lancer une partie')}
            </Link>
          </div>
        ) : (
          <div className="space-y-10">
            {groups.map((group) => (
              <section key={group.key} aria-labelledby={`day-${group.key}`}>
                <h2
                  id={`day-${group.key}`}
                  className="mb-2 flex items-center gap-3 font-manga text-base font-black italic tracking-tight text-surface-text"
                >
                  <span className="h-3.5 w-1 flex-none bg-shu" aria-hidden />
                  {group.label}
                  <span className="h-px flex-1 bg-surface-text/10" aria-hidden />
                </h2>
                <ul className="divide-y divide-surface-text/10">
                  {group.items.map((n) => {
                    const row = (
                      <>
                        <span className="grid h-6 w-3 shrink-0 place-items-center" aria-hidden>
                          {!n.is_read && <span className="h-2 w-2 rounded-full bg-shu" />}
                        </span>
                        <span
                          className="font-manga w-7 shrink-0 text-center text-xl font-black leading-6 text-surface-muted"
                          aria-hidden
                        >
                          {GLYPHS[n.notification_type] ?? GLYPHS.info}
                        </span>
                        <span className="min-w-0 flex-1">
                          <span
                            className={`block text-sm ${n.is_read ? 'font-medium' : 'font-bold'} text-surface-text`}
                          >
                            {n.title}
                          </span>
                          {n.message && (
                            <span className="mt-0.5 block text-sm text-surface-muted">
                              {n.message}
                            </span>
                          )}
                        </span>
                        <time
                          dateTime={n.created_at}
                          className="shrink-0 pt-0.5 text-xs tabular-nums text-surface-muted"
                        >
                          {timeFmt.format(new Date(n.created_at))}
                        </time>
                      </>
                    );
                    const rowClass = `flex items-start gap-3 py-3.5 ${
                      n.is_read ? '' : '-mx-3 rounded-lg bg-surface-card px-3'
                    }`;
                    return (
                      <li key={n.id}>
                        {n.link ? (
                          <Link
                            to={n.link}
                            className={`${rowClass} no-underline transition-colors hover:bg-surface-text/[0.04] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-warning-ink`}
                          >
                            {row}
                          </Link>
                        ) : (
                          <div className={rowClass}>{row}</div>
                        )}
                      </li>
                    );
                  })}
                </ul>
              </section>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};

export default NotificationsPage;
