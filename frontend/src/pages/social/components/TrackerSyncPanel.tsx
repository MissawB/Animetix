import React, { useState } from 'react';
import { RefreshCw } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Modal } from '../../../components/ui/Modal';
import { socialService } from '../../../features/social/services/socialService';
import { TrackerConnection, TrackerLinkSummary } from '../../../features/social/types/profileTypes';
import { ProfileSectionTitle } from './ProfileSectionTitle';

type TrackerName = 'myanimelist' | 'anilist';

const TRACKERS: { name: TrackerName; label: string }[] = [
  { name: 'myanimelist', label: 'MyAnimeList' },
  { name: 'anilist', label: 'AniList' },
];

interface TrackerSyncPanelProps {
  connections: TrackerConnection[] | undefined;
}

/** Œuvres liées pour un tracker donné, affichées sous sa connexion. À ne pas
 *  confondre avec le bouton « Dissocier » du compte au-dessus : celui-ci
 *  délie une œuvre précise de son entrée distante (`unlinkTrackerLink`),
 *  l'autre coupe la connexion au compte tracker tout entier (`unlinkTracker`). */
const TrackerLinkedWorks: React.FC<{
  tracker: TrackerName;
  links: TrackerLinkSummary[] | undefined;
  onUnlink: (mangaId: string, tracker: string) => void;
  isUnlinking: boolean;
}> = ({ tracker, links, onUnlink, isUnlinking }) => {
  const { t } = useTranslation();
  const filtered = links?.filter((link) => link.tracker === tracker) ?? [];

  if (filtered.length === 0) return null;

  return (
    <ul className="mt-3 space-y-1 border-l-2 border-surface-text/10 pl-4">
      {filtered.map((link) => (
        <li key={link.manga_id} className="flex items-center justify-between gap-3 py-1 text-xs">
          <span className="min-w-0 truncate text-surface-text">
            <span className="font-semibold">{link.manga_title}</span>
            {link.remote_title && link.remote_title !== link.manga_title && (
              <span className="text-surface-muted"> ({link.remote_title})</span>
            )}
            {link.remote_progress != null && (
              <span className="text-surface-muted"> · {link.remote_progress} ch.</span>
            )}
          </span>
          <button
            type="button"
            aria-label={t('social.profile.unlink_work_aria', 'Délier {{title}}', {
              title: link.manga_title,
            })}
            onClick={() => onUnlink(link.manga_id, link.tracker)}
            disabled={isUnlinking}
            className="shrink-0 text-xs font-semibold text-accent-ink underline-offset-4 hover:underline disabled:opacity-50"
          >
            {t('social.profile.unlink_work', 'Délier cette œuvre')}
          </button>
        </li>
      ))}
    </ul>
  );
};

