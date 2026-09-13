import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { apiClient } from '../../utils/apiClient';
import { AnimatedPage } from '../../components/ui/AnimatedPage';
import {
  UniverseSheet,
  formatDay,
  type Universe,
} from '../../features/labs/components/Multiverse/UniverseSheet';

/**
 * Le catalogue des univers (多元) : tout ce que le multivers a conservé, dans
 * une table dont les en-têtes trient (nom, personnages, date), avec une
 * recherche, les genres réels et leur compte, des pages en mots, et la fiche
 * entière sous la table au clic. Le PDF se télécharge par l'API (jeton et
 * proxy compris), et dit en clair s'il n'a pas pu être produit.
 */

interface Pagination {
  page: number;
  page_size: number;
  total: number;
  total_pages: number;
  has_next: boolean;
  has_previous: boolean;
}
interface CatalogResponse {
  results: Universe[];
  pagination: Pagination;
  available_genres: { name: string; count: number }[];
}

const PAGE_SIZE = 12;
type Sort = 'newest' | 'name' | 'characters';

const prose = 'text-[17px] leading-[1.65] text-surface-text max-w-[62ch]';
const sectionTitle =
  'font-manga font-black italic uppercase tracking-tight text-xl md:text-2xl text-surface-text';
const inlineLink = 'text-accent-ink underline underline-offset-4 decoration-1';
const wordButton =
  'text-accent-ink underline underline-offset-4 decoration-1 hover:text-surface-text disabled:cursor-not-allowed disabled:opacity-50 disabled:no-underline';
const primaryButton =
  'inline-flex items-center justify-center rounded-[2px] bg-shu px-5 py-2.5 font-manga text-sm font-black uppercase italic text-on-accent no-underline hover:bg-shu-bright focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent-ink';
const field =
  'w-full border-0 border-b-[3px] border-surface-text bg-transparent px-1 py-2 text-[17px] text-surface-text placeholder:text-surface-muted focus:border-accent-ink focus:outline-none';
const chip = (on: boolean) =>
  `rounded-[2px] border-2 px-3 py-1.5 text-[15px] font-semibold ${
    on
      ? 'border-shu bg-shu text-on-accent'
      : 'border-surface-text/30 text-surface-text hover:border-surface-text'
  }`;
const headerButton = (on: boolean) =>
  `inline-flex items-center gap-1.5 font-semibold ${
    on
      ? 'text-surface-text underline decoration-shu decoration-2 underline-offset-4'
      : 'text-surface-muted hover:text-surface-text'
  }`;

