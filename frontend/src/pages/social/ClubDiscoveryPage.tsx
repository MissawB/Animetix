import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { apiClient } from '../../utils/apiClient';
import { socialService } from '../../features/social/services/socialService';
import { useAuthStore } from '../../store/authStore';

/**
 * Les clubs (部) — le registre des clubs qui existent, et le formulaire pour
 * en fonder un. Ce que l'API fait vraiment : lister les clubs publics (et
 * les vôtres), en créer un avec un compte (nom unique, thème libre, public
 * ou privé), le rejoindre depuis sa page. Les thèmes proposés sont ceux des
 * clubs existants ; « Nexus Filter », « Secteur thématique », « Nouveau
 * Nexus Social » et les cartes sont partis.
 */

interface Club {
  id: number;
  name: string;
  description: string;
  theme: string;
  members_count: number;
  is_private: boolean;
  creator_name?: string;
}

const prose = 'text-[17px] leading-[1.65] text-surface-text max-w-[62ch]';
const sectionTitle =
  'font-manga font-black italic uppercase tracking-tight text-xl md:text-2xl text-surface-text';
const inlineLink = 'text-accent-ink underline underline-offset-4 decoration-1';
const primaryButton =
  'inline-flex items-center justify-center rounded-[2px] bg-shu px-5 py-2.5 font-manga text-sm font-black uppercase italic text-on-accent hover:bg-shu-bright focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent-ink disabled:cursor-not-allowed disabled:opacity-50';
const field =
  'w-full border-0 border-b-[3px] border-surface-text bg-transparent px-1 py-2 text-[17px] text-surface-text placeholder:text-surface-muted focus:border-accent-ink focus:outline-none';
const chip = (on: boolean) =>
  `rounded-[2px] border-2 px-3 py-1.5 text-[15px] font-semibold ${
    on
      ? 'border-shu bg-shu text-on-accent'
      : 'border-surface-text/30 text-surface-text hover:border-surface-text'
  }`;

