import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { useMutation } from '@tanstack/react-query';
import { AnimatedPage } from '../../components/ui/AnimatedPage';
import { useAuthStore } from '../../store/authStore';
import { useSocialDashboard } from '../../features/social/hooks/useSocialDashboard';
import { socialService } from '../../features/social/services/socialService';
import type { Friendship, User } from '../../types';

/**
 * Ensemble — la page du groupe (会) : les gens, puis les endroits où l'on se
 * retrouve.
 *
 * Elle remplace trois pages qui affichaient les mêmes abonnements / abonnés
 * avec le même hook : `/social/dashboard/` (cinq cartes « Nexus Cognitive
 * Suite »), `/social/hub/` (« HUB SOCIAL », public dans le sitemap alors qu'il
 * faut un compte, avec la recherche d'un pseudo) et `/social/friends/`
 * (« MON RÉSEAU »). Les deux dernières répondent 410. La recherche d'un pseudo
 * vit ici ; les destinations listées sont celles qui existent vraiment.
 */

const prose = 'text-[17px] leading-[1.65] text-surface-text max-w-[62ch]';
const sectionTitle =
  'font-manga font-black italic uppercase tracking-tight text-xl md:text-2xl text-surface-text';
const inlineLink = 'text-accent-ink underline underline-offset-4 decoration-1';
const primaryButton =
  'inline-flex items-center justify-center rounded-[2px] bg-shu px-5 py-2.5 font-manga text-sm font-black uppercase italic text-on-accent hover:bg-shu-bright focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent-ink disabled:cursor-not-allowed disabled:opacity-50';
const wordButton =
  'text-accent-ink underline underline-offset-4 decoration-1 hover:text-surface-text disabled:cursor-not-allowed disabled:opacity-50';
const field =
  'w-full border-0 border-b-[3px] border-surface-text bg-transparent px-1 py-2 text-[17px] text-surface-text placeholder:text-surface-muted focus:border-accent-ink focus:outline-none';

type Found = User & { is_following: boolean };