const MultiverseCatalogPage: React.FC = () => {
  const { t } = useTranslation();
  const [search, setSearch] = useState('');
  const [debounced, setDebounced] = useState('');
  const [genre, setGenre] = useState('');
  const [sort, setSort] = useState<Sort>('newest');
  const [page, setPage] = useState(1);
  const [selected, setSelected] = useState<Universe | null>(null);
  const [pdf, setPdf] = useState<'idle' | 'busy' | 'error'>('idle');

  useEffect(() => {
    const timer = setTimeout(() => setDebounced(search.trim()), 300);
    return () => clearTimeout(timer);
  }, [search]);

  const params = new URLSearchParams({ sort, page: String(page), page_size: String(PAGE_SIZE) });
  if (debounced) params.set('search', debounced);
  if (genre) params.set('genre', genre);

  const catalog = useQuery<CatalogResponse>({
    queryKey: ['multiverse-catalog', params.toString()],
    queryFn: () => apiClient(`/api/v1/multiverse/catalog/?${params.toString()}`),
    placeholderData: (prev) => prev,
  });
  const data = catalog.data;
  const results = data?.results ?? [];
  const total = data?.pagination.total ?? 0;
  const filtered = Boolean(debounced || genre);

  const sortBy = (s: Sort) => {
    setSort(s);
    setPage(1);
  };
  const pick = (u: Universe) => {
    setPdf('idle');
    setSelected(selected?.id === u.id ? null : u);
  };

  const downloadPdf = async (u: Universe) => {
    setPdf('busy');
    try {
      const blob = await apiClient<Blob>(
        `/api/v1/multiverse/${encodeURIComponent(u.name)}/export-pdf/`,
        { responseType: 'blob' },
      );
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `${u.name.replace(/[^\p{L}\p{N} _-]/gu, '').trim() || 'univers'}.pdf`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
      setPdf('idle');
    } catch {
      setPdf('error');
    }
  };

  const columns: { key: string; label: string; sort?: Sort; align?: 'right' }[] = [
    { key: 'name', label: t('labs.multiverse.col_universe', 'Univers'), sort: 'name' },
    { key: 'genre', label: t('labs.multiverse.col_genre', 'Genre') },
    {
      key: 'characters',
      label: t('labs.multiverse.col_characters', 'Personnages'),
      sort: 'characters',
      align: 'right',
    },
    { key: 'author', label: t('labs.multiverse.col_author', 'Écrit pour') },
    { key: 'date', label: t('labs.multiverse.col_date', 'Date'), sort: 'newest', align: 'right' },
  ];

  return (
    <AnimatedPage>
      <div className="min-h-[calc(100vh-64px)] bg-surface-bg text-surface-text">
        <div className="max-w-5xl mx-auto px-6 py-14 md:py-20">
          <header className="mb-12">
            <div className="flex items-start gap-4">
              <span className="explore-stamp -rotate-2 mt-2 shrink-0" aria-hidden>
                多元
              </span>
              <h1 className="font-manga font-black italic uppercase tracking-tighter text-4xl md:text-5xl lg:text-6xl leading-[0.95] max-w-[18ch] text-surface-text">
                {t('labs.multiverse.catalog_title', 'Le catalogue des univers.')}
              </h1>
            </div>
            <p
              className={`mt-6 ${prose} text-lg md:text-xl leading-[1.55] text-surface-muted font-medium`}
            >
              {t(
                'labs.multiverse.catalog_intro',
                'Tout ce que le multivers a conservé, tel que le modèle l’a écrit. Un nom, un mot, un genre : la fiche entière s’ouvre au clic.',
              )}
            </p>
          </header>

          <div className="space-y-12">
            <section aria-labelledby="catalog-list">
              <h2 id="catalog-list" className={sectionTitle}>
                {data
                  ? t('labs.multiverse.catalog_count', '{{count}} univers conservés', {
                      count: total,
                    })
                  : t('labs.multiverse.catalog_loading', 'Lecture du catalogue…')}
              </h2>

              {(total > 0 || filtered) && (
                <div className="mt-4 flex max-w-3xl flex-col gap-4 sm:flex-row sm:items-end">
                  <div className="flex-1">
                    <label htmlFor="catalog-search" className="sr-only">
                      {t('labs.multiverse.catalog_search', 'Chercher un univers')}
                    </label>
                    <input
                      id="catalog-search"
                      aria-label={t('labs.multiverse.catalog_search', 'Chercher un univers')}
                      type="search"
                      value={search}
                      onChange={(e) => {
                        setSearch(e.target.value);
                        setPage(1);
                      }}
                      placeholder={t('labs.multiverse.catalog_placeholder', 'Un nom, un mot…')}
                      className={field}
                    />
                  </div>
                  {(data?.available_genres.length ?? 0) > 1 && (
                    <div
                      className="flex flex-wrap gap-2"
                      role="group"
                      aria-label={t('labs.multiverse.genre', 'Le genre')}
                    >
                      <button
                        type="button"
                        className={chip(genre === '')}
                        aria-pressed={genre === ''}
                        onClick={() => {
                          setGenre('');
                          setPage(1);
                        }}
                      >
                        {t('labs.multiverse.all_genres', 'Tous')}
                      </button>
                      {data?.available_genres.map((g) => (
                        <button
                          key={g.name}
                          type="button"
                          className={chip(genre === g.name)}
                          aria-pressed={genre === g.name}
                          onClick={() => {
                            setGenre(g.name);
                            setPage(1);
                          }}
                        >
                          {g.name} ({g.count})
                        </button>
                      ))}
                    </div>
                  )}
                </div>
              )}

              {catalog.isError ? (
                <p className={`mt-4 ${prose}`}>
                  {t(
                    'labs.multiverse.catalog_error',
                    'Le catalogue n’a pas pu être lu. Rechargez la page.',
                  )}
                </p>
              ) : data && results.length === 0 ? (
                <p className={`mt-4 ${prose} ${filtered ? 'text-surface-muted' : ''}`}>
                  {filtered ? (
                    <>
                      {t('labs.multiverse.catalog_none_match', 'Aucun univers ne correspond.')}{' '}
                      <button
                        type="button"
                        className={wordButton}
                        onClick={() => {
                          setSearch('');
                          setGenre('');
                          setPage(1);
                        }}
                      >
                        {t('labs.multiverse.reset_filters', 'Tout afficher')}
                      </button>
                    </>
                  ) : (
                    <>
                      {t(
                        'labs.multiverse.catalog_empty',
                        'Rien de conservé pour l’instant. Le premier univers synthétisé apparaîtra ici.',
                      )}{' '}
                      <Link to="/lab/multiverse/" className={inlineLink}>
                        {t('labs.multiverse.go_synthesize', 'Synthétiser un univers')}
                      </Link>
                    </>
                  )}
                </p>
              ) : (
                results.length > 0 && (
                  <div className="mt-6 overflow-x-auto">
                    <table className="w-full min-w-[40rem] border-t-2 border-surface-text text-[15px] leading-snug">
                      <thead>
                        <tr className="border-b border-dotted border-surface-text/40 text-left text-[13px]">
                          {columns.map((c) => (
                            <th
                              key={c.key}
                              scope="col"
                              aria-sort={c.sort && sort === c.sort ? 'ascending' : undefined}
                              className={`py-2 pr-4 font-medium ${c.align === 'right' ? 'text-right' : ''}`}
                            >
                              {c.sort ? (
                                <button
                                  type="button"
                                  onClick={() => sortBy(c.sort as Sort)}
                                  className={headerButton(sort === c.sort)}
                                >
                                  {c.label}
                                  <span aria-hidden className="text-[11px]">
                                    {sort === c.sort ? '▾' : '▿'}
                                  </span>
                                </button>
                              ) : (
                                <span className="text-surface-muted">{c.label}</span>
                              )}
                            </th>
                          ))}
                        </tr>
                      </thead>
                      <tbody>
                        {results.map((u) => {
                          const on = selected?.id === u.id;
                          return (
                            <tr
                              key={u.id}
                              aria-selected={on}
                              onClick={() => pick(u)}
                              className={`cursor-pointer border-b border-dotted border-surface-text/40 align-top transition-colors hover:bg-surface-text/5 ${
                                on ? 'bg-surface-text/5' : ''
                              }`}
                            >
                              <th scope="row" className="py-3 pr-4 text-left font-normal">
                                <button
                                  type="button"
                                  onClick={(e) => {
                                    e.stopPropagation();
                                    pick(u);
                                  }}
                                  aria-pressed={on}
                                  className={`text-left text-[17px] font-semibold ${
                                    on ? 'text-accent-ink' : 'text-surface-text'
                                  }`}
                                >
                                  {u.name}
                                </button>
                                <p className="mt-0.5 line-clamp-1 max-w-[38ch] text-[13px] text-surface-muted">
                                  {u.description}
                                </p>
                              </th>
                              <td className="py-3 pr-4">{u.genre}</td>
                              <td className="py-3 pr-4 text-right tabular-nums">
                                {u.characters?.length ?? 0}
                              </td>
                              <td className="py-3 pr-4 text-surface-muted">
                                {u.creator_name ?? '—'}
                              </td>
                              <td className="py-3 text-right tabular-nums text-surface-muted">
                                {formatDay(u.created_at) ?? '—'}
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                )
              )}

              {data && data.pagination.total_pages > 1 && (
                <nav
                  aria-label={t('labs.multiverse.pagination', 'Pages du catalogue')}
                  className="mt-4 flex flex-wrap items-center gap-6 text-[15px]"
                >
                  <span className="tabular-nums text-surface-muted">
                    {t('labs.multiverse.page_of', 'page {{page}} / {{total}}', {
                      page: data.pagination.page,
                      total: data.pagination.total_pages,
                    })}
                  </span>
                  <button
                    type="button"
                    className={wordButton}
                    disabled={!data.pagination.has_previous}
                    onClick={() => setPage((p) => Math.max(1, p - 1))}
                  >
                    {t('labs.multiverse.previous_page', 'Précédente')}
                  </button>
                  <button
                    type="button"
                    className={wordButton}
                    disabled={!data.pagination.has_next}
                    onClick={() => setPage((p) => p + 1)}
                  >
                    {t('labs.multiverse.next_page', 'Suivante')}
                  </button>
                </nav>
              )}
            </section>

            {selected && (
              <section
                aria-labelledby="catalog-sheet"
                className="border-t-[3px] border-double border-surface-text pt-10"
              >
                <h2 id="catalog-sheet" className="sr-only">
                  {selected.name}
                </h2>
                <UniverseSheet u={selected} level={3} />
                <p className="mt-10 flex flex-wrap items-center gap-6 text-[15px]">
                  <button
                    type="button"
                    className={primaryButton}
                    disabled={pdf === 'busy'}
                    onClick={() => downloadPdf(selected)}
                  >
                    {pdf === 'busy'
                      ? t('labs.multiverse.pdf_busy', 'Fiche en cours…')
                      : t('labs.multiverse.export_pdf', 'La fiche en PDF')}
                  </button>
                  <button type="button" className={wordButton} onClick={() => setSelected(null)}>
                    {t('labs.multiverse.close_sheet', 'Refermer')}
                  </button>
                  {pdf === 'error' && (
                    <span role="alert" className="text-surface-text">
                      {t(
                        'labs.multiverse.pdf_error',
                        'La fiche PDF n’a pas pu être produite. Réessayez dans un instant.',
                      )}
                    </span>
                  )}
                </p>
              </section>
            )}

            <p>
              <Link to="/lab/multiverse/" className={primaryButton}>
                {t('labs.multiverse.go_synthesize', 'Synthétiser un univers')}
              </Link>
            </p>
          </div>
        </div>
      </div>
    </AnimatedPage>
  );
};

export default MultiverseCatalogPage;
