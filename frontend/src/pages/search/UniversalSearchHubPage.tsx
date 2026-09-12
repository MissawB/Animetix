import React, { useEffect, useRef, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { useMutation, useQuery } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { apiClient } from '../../utils/apiClient';
import { AnimatedPage } from '../../components/ui/AnimatedPage';
import { useAuthStore } from '../../store/authStore';
import { searchService } from '../../features/search/services/searchService';
import { classifySearchError } from '../../features/search/searchErrors';
import type { SearchItem } from '../../types';
import ExpertNexusPanel from './components/ExpertNexusPanel';

/**
 * Recherche — l'index du magazine (索引) : une ligne de saisie, trois manières
 * de chercher, les résultats comme une étagère de jaquettes.
 *
 * - Par titre : un lookup SQL, gratuit, sans compte (`/api/v1/search/`).
 * - Par image : jaquette ou portrait → CLIP (`POST /api/v1/media/search/`),
 *   compte et Berrix ; les deux index sont peuplés en prod. Ce mode vivait
 *   dans la barre globale mais pas ici.
 * - Par question : le panneau Expert (flux RAG, compte et Berrix), inchangé.
 *
 * Retiré : le mode « Nexus visuel » (recherche de scènes vidéo, index jamais
 * constitué, « Bientôt » depuis des mois) et le pied qui promettait Neo4j et
 * un « index temporel ».
 */

type Mode = 'title' | 'image' | 'question';
type Target = 'work' | 'character';

const prose = 'text-[17px] leading-[1.65] text-surface-text max-w-[62ch]';
const inlineLink = 'text-accent-ink underline underline-offset-4 decoration-1';
const primaryButton =
  'inline-flex items-center justify-center rounded-[2px] bg-shu px-6 py-3 font-manga text-base font-black uppercase italic text-on-accent hover:bg-shu-bright focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent-ink disabled:cursor-not-allowed disabled:opacity-50';
const quietButton =
  'inline-flex items-center justify-center rounded-[2px] border-2 border-surface-text px-4 py-2 font-manga text-sm font-black uppercase italic text-surface-text hover:bg-surface-text hover:text-surface-bg focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent-ink';
const field =
  'w-full border-0 border-b-[3px] border-surface-text bg-transparent px-1 py-3 text-xl text-surface-text placeholder:text-surface-muted focus:border-accent-ink focus:outline-none';

const readMode = (raw: string | null): Mode => {
  if (raw === 'image' || raw === 'visual') return 'image';
  if (raw === 'question' || raw === 'expert') return 'question';
  return 'title';
};

const UniversalSearchHubPage: React.FC = () => {
  const { t } = useTranslation();
  const [searchParams, setSearchParams] = useSearchParams();
  const user = useAuthStore((s) => s.user);

  const initialQuery = (searchParams.get('q') || '').trim();
  const [mode, setMode] = useState<Mode>(readMode(searchParams.get('mode')));
  const [query, setQuery] = useState(initialQuery);
  const [debouncedQuery, setDebouncedQuery] = useState(initialQuery);
  const [filter, setFilter] = useState<'all' | 'Anime' | 'Manga' | 'Actor'>('all');

  // Une requête par pause de frappe, pas par caractère.
  useEffect(() => {
    const id = setTimeout(() => setDebouncedQuery(query.trim()), 400);
    return () => clearTimeout(id);
  }, [query]);

  const titleSearch = useQuery<{ items: SearchItem[]; ms: number }>({
    queryKey: ['title-search-timed', debouncedQuery],
    queryFn: async () => {
      const started = performance.now();
      const data = (await apiClient(`/api/v1/search/?q=${encodeURIComponent(debouncedQuery)}`)) as
        SearchItem[] | { results: SearchItem[] };
      return {
        items: Array.isArray(data) ? data : (data?.results ?? []),
        ms: Math.round(performance.now() - started),
      };
    },
    enabled: mode === 'title' && debouncedQuery.length > 0,
  });
  const titleResults = Array.isArray(titleSearch.data?.items) ? titleSearch.data.items : [];
  const filteredTitleResults =
    filter === 'all'
      ? titleResults
      : titleResults.filter((item) => item.type?.toLowerCase() === filter.toLowerCase());

  // Par image.
  const fileInput = useRef<HTMLInputElement>(null);
  const [target, setTarget] = useState<Target>('work');
  const [preview, setPreview] = useState<string | null>(null);
  const imageSearch = useMutation({
    mutationFn: ({ file, target }: { file: File; target: Target }) =>
      searchService.searchByImage(file, target),
  });
  const onImageChosen = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setPreview(URL.createObjectURL(file));
    imageSearch.mutate({ file, target });
  };

  // Par question : le panneau existant, relancé à chaque envoi.
  const [questionRun, setQuestionRun] = useState(
    readMode(searchParams.get('mode')) === 'question' && initialQuery ? 1 : 0,
  );
  const [question, setQuestion] = useState(
    readMode(searchParams.get('mode')) === 'question' ? initialQuery : '',
  );
  const [streaming, setStreaming] = useState(false);

  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    const q = query.trim();
    if (!q) return;
    setSearchParams({ q, mode });
    if (mode === 'title') setDebouncedQuery(q);
    if (mode === 'question') {
      setQuestion(q);
      setQuestionRun((n) => n + 1);
    }
  };

  const modes: { key: Mode; label: string }[] = [
    { key: 'title', label: t('search.hub.mode_title', 'Par titre') },
    { key: 'image', label: t('search.hub.mode_image', 'Par image') },
    { key: 'question', label: t('search.hub.mode_question', 'Par question') },
  ];
  const filters: { key: typeof filter; label: string }[] = [
    { key: 'all', label: t('search.hub.filter_all', 'Tout') },
    { key: 'Anime', label: t('search.hub.filter_anime', 'Anime') },
    { key: 'Manga', label: t('search.hub.filter_manga', 'Manga') },
    { key: 'Actor', label: t('search.hub.filter_seiyuu', 'Seiyuu') },
  ];

  const shelf = (items: SearchItem[]) => (
    <ul className="grid grid-cols-2 gap-x-5 gap-y-8 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-6">
      {items.map((item, i) => (
        <li key={`${item.type}-${item.id ?? i}`}>
          <Link to={`/media/${item.type}/${item.id}/`} className="group block no-underline">
            <span className="block aspect-[2/3] overflow-hidden border border-surface-text/20 bg-surface-card">
              {item.image_url ? (
                <img
                  src={item.image_url}
                  alt=""
                  loading="lazy"
                  decoding="async"
                  className="h-full w-full object-cover"
                />
              ) : (
                <span className="flex h-full w-full items-center justify-center text-4xl text-surface-text/20">
                  {item.type === 'Actor' ? '声' : '本'}
                </span>
              )}
            </span>
            <span className="mt-2 block text-[15px] font-semibold leading-snug text-surface-text group-hover:text-accent-ink line-clamp-2">
              {item.title || item.name}
            </span>
            <span className="mt-0.5 block text-[13px] text-surface-muted tabular-nums">
              {[item.type === 'Actor' ? t('search.hub.type_seiyuu', 'seiyuu') : null, item.year]
                .filter(Boolean)
                .join(', ')}
              {item.rating != null && (
                <span className="ml-2">
                  {t('search.hub.rating', 'note {{n}}', { n: Math.round(item.rating) })}
                </span>
              )}
            </span>
          </Link>
        </li>
      ))}
    </ul>
  );

  return (
    <AnimatedPage>
      <div className="min-h-[calc(100vh-64px)] bg-surface-bg text-surface-text">
        <div className="max-w-5xl mx-auto px-6 py-14 md:py-20">
          <header className="mb-10">
            <div className="flex items-start gap-4">
              <span className="explore-stamp search-sign-stamp -rotate-2 mt-2 shrink-0" aria-hidden>
                探
              </span>
              <h1 className="font-manga font-black italic uppercase tracking-tighter text-4xl md:text-5xl lg:text-6xl leading-[0.95] max-w-[18ch] text-surface-text">
                {t('search.hub.title', 'Cherchez un anime, un manga, une voix.')}
              </h1>
            </div>
            <p
              className={`mt-6 ${prose} text-lg md:text-xl leading-[1.55] text-surface-muted font-medium`}
            >
              {t(
                'search.hub.intro',
                'Par titre, c’est gratuit et sans compte. Par image ou par question, il faut un compte et quelques Berrix.',
              )}
            </p>
          </header>

          <p
            className="flex flex-wrap gap-x-6 gap-y-2 text-[15px]"
            role="group"
            aria-label={t('search.hub.modes_label', 'Manière de chercher')}
          >
            {modes.map((m) => (
              <button
                key={m.key}
                type="button"
                aria-pressed={mode === m.key}
                onClick={() => setMode(m.key)}
                className={
                  mode === m.key
                    ? 'font-semibold text-surface-text underline underline-offset-4 decoration-2'
                    : 'text-accent-ink underline underline-offset-4 decoration-1 hover:text-surface-text'
                }
              >
                {m.label}
              </button>
            ))}
          </p>

          {mode !== 'image' && (
            <form
              onSubmit={submit}
              className="search-sign mt-5 flex max-w-3xl flex-col gap-3 sm:flex-row sm:items-end"
            >
              <input
                type="search"
                aria-label={t('search.hub.input_label', 'Rechercher')}
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder={
                  mode === 'title'
                    ? t('search.hub.title_placeholder', 'Un titre, un nom…')
                    : t(
                        'search.hub.question_placeholder',
                        'Une question sur une œuvre, un arc, une relation…',
                      )
                }
                className={field}
              />
              <button
                type="submit"
                className={primaryButton}
                disabled={mode === 'question' && streaming}
              >
                {mode === 'question'
                  ? streaming
                    ? t('search.hub.asking', 'Réponse en cours…')
                    : t('search.hub.ask', 'Demander')
                  : t('search.hub.search', 'Chercher')}
              </button>
            </form>
          )}

          <div className="mt-10">
            {mode === 'title' && (
              <>
                {debouncedQuery && (
                  <p className="mb-6 flex flex-wrap items-baseline gap-x-5 gap-y-2 text-[15px]">
                    {Array.isArray(titleSearch.data?.items) && (
                      <span className="search-readout mr-2 text-[13px] tracking-[0.12em] tabular-nums text-surface-muted">
                        {t('search.hub.readout', '{{count}} résultats, {{ms}} ms', {
                          count: titleSearch.data.items.length,
                          ms: titleSearch.data.ms,
                        })}
                      </span>
                    )}
                    {filters.map((f) => (
                      <button
                        key={f.key}
                        type="button"
                        aria-pressed={filter === f.key}
                        onClick={() => setFilter(f.key)}
                        className={
                          filter === f.key
                            ? 'font-semibold text-surface-text underline underline-offset-4 decoration-2'
                            : 'text-accent-ink underline underline-offset-4 decoration-1 hover:text-surface-text'
                        }
                      >
                        {f.label}
                      </button>
                    ))}
                  </p>
                )}
                {!debouncedQuery ? (
                  <p className={`${prose} text-surface-muted`}>
                    {t(
                      'search.hub.title_empty',
                      'Tapez un titre, même approximatif, en japonais, en anglais ou en français.',
                    )}
                  </p>
                ) : titleSearch.isLoading ? (
                  <p className="text-[15px] text-surface-muted">
                    {t('search.hub.searching', 'Recherche…')}
                  </p>
                ) : titleSearch.isError ? (
                  <p className={prose}>
                    {t('search.hub.error', 'La recherche a échoué. Réessayez.')}
                  </p>
                ) : filteredTitleResults.length === 0 ? (
                  <p className={prose}>
                    {t(
                      'search.hub.none',
                      'Rien pour « {{q}} ». Essayez le titre original ou anglais.',
                      {
                        q: debouncedQuery,
                      },
                    )}
                  </p>
                ) : (
                  shelf(filteredTitleResults)
                )}
              </>
            )}

            {mode === 'image' && (
              <div className="max-w-3xl">
                {!user ? (
                  <p className={prose}>
                    <Link to="/auth/login/" className={inlineLink}>
                      {t('search.hub.image_login', 'Connectez-vous')}
                    </Link>{' '}
                    {t(
                      'search.hub.image_login_end',
                      ': la recherche par image demande un compte et coûte quelques Berrix.',
                    )}
                  </p>
                ) : (
                  <>
                    <p className={prose}>
                      {t(
                        'search.hub.image_lede',
                        'Une jaquette pour retrouver une œuvre, un portrait pour retrouver un personnage. L’image est comparée aux index du site, puis oubliée.',
                      )}
                    </p>
                    <fieldset className="mt-5">
                      <legend className="text-[15px] font-semibold">
                        {t('search.hub.image_target', 'Ce que montre l’image')}
                      </legend>
                      <div className="mt-2 flex flex-wrap gap-x-6 gap-y-2 text-[15px]">
                        {(
                          [
                            ['work', t('search.hub.target_work', 'une jaquette')],
                            ['character', t('search.hub.target_character', 'un personnage')],
                          ] as [Target, string][]
                        ).map(([key, label]) => (
                          <label key={key} className="inline-flex items-center gap-2">
                            <input
                              type="radio"
                              name="image-target"
                              value={key}
                              checked={target === key}
                              aria-label={label}
                              onChange={() => setTarget(key)}
                              className="accent-[rgb(var(--color-accent-ink))]"
                            />
                            {label}
                          </label>
                        ))}
                      </div>
                    </fieldset>
                    <div className="mt-5 flex flex-wrap items-center gap-4">
                      <button
                        type="button"
                        className={primaryButton}
                        onClick={() => fileInput.current?.click()}
                        disabled={imageSearch.isPending}
                      >
                        {imageSearch.isPending
                          ? t('search.hub.image_searching', 'Comparaison…')
                          : t('search.hub.image_pick', 'Choisir une image')}
                      </button>
                      <label
                        id="search-image-file-label"
                        htmlFor="search-image-file"
                        className="sr-only"
                      >
                        {t('search.hub.image_input', 'Image à comparer')}
                      </label>
                      <input
                        id="search-image-file"
                        aria-labelledby="search-image-file-label"
                        ref={fileInput}
                        type="file"
                        accept="image/*"
                        className="hidden"
                        onChange={onImageChosen}
                      />
                      {preview && (
                        <img
                          src={preview}
                          alt=""
                          className="h-16 w-12 border border-surface-text/30 object-cover"
                        />
                      )}
                      {preview && (
                        <button
                          type="button"
                          className={quietButton}
                          onClick={() => {
                            setPreview(null);
                            imageSearch.reset();
                            if (fileInput.current) fileInput.current.value = '';
                          }}
                        >
                          {t('search.hub.image_clear', 'Retirer')}
                        </button>
                      )}
                    </div>
                    <div className="mt-8">
                      {imageSearch.isError ? (
                        <p className={prose} role="alert">
                          {(() => {
                            const e = classifySearchError(imageSearch.error);
                            return t(e.key, e.fallback);
                          })()}
                        </p>
                      ) : imageSearch.data ? (
                        imageSearch.data.length === 0 ? (
                          <p className={prose}>
                            {t('search.hub.image_none', 'Rien ne ressemble assez à cette image.')}
                          </p>
                        ) : (
                          shelf(imageSearch.data as SearchItem[])
                        )
                      ) : null}
                    </div>
                  </>
                )}
              </div>
            )}

            {mode === 'question' &&
              (!user ? (
                <p className={prose}>
                  <Link to="/auth/login/" className={inlineLink}>
                    {t('search.hub.question_login', 'Connectez-vous')}
                  </Link>{' '}
                  {t(
                    'search.hub.question_login_end',
                    ': poser une question au modèle demande un compte et coûte quelques Berrix.',
                  )}
                </p>
              ) : question ? (
                <ExpertNexusPanel
                  key={questionRun}
                  query={question}
                  onStreamingChange={setStreaming}
                />
              ) : (
                <p className={`${prose} text-surface-muted`}>
                  {t(
                    'search.hub.question_empty',
                    'Le modèle cherche dans ce qu’il sait et sur le web, puis répond en citant ses sources. Une question, une réponse, quelques Berrix.',
                  )}
                </p>
              ))}
          </div>
        </div>
      </div>
      <style>{`
        /* L'enseigne : le jour un trait d'encre, la nuit un néon shu. Sélecteur
           .dark seulement — l'attribut data-bs-theme est réservé à la garde des
           fonds sombres. */
        /* La croix bleue du navigateur n'est pas de la maison. */
        .search-sign input[type='search']::-webkit-search-cancel-button { -webkit-appearance: none; appearance: none; }
        .dark .search-sign input:focus {
          box-shadow: 0 3px 0 rgb(var(--color-accent-ink)), 0 8px 22px rgb(var(--color-accent-ink) / 0.45);
        }
        .dark .search-sign button[type='submit'] {
          box-shadow: 0 0 18px rgb(var(--color-accent-ink) / 0.55);
        }
        .dark .search-sign-stamp {
          text-shadow: 0 0 8px rgb(var(--color-accent-ink) / 0.9);
          box-shadow: 0 0 12px rgb(var(--color-accent-ink) / 0.55);
        }
        .dark .search-readout {
          color: rgb(var(--color-accent-ink));
          text-shadow: 0 0 6px rgb(var(--color-accent-ink) / 0.6);
        }
      `}</style>
    </AnimatedPage>
  );
};

export default UniversalSearchHubPage;