const SocialDashboard: React.FC = () => {
  const { t } = useTranslation();
  const user = useAuthStore((s) => s.user);
  const { data, isLoading, isError, toggleFollow } = useSocialDashboard({ enabled: Boolean(user) });

  const [query, setQuery] = useState('');
  const [found, setFound] = useState<Found[] | null>(null);
  const search = useMutation({
    mutationFn: (q: string) => socialService.searchUsers(q),
    onSuccess: (results) => setFound(results),
  });

  const follow = (id: number) => {
    toggleFollow(id, {
      onSuccess: () =>
        setFound((prev) =>
          prev
            ? prev.map((u) => (u.id === id ? { ...u, is_following: !u.is_following } : u))
            : prev,
        ),
    });
  };

  const followingIds = new Set((data?.following ?? []).map((f) => f.to_user));

  const places: { to: string; name: string; what: string }[] = [
    {
      to: '/leaderboard/',
      name: t('social.together.places.leaderboard', 'Le classement'),
      what: t(
        'social.together.places.leaderboard_what',
        'les meilleurs scores, tous jeux confondus',
      ),
    },
    {
      to: '/clubs/',
      name: t('social.together.places.clubs', 'Les clubs'),
      what: t(
        'social.together.places.clubs_what',
        'une communauté autour d’un univers, à rejoindre ou à fonder',
      ),
    },
    {
      to: '/social/feed/',
      name: t('social.together.places.feed', 'Le fil'),
      what: t('social.together.places.feed_what', 'les créations publiées par tout le monde'),
    },
    {
      to: '/achievements/',
      name: t('social.together.places.achievements', 'Les hauts faits'),
      what: t('social.together.places.achievements_what', 'ce que vous avez débloqué'),
    },
    {
      to: '/social/collection/',
      name: t('social.together.places.collection', 'Ma collection'),
      what: t('social.together.places.collection_what', 'vos fusions et vos favoris'),
    },
    {
      to: '/notifications/',
      name: t('social.together.places.notifications', 'Notifications'),
      what: t('social.together.places.notifications_what', 'ce qui vous concerne, daté'),
    },
  ];

  const personRow = (f: Friendship, action?: React.ReactNode, note?: string) => (
    <li
      key={f.id}
      className="flex items-baseline justify-between gap-4 border-b border-dotted border-surface-text/40 py-2.5"
    >
      <span className="min-w-0">
        <Link
          to={`/profile/${f.username}/`}
          className="font-semibold text-surface-text no-underline hover:text-accent-ink"
        >
          {f.username}
        </Link>
        <span className="ml-2 text-surface-muted">
          {t('social.together.level', 'niveau {{level}}', { level: f.level })}
          {note ? `, ${note}` : ''}
        </span>
      </span>
      {action}
    </li>
  );

  return (
    <AnimatedPage>
      <div className="min-h-[calc(100vh-64px)] bg-surface-bg text-surface-text">
        <div className="max-w-5xl mx-auto px-6 py-14 md:py-20">
          <header className="mb-12">
            <div className="flex items-start gap-4">
              <span className="explore-stamp -rotate-2 mt-2 shrink-0" aria-hidden>
                会
              </span>
              <h1 className="font-manga font-black italic uppercase tracking-tighter text-4xl md:text-5xl lg:text-6xl leading-[0.95] max-w-[18ch] text-surface-text">
                {t('social.together.title', 'Ensemble.')}
              </h1>
            </div>
            <p
              className={`mt-6 ${prose} text-lg md:text-xl leading-[1.55] text-surface-muted font-medium`}
            >
              {t(
                'social.together.intro',
                'Ceux que vous suivez, ceux qui vous suivent, et les endroits où l’on se retrouve.',
              )}
            </p>
          </header>

          <div className="space-y-14">
            <section aria-labelledby="together-find">
              <h2 id="together-find" className={sectionTitle}>
                {t('social.together.find.heading', 'Trouver quelqu’un')}
              </h2>
              {!user ? (
                <p className={`mt-4 ${prose}`}>
                  <Link to="/auth/login/" className={inlineLink}>
                    {t('social.together.login', 'Connectez-vous')}
                  </Link>{' '}
                  {t(
                    'social.together.find.login_end',
                    'pour chercher un pseudo et suivre quelqu’un.',
                  )}
                </p>
              ) : (
                <>
                  <form
                    onSubmit={(e) => {
                      e.preventDefault();
                      if (query.trim().length >= 2) search.mutate(query.trim());
                    }}
                    className="mt-4 flex max-w-xl flex-col gap-3 sm:flex-row sm:items-end"
                  >
                    <label id="together-query-label" htmlFor="together-query" className="sr-only">
                      {t('social.together.find.label', 'Pseudo')}
                    </label>
                    <input
                      id="together-query"
                      aria-labelledby="together-query-label"
                      type="search"
                      value={query}
                      onChange={(e) => setQuery(e.target.value)}
                      placeholder={t('social.together.find.placeholder', 'Un pseudo…')}
                      className={field}
                    />
                    <button type="submit" className={primaryButton} disabled={search.isPending}>
                      {t('social.together.find.cta', 'Chercher')}
                    </button>
                  </form>
                  {search.isError && (
                    <p className={`mt-4 ${prose}`} role="alert">
                      {t('social.together.find.error', 'La recherche a échoué. Réessayez.')}
                    </p>
                  )}
                  {found && found.length === 0 && (
                    <p className={`mt-4 ${prose} text-surface-muted`}>
                      {t('social.together.find.none', 'Personne à ce pseudo.')}
                    </p>
                  )}
                  {found && found.length > 0 && (
                    <ul className="mt-4 max-w-3xl border-t-2 border-surface-text text-[15px] leading-snug">
                      {found.map((u) => (
                        <li
                          key={u.id}
                          className="flex items-baseline justify-between gap-4 border-b border-dotted border-surface-text/40 py-2.5"
                        >
                          <span>
                            <Link
                              to={`/profile/${u.username}/`}
                              className="font-semibold text-surface-text no-underline hover:text-accent-ink"
                            >
                              {u.username}
                            </Link>
                            {u.level != null && (
                              <span className="ml-2 text-surface-muted">
                                {t('social.together.level', 'niveau {{level}}', { level: u.level })}
                              </span>
                            )}
                          </span>
                          <button type="button" className={wordButton} onClick={() => follow(u.id)}>
                            {u.is_following
                              ? t('social.together.unfollow', 'Ne plus suivre')
                              : t('social.together.follow', 'Suivre')}
                          </button>
                        </li>
                      ))}
                    </ul>
                  )}
                </>
              )}
            </section>

            <section aria-labelledby="together-links">
              <h2 id="together-links" className={sectionTitle}>
                {t('social.together.links.heading', 'Vos liens')}
              </h2>
              {!user ? (
                <p className={`mt-4 ${prose}`}>
                  <Link to="/auth/login/" className={inlineLink}>
                    {t('social.together.login', 'Connectez-vous')}
                  </Link>{' '}
                  {t(
                    'social.together.links.login_end',
                    'pour voir qui vous suivez et qui vous suit.',
                  )}
                </p>
              ) : isLoading ? (
                <p className="mt-4 text-[15px] text-surface-muted">
                  {t('social.together.links.loading', 'Lecture de vos liens…')}
                </p>
              ) : isError || !data ? (
                <p className={`mt-4 ${prose}`}>
                  {t(
                    'social.together.links.error',
                    'Vos liens n’ont pas pu être lus. Rechargez la page.',
                  )}
                </p>
              ) : (
                <div className="mt-4 grid gap-10 md:grid-cols-2">
                  <div>
                    <h3 className="text-[15px] font-semibold">
                      {t('social.together.links.following', 'Vous suivez ({{count}})', {
                        count: data.following.length,
                      })}
                    </h3>
                    {data.following.length === 0 ? (
                      <p className="mt-2 text-[15px] text-surface-muted">
                        {t(
                          'social.together.links.no_following',
                          'Personne encore. Cherchez un pseudo ci-dessus, ou jouez un duel.',
                        )}
                      </p>
                    ) : (
                      <ul className="mt-2 border-t-2 border-surface-text text-[15px] leading-snug">
                        {data.following.map((f) =>
                          personRow(
                            f,
                            <button
                              type="button"
                              className={wordButton}
                              onClick={() => toggleFollow(f.to_user)}
                            >
                              {t('social.together.unfollow', 'Ne plus suivre')}
                            </button>,
                          ),
                        )}
                      </ul>
                    )}
                  </div>
                  <div>
                    <h3 className="text-[15px] font-semibold">
                      {t('social.together.links.followers', 'Vous suivent ({{count}})', {
                        count: data.followers.length,
                      })}
                    </h3>
                    {data.followers.length === 0 ? (
                      <p className="mt-2 text-[15px] text-surface-muted">
                        {t('social.together.links.no_followers', 'Personne encore.')}
                      </p>
                    ) : (
                      <ul className="mt-2 border-t-2 border-surface-text text-[15px] leading-snug">
                        {data.followers.map((f) =>
                          personRow(
                            f,
                            followingIds.has(f.to_user) ? undefined : (
                              <button
                                type="button"
                                className={wordButton}
                                onClick={() => toggleFollow(f.to_user)}
                              >
                                {t('social.together.follow_back', 'Suivre en retour')}
                              </button>
                            ),
                            t('social.together.follows_you', 'vous suit'),
                          ),
                        )}
                      </ul>
                    )}
                  </div>
                </div>
              )}
            </section>

            <section aria-labelledby="together-places">
              <h2 id="together-places" className={sectionTitle}>
                {t('social.together.places.heading', 'Où l’on se retrouve')}
              </h2>
              <dl className="mt-4 max-w-3xl border-t-2 border-surface-text text-[15px] leading-snug">
                {places.map((p) => (
                  <div
                    key={p.to}
                    className="border-b border-dotted border-surface-text/40 py-2.5 sm:grid sm:grid-cols-[minmax(0,1fr)_minmax(0,1.6fr)] sm:gap-x-6"
                  >
                    <dt className="font-semibold">
                      <Link
                        to={p.to}
                        className="text-surface-text no-underline hover:text-accent-ink"
                      >
                        {p.name}
                      </Link>
                    </dt>
                    <dd className="mt-0.5 text-surface-muted sm:mt-0">{p.what}</dd>
                  </div>
                ))}
              </dl>
            </section>
          </div>
        </div>
      </div>
    </AnimatedPage>
  );
};

export default SocialDashboard;