export const TrackerSyncPanel: React.FC<TrackerSyncPanelProps> = ({ connections }) => {
  const { t } = useTranslation();
  const queryClient = useQueryClient();

  const [linkingTracker, setLinkingTracker] = useState<TrackerName | null>(null);
  const [trackerUsername, setTrackerUsername] = useState('');
  const [trackerToken, setTrackerToken] = useState('');
  const [linkError, setLinkError] = useState('');

  const linkMutation = useMutation({
    mutationFn: ({
      tracker,
      username,
      token,
    }: {
      tracker: string;
      username: string;
      token: string;
    }) => socialService.linkTracker(tracker, username, token),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['trackerConnections'] });
      setLinkingTracker(null);
      setTrackerUsername('');
      setTrackerToken('');
      setLinkError('');
    },
    onError: (err: unknown) => {
      setLinkError(err instanceof Error ? err.message : 'Failed to link tracker');
    },
  });

  const unlinkMutation = useMutation({
    mutationFn: (tracker: string) => socialService.unlinkTracker(tracker),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['trackerConnections'] });
    },
  });

  const { data: trackerLinks } = useQuery({
    queryKey: ['trackerLinks'],
    queryFn: () => socialService.getTrackerLinks(),
    // Aucun compte tracker connecté = rien à lister ; ne pas émettre l'appel
    // pour la majorité des visiteurs de cette page qui n'ont lié ni MAL ni
    // AniList (le `connection` plus bas ne masque que le rendu).
    enabled: (connections?.length ?? 0) > 0,
  });

  const unlinkLinkMutation = useMutation({
    mutationFn: ({ mangaId, tracker }: { mangaId: string; tracker: string }) =>
      socialService.unlinkTrackerLink(mangaId, tracker),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['trackerLinks'] });
    },
  });

  const handleLinkSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!trackerUsername || !trackerToken || !linkingTracker) return;
    linkMutation.mutate({
      tracker: linkingTracker,
      username: trackerUsername,
      token: trackerToken,
    });
  };

  const linkingLabel = TRACKERS.find((tr) => tr.name === linkingTracker)?.label ?? '';

  return (
    <section aria-labelledby="profile-trackers">
      <ProfileSectionTitle
        id="profile-trackers"
        title={t('social.profile.tracker_sync', 'Synchronisation des trackers')}
        aside={t('social.profile.only_you', 'visible par vous seul')}
      />
      <p className="mb-2 max-w-prose text-sm text-surface-muted">
        {t(
          'social.profile.tracker_desc',
          'Associez vos comptes pour synchroniser automatiquement votre progression de lecture de mangas.',
        )}
      </p>

      <ul className="divide-y divide-surface-text/10">
        {TRACKERS.map(({ name, label }) => {
          const connection = connections?.find((c) => c.tracker === name);
          const linkedCount = trackerLinks?.filter((l) => l.tracker === name).length ?? 0;
          return (
            <li key={name} className="py-4">
              <div className="flex flex-wrap items-center gap-x-6 gap-y-2">
                <span className="basis-full shrink-0 font-manga text-sm font-black uppercase italic tracking-wide text-surface-text sm:basis-32">
                  {label}
                </span>
                <span className="min-w-0 flex-1 basis-52 text-sm">
                  {connection ? (
                    <>
                      <span className="text-surface-muted">
                        {t('social.profile.user_label', 'Utilisateur')}{' '}
                      </span>
                      <span className="font-semibold text-surface-text">{connection.username}</span>
                      {linkedCount > 0 && (
                        <span className="text-surface-muted">
                          {' · '}
                          {t('social.profile.linked_works', '{{count}} œuvres liées', {
                            count: linkedCount,
                          })}
                        </span>
                      )}
                    </>
                  ) : (
                    <span className="text-surface-muted">
                      {t('social.profile.not_connected', 'Non connecté')}
                      <span className="hidden sm:inline">
                        {' — '}
                        {name === 'myanimelist'
                          ? t(
                              'social.profile.mal_hint',
                              'met votre liste MAL à jour au fil de vos lectures.',
                            )
                          : t(
                              'social.profile.anilist_hint',
                              'met votre liste AniList à jour automatiquement.',
                            )}
                      </span>
                    </span>
                  )}
                </span>
                {connection ? (
                  <button
                    type="button"
                    onClick={() => unlinkMutation.mutate(name)}
                    disabled={unlinkMutation.isPending}
                    className="shrink-0 rounded-lg border border-surface-text/15 px-3.5 py-1.5 text-xs font-semibold text-accent-ink transition-colors hover:border-accent-ink disabled:opacity-50"
                  >
                    {t('social.profile.unlink', 'Dissocier')}
                  </button>
                ) : (
                  <button
                    type="button"
                    onClick={() => setLinkingTracker(name)}
                    className="shrink-0 rounded-lg bg-surface-text px-3.5 py-1.5 text-xs font-semibold text-surface-bg transition-colors hover:bg-shu hover:text-on-accent"
                  >
                    {name === 'myanimelist'
                      ? t('social.profile.link_mal', 'Associer MAL')
                      : t('social.profile.link_anilist', 'Associer AniList')}
                  </button>
                )}
              </div>
              {connection && (
                <TrackerLinkedWorks
                  tracker={name}
                  links={trackerLinks}
                  onUnlink={(mangaId, tracker) => unlinkLinkMutation.mutate({ mangaId, tracker })}
                  isUnlinking={unlinkLinkMutation.isPending}
                />
              )}
            </li>
          );
        })}
      </ul>

      <Modal
        isOpen={Boolean(linkingTracker)}
        onClose={() => setLinkingTracker(null)}
        title={
          <span className="font-manga text-sm font-black uppercase italic tracking-wide text-surface-text">
            {t('social.profile.link_tracker', 'Associer')} {linkingLabel}
          </span>
        }
        size="md"
        contentClassName="bg-surface-card border border-surface-text/10 rounded-2xl shadow-2xl"
      >
        <form onSubmit={handleLinkSubmit} className="space-y-4">
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <div className="flex flex-col gap-1.5">
              <label htmlFor="tracker-username" className="text-xs font-semibold text-surface-text">
                {t('social.profile.username_label', "Nom d'utilisateur")}
              </label>
              <input
                id="tracker-username"
                type="text"
                aria-label={t('social.profile.username_label', "Nom d'utilisateur")}
                value={trackerUsername}
                onChange={(e) => setTrackerUsername(e.target.value)}
                required
                placeholder="Ex : OtakuMaster"
                className="rounded-lg border border-surface-text/15 bg-surface-bg px-3.5 py-2.5 text-sm text-surface-text outline-none transition-colors focus:border-shu"
              />
            </div>
            <div className="flex flex-col gap-1.5">
              <label htmlFor="tracker-token" className="text-xs font-semibold text-surface-text">
                {t('social.profile.token_label', "Jeton d'accès (Access Token)")}
              </label>
              <input
                id="tracker-token"
                type="password"
                aria-label={t('social.profile.token_label', "Jeton d'accès")}
                value={trackerToken}
                onChange={(e) => setTrackerToken(e.target.value)}
                required
                placeholder={t('social.profile.token_placeholder', 'Entrez votre jeton API')}
                className="rounded-lg border border-surface-text/15 bg-surface-bg px-3.5 py-2.5 text-sm text-surface-text outline-none transition-colors focus:border-shu"
              />
            </div>
          </div>
          {linkError && <p className="text-xs font-semibold text-accent-ink">{linkError}</p>}
          <button
            type="submit"
            disabled={linkMutation.isPending}
            className="flex w-full items-center justify-center gap-2 rounded-lg bg-surface-text py-2.5 text-sm font-semibold text-surface-bg transition-colors hover:bg-shu hover:text-on-accent disabled:opacity-50"
          >
            {linkMutation.isPending ? (
              <RefreshCw className="h-4 w-4 animate-spin" />
            ) : (
              t('social.profile.save_connection', 'Enregistrer la connexion')
            )}
          </button>
        </form>
      </Modal>
    </section>
  );
};