const ClubDiscoveryPage: React.FC = () => {
  const { t } = useTranslation();
  const user = useAuthStore((s) => s.user);
  const qc = useQueryClient();
  const [filter, setFilter] = useState('');
  const [theme, setTheme] = useState<string | null>(null);
  const [draft, setDraft] = useState({
    name: '',
    description: '',
    theme: '',
    is_private: false,
  });
  const [founded, setFounded] = useState<Club | null>(null);

  const { data: clubs = [], isLoading } = useQuery<Club[]>({
    queryKey: ['clubs-list'],
    queryFn: async () => {
      const data = await apiClient('/api/v1/clubs/');
      // L'endpoint est paginé DRF : la liste est dans `results`.
      return Array.isArray(data) ? data : (data?.results ?? []);
    },
  });

  const create = useMutation({
    mutationFn: (body: typeof draft) =>
      socialService.createClub({ ...body, theme: body.theme.trim() || 'General' }),
    onSuccess: (club) => {
      qc.invalidateQueries({ queryKey: ['clubs-list'] });
      setFounded(club as unknown as Club);
      setDraft({ name: '', description: '', theme: '', is_private: false });
    },
  });

  // Garde contre un cache persisté (IndexedDB, 24 h) d'avant la normalisation.
  const list = Array.isArray(clubs) ? clubs : [];
  const themes = [...new Set(list.map((c) => c.theme).filter(Boolean))].sort();
  const needle = filter.trim().toLowerCase();
  const shown = list.filter(
    (c) =>
      (theme === null || c.theme === theme) &&
      (!needle ||
        c.name.toLowerCase().includes(needle) ||
        c.description.toLowerCase().includes(needle)),
  );

  return (
    <div className="min-h-[calc(100vh-64px)] bg-surface-bg text-surface-text">
      <div className="max-w-5xl mx-auto px-6 py-14 md:py-20">
        <header className="mb-12">
          <div className="flex items-start gap-4">
            <span className="explore-stamp -rotate-2 mt-2 shrink-0" aria-hidden>
              部
            </span>
            <h1 className="font-manga font-black italic uppercase tracking-tighter text-4xl md:text-5xl lg:text-6xl leading-[0.95] max-w-[18ch] text-surface-text">
              {t('social.discovery.title', 'Les clubs.')}
            </h1>
          </div>
          <p
            className={`mt-6 ${prose} text-lg md:text-xl leading-[1.55] text-surface-muted font-medium`}
          >
            {t(
              'social.discovery.subtitle',
              'Une communauté autour d’un univers ou d’un goût commun : ceux qui existent, à rejoindre depuis leur page, et le vôtre à fonder.',
            )}
          </p>
        </header>

        <div className="space-y-14">
          <section aria-labelledby="clubs-list">
            <h2 id="clubs-list" className={sectionTitle}>
              {t('social.discovery.list_heading', 'Ceux qui existent')}
            </h2>
            {list.length > 0 && (
              <div className="mt-4 flex max-w-3xl flex-col gap-4 sm:flex-row sm:items-end">
                <div className="flex-1">
                  <label htmlFor="clubs-filter" className="sr-only">
                    {t('social.discovery.search_club', 'Chercher un club')}
                  </label>
                  <input
                    id="clubs-filter"
                    aria-label={t('social.discovery.search_club', 'Chercher un club')}
                    type="search"
                    value={filter}
                    onChange={(e) => setFilter(e.target.value)}
                    placeholder={t('social.discovery.search_club_placeholder', 'Un nom, un mot…')}
                    className={field}
                  />
                </div>
                {themes.length > 1 && (
                  <div
                    className="flex flex-wrap gap-2"
                    role="group"
                    aria-label={t('social.discovery.themes', 'Thème')}
                  >
                    <button
                      type="button"
                      className={chip(theme === null)}
                      aria-pressed={theme === null}
                      onClick={() => setTheme(null)}
                    >
                      {t('social.discovery.all_themes', 'Tous')}
                    </button>
                    {themes.map((th) => (
                      <button
                        key={th}
                        type="button"
                        className={chip(theme === th)}
                        aria-pressed={theme === th}
                        onClick={() => setTheme(th)}
                      >
                        {th}
                      </button>
                    ))}
                  </div>
                )}
              </div>
            )}

            {isLoading ? (
              <p className="mt-4 text-[15px] text-surface-muted">
                {t('social.discovery.loading', 'Lecture du registre…')}
              </p>
            ) : list.length === 0 ? (
              <p className={`mt-4 ${prose}`}>
                {t(
                  'social.discovery.none_yet',
                  'Aucun club pour l’instant. Le premier reste à fonder — c’est plus bas.',
                )}
              </p>
            ) : shown.length === 0 ? (
              <p className={`mt-4 ${prose} text-surface-muted`}>
                {t('social.discovery.none_match', 'Aucun club ne correspond.')}
              </p>
            ) : (
              <ul className="mt-6 max-w-3xl border-t-2 border-surface-text text-[15px] leading-snug">
                {shown.map((club) => (
                  <li
                    key={club.id}
                    className="border-b border-dotted border-surface-text/40 py-3 sm:grid sm:grid-cols-[minmax(0,1fr)_auto] sm:gap-6"
                  >
                    <div className="min-w-0">
                      <Link
                        to={`/clubs/${club.id}/`}
                        className="text-[17px] font-semibold text-surface-text no-underline hover:text-accent-ink"
                      >
                        {club.name}
                      </Link>
                      <p className="mt-0.5 line-clamp-2 text-surface-muted">{club.description}</p>
                    </div>
                    <p className="mt-1 text-surface-muted sm:mt-0 sm:text-right sm:tabular-nums">
                      {[
                        club.theme,
                        t('social.discovery.member_count', '{{count}} membres', {
                          count: club.members_count ?? 0,
                        }),
                        club.is_private ? t('social.discovery.private', 'privé') : null,
                      ]
                        .filter(Boolean)
                        .join(', ')}
                    </p>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section aria-labelledby="clubs-found">
            <h2 id="clubs-found" className={sectionTitle}>
              {t('social.discovery.found_heading', 'Fonder un club')}
            </h2>
            {!user ? (
              <p className={`mt-4 ${prose}`}>
                <Link to="/auth/login/" className={inlineLink}>
                  {t('social.discovery.login', 'Connectez-vous')}
                </Link>{' '}
                {t('social.discovery.login_end', 'pour fonder un club.')}
              </p>
            ) : founded ? (
              <p className={`mt-4 ${prose}`}>
                {t('social.discovery.founded', '{{name}} est fondé.', { name: founded.name })}{' '}
                <Link to={`/clubs/${founded.id}/`} className={inlineLink}>
                  {t('social.discovery.open_club', 'Ouvrir sa page')}
                </Link>
              </p>
            ) : (
              <form
                className="mt-4 max-w-xl space-y-6"
                onSubmit={(e) => {
                  e.preventDefault();
                  if (draft.name.trim() && draft.description.trim()) create.mutate(draft);
                }}
              >
                <p className={`${prose} text-surface-muted`}>
                  {t(
                    'social.discovery.found_lede',
                    'Un nom unique, un thème, deux lignes pour dire de quoi il s’agit. Un club privé n’apparaît qu’à ses membres.',
                  )}
                </p>
                <div>
                  <label htmlFor="club-name" className="block text-[15px] font-semibold">
                    {t('social.discovery.club_name', 'Le nom')}
                  </label>
                  <input
                    id="club-name"
                    aria-label={t('social.discovery.club_name', 'Le nom')}
                    required
                    type="text"
                    value={draft.name}
                    onChange={(e) => setDraft({ ...draft, name: e.target.value })}
                    placeholder={t(
                      'social.discovery.club_name_placeholder',
                      'Les Héritiers du Lore',
                    )}
                    className={field}
                  />
                </div>
                <div>
                  <label htmlFor="club-theme" className="block text-[15px] font-semibold">
                    {t('social.discovery.main_theme', 'Le thème')}
                  </label>
                  <input
                    id="club-theme"
                    aria-label={t('social.discovery.main_theme', 'Le thème')}
                    type="text"
                    list="club-theme-list"
                    value={draft.theme}
                    onChange={(e) => setDraft({ ...draft, theme: e.target.value })}
                    placeholder={t(
                      'social.discovery.theme_placeholder',
                      'Seinen, Shojo, une œuvre…',
                    )}
                    className={field}
                  />
                  <datalist id="club-theme-list">
                    {themes.map((th) => (
                      <option key={th} value={th}>
                        {th}
                      </option>
                    ))}
                  </datalist>
                </div>
                <div>
                  <label htmlFor="club-description" className="block text-[15px] font-semibold">
                    {t('social.discovery.description', 'De quoi il s’agit')}
                  </label>
                  <textarea
                    id="club-description"
                    aria-label={t('social.discovery.description', 'De quoi il s’agit')}
                    required
                    rows={3}
                    value={draft.description}
                    onChange={(e) => setDraft({ ...draft, description: e.target.value })}
                    placeholder={t(
                      'social.discovery.description_placeholder',
                      'Ce qu’on y lit, ce qu’on y regarde, ce qu’on y fait.',
                    )}
                    className={`${field} resize-none`}
                  />
                </div>
                <fieldset className="flex flex-wrap gap-6">
                  <legend className="mb-2 text-[15px] font-semibold">
                    {t('social.discovery.confidentiality', 'Qui le voit')}
                  </legend>
                  {(
                    [
                      { key: false, label: t('social.discovery.public', 'Tout le monde') },
                      {
                        key: true,
                        label: t('social.discovery.private_label', 'Ses membres seulement'),
                      },
                    ] as const
                  ).map((o) => (
                    <label key={String(o.key)} className="flex items-center gap-2 text-[15px]">
                      <input
                        type="radio"
                        name="club-privacy"
                        aria-label={o.label}
                        checked={draft.is_private === o.key}
                        onChange={() => setDraft({ ...draft, is_private: o.key })}
                        className="h-4 w-4 accent-shu"
                      />
                      {o.label}
                    </label>
                  ))}
                </fieldset>
                {create.isError && (
                  <p className={prose} role="alert">
                    {t(
                      'social.discovery.create_error',
                      'Le club n’a pas pu être fondé. Le nom est peut-être déjà pris.',
                    )}
                  </p>
                )}
                <button type="submit" className={primaryButton} disabled={create.isPending}>
                  {create.isPending
                    ? t('social.discovery.creating', 'Fondation…')
                    : t('social.discovery.submit', 'Fonder le club')}
                </button>
              </form>
            )}
          </section>
        </div>
      </div>
    </div>
  );
};

export default ClubDiscoveryPage;
