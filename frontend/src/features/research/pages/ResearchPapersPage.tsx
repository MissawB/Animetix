import React, { useMemo, useState } from 'react';
import { Search, ArrowUpRight, X } from 'lucide-react';
import { researchPapers, type ResearchPaper } from '../data/papers';
import { parseArxivDate, type PaperDate } from '../data/arxiv';

const CATEGORIES = [
  { id: 'all', label: 'Tous les papiers' },
  { id: 'reasoning', label: 'Raisonnement & CoT' },
  { id: 'agents', label: 'Agents & Jeux' },
  { id: 'multimodal', label: 'Multimodalité' },
  { id: 'rag', label: 'RAG & Graphes' },
  { id: 'mlops', label: 'MLOps & Sécurité' },
  { id: 'advanced', label: 'Sciences Avancées' },
] as const;

const CATEGORY_SHORT: Record<string, string> = {
  reasoning: 'Raisonnement',
  agents: 'Agents',
  multimodal: 'Multimodal',
  rag: 'RAG',
  mlops: 'MLOps',
  advanced: 'Avancé',
};

const MONTHS = [
  'janv.',
  'févr.',
  'mars',
  'avril',
  'mai',
  'juin',
  'juil.',
  'août',
  'sept.',
  'oct.',
  'nov.',
  'déc.',
];

/** Géométrie de la bande, en unités du viewBox (le SVG se met à l'échelle). */
const COL = 12;
const ROW = 10;
const DOT_R = 4;
const AXIS_H = 20;

interface CorpusDot {
  paper: ResearchPaper;
  date: PaperDate;
  /** Position dans la pile du mois, de bas en haut. */
  stack: number;
}

/**
 * La bande de corpus : un point par publication, empilé dans la colonne de son
 * mois. Rien n'est agrégé — un point vaut un papier, donc la densité se lit
 * directement. Les points hors sélection restent visibles en gris : on voit ce
 * que le filtre retient *dans le temps*, pas seulement combien.
 */
const CorpusStrip: React.FC<{
  dots: CorpusDot[];
  selectedIds: Set<string>;
  span: { first: number; last: number };
  maxStack: number;
}> = ({ dots, selectedIds, span, maxStack }) => {
  const columns = span.last - span.first + 1;
  const plotH = maxStack * ROW;
  const width = columns * COL;
  const height = plotH + AXIS_H;

  const years: number[] = [];
  for (let i = span.first; i <= span.last; i += 1) {
    if (i % 12 === 0) years.push(i / 12);
  }

  const x = (index: number) => (index - span.first) * COL + COL / 2;

  return (
    <svg
      viewBox={`0 0 ${width} ${height}`}
      className="h-auto w-full overflow-visible"
      role="img"
      aria-label={`Répartition des ${dots.length} publications par mois, de ${Math.floor(span.first / 12)} à ${Math.floor(span.last / 12)}. Un point représente une publication.`}
    >
      {/* Ligne de base : les points reposent dessus au lieu de flotter. */}
      <line
        x1={0}
        x2={width}
        y1={plotH + 0.5}
        y2={plotH + 0.5}
        className="stroke-surface-text/15"
        strokeWidth={1}
      />

      {years.map((year) => (
        <g key={year}>
          <line
            x1={x(year * 12) - COL / 2}
            x2={x(year * 12) - COL / 2}
            y1={0}
            y2={plotH}
            className="stroke-surface-text/10"
            strokeWidth={1}
          />
          <text
            x={x(year * 12) - COL / 2 + 3}
            y={height - 6}
            className="fill-[#6B7280] font-mono text-[11px] dark:fill-[#767C8C]"
          >
            {year}
          </text>
        </g>
      ))}

      {dots.map(({ paper, date, stack }, i) => {
        const isSelected = selectedIds.has(paper.id);
        return (
          <circle
            key={paper.id}
            cx={x(date.index)}
            cy={plotH - stack * ROW - ROW / 2}
            r={DOT_R}
            /* Opacité pleine des deux côtés : les tons sont validés à >= 3:1 sur
               leur surface, un voile la ferait retomber sous le plancher. La
               distinction se joue sur la teinte (dE 15 en deutéranopie). */
            className={`animate-corpus-dot transition-[fill] duration-300 ${
              isSelected ? 'fill-[#E8442B]' : 'fill-[#6B7280] dark:fill-[#767C8C]'
            }`}
            style={{ animationDelay: `${Math.min(i * 14, 600)}ms` }}
          >
            <title>{`${paper.source} — ${paper.title}`}</title>
          </circle>
        );
      })}
    </svg>
  );
};

const ResearchPapersPage: React.FC = () => {
  const [activeTab, setActiveTab] = useState<string>('all');
  const [searchQuery, setSearchQuery] = useState('');

  /** Corpus daté une fois pour toutes, du plus récent au plus ancien. */
  const dated = useMemo(
    () =>
      researchPapers
        .map((paper) => ({ paper, date: parseArxivDate(paper.source) }))
        .sort((a, b) => (b.date?.index ?? -1) - (a.date?.index ?? -1)),
    [],
  );

  const filtered = useMemo(() => {
    const query = searchQuery.trim().toLowerCase();
    return dated.filter(({ paper }) => {
      const matchesTab = activeTab === 'all' || paper.category === activeTab;
      const matchesSearch =
        !query ||
        paper.title.toLowerCase().includes(query) ||
        paper.keyConcept.toLowerCase().includes(query);
      return matchesTab && matchesSearch;
    });
  }, [dated, activeTab, searchQuery]);

  const selectedIds = useMemo(() => new Set(filtered.map(({ paper }) => paper.id)), [filtered]);

  /** Empilement par mois : chaque point connaît son rang dans sa colonne. */
  const corpus = useMemo(() => {
    const withDate = dated.filter(
      (entry): entry is { paper: ResearchPaper; date: PaperDate } => entry.date !== null,
    );
    if (withDate.length === 0) return null;

    const indices = withDate.map((entry) => entry.date.index);
    const span = { first: Math.min(...indices), last: Math.max(...indices) };

    const perMonth = new Map<number, number>();
    // Du plus ancien au plus récent, pour que la cascade se joue dans le sens
    // de l'accumulation du corpus.
    const dots: CorpusDot[] = [...withDate].reverse().map(({ paper, date }) => {
      const stack = perMonth.get(date.index) ?? 0;
      perMonth.set(date.index, stack + 1);
      return { paper, date, stack };
    });

    return { dots, span, maxStack: Math.max(...perMonth.values()) };
  }, [dated]);

  /** Le registre, regroupé par millésime. Les entrées non datées ferment la liste. */
  const groups = useMemo(() => {
    const byYear = new Map<number | 'undated', typeof filtered>();
    filtered.forEach((entry) => {
      const key = entry.date?.year ?? 'undated';
      const bucket = byYear.get(key);
      if (bucket) bucket.push(entry);
      else byYear.set(key, [entry]);
    });
    return [...byYear.entries()];
  }, [filtered]);

  const countFor = (categoryId: string) =>
    categoryId === 'all'
      ? researchPapers.length
      : researchPapers.filter((paper) => paper.category === categoryId).length;

  const isFiltering = activeTab !== 'all' || searchQuery.trim() !== '';

  const resetFilters = () => {
    setActiveTab('all');
    setSearchQuery('');
  };

  return (
    <div className="min-h-screen bg-surface-bg pb-24 pt-28 text-surface-text transition-colors duration-500">
      <div className="mx-auto max-w-5xl px-6 md:px-10">
        {/* ── Entête : la bande de corpus tient lieu de hero ─────────────── */}
        <header className="animate-register-rise">
          <p className="font-mono text-[11px] uppercase tracking-[0.18em] text-[#6B7280] dark:text-[#767C8C]">
            Bibliographie · {researchPapers.length} références
          </p>
          <h1 className="manga-font mt-3 text-4xl font-black uppercase italic tracking-tighter md:text-6xl">
            Papiers de <span className="text-accent-ink">recherche</span>
          </h1>
          <p className="mt-5 max-w-2xl text-base leading-relaxed text-[#6B7280] dark:text-[#767C8C]">
            Les publications sur lesquelles le moteur d&apos;Animetix est construit. Pour chacune :
            le concept, et ce qu&apos;il fait concrètement dans le produit.
          </p>
        </header>

        {corpus && (
          <section className="mt-12" aria-labelledby="corpus-heading">
            <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-2">
              <h2
                id="corpus-heading"
                className="font-mono text-[11px] uppercase tracking-[0.18em] text-[#6B7280] dark:text-[#767C8C]"
              >
                Un point par publication, par mois de parution
              </h2>
              {/* Légende : l'état de sélection ne se lit jamais à la couleur seule. */}
              <p className="flex items-center gap-4 font-mono text-[11px] text-[#6B7280] dark:text-[#767C8C]">
                <span className="flex items-center gap-1.5">
                  <span className="h-2 w-2 rounded-full bg-shu" aria-hidden />
                  {filtered.length} affichée{filtered.length > 1 ? 's' : ''}
                </span>
                {filtered.length < researchPapers.length && (
                  <span className="flex items-center gap-1.5">
                    <span
                      className="h-2 w-2 rounded-full bg-[#6B7280] dark:bg-[#767C8C]"
                      aria-hidden
                    />
                    {researchPapers.length - filtered.length} hors sélection
                  </span>
                )}
              </p>
            </div>
            {/* 67 colonnes mensuelles ne tiennent pas sous ~700px sans rendre les
                points illisibles : la bande défile alors dans son propre conteneur
                plutôt que d'être écrasée (ou retirée) sur mobile. */}
            <div className="mt-4 overflow-x-auto pb-1">
              <div className="min-w-[680px]">
                <CorpusStrip
                  dots={corpus.dots}
                  selectedIds={selectedIds}
                  span={corpus.span}
                  maxStack={corpus.maxStack}
                />
              </div>
            </div>
          </section>
        )}

        {/* ── Contrôles : une seule rangée qui passe à la ligne (jamais rognée) ── */}
        <div className="sticky top-20 z-30 -mx-6 mt-10 border-y border-surface-text/10 bg-surface-bg/95 px-6 py-4 backdrop-blur md:-mx-10 md:px-10">
          <div className="relative">
            <Search
              className="pointer-events-none absolute left-0 top-1/2 h-4 w-4 -translate-y-1/2 text-[#6B7280] dark:text-[#767C8C]"
              aria-hidden
            />
            <input
              type="text"
              placeholder="Rechercher un concept ou un papier"
              aria-label="Rechercher un concept ou un papier"
              value={searchQuery}
              onChange={(event) => setSearchQuery(event.target.value)}
              /* Filet permanent de 2px : le champ se lit comme un champ, et le
                 focus se voit sans décaler la mise en page. */
              className="w-full border-0 border-b-2 border-surface-text/15 bg-transparent py-2 pl-7 pr-4 text-base outline-none transition-colors placeholder:text-[#6B7280] focus:border-shu dark:placeholder:text-[#767C8C]"
            />
          </div>
          <div className="mt-3 flex flex-wrap gap-x-5 gap-y-2">
            {CATEGORIES.map((category) => {
              const isActive = activeTab === category.id;
              return (
                <button
                  key={category.id}
                  type="button"
                  onClick={() => setActiveTab(category.id)}
                  aria-pressed={isActive}
                  className={`group flex items-baseline gap-1.5 rounded-sm text-sm transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-shu ${
                    isActive
                      ? 'font-semibold text-accent-ink'
                      : 'text-[#6B7280] hover:text-surface-text dark:text-[#767C8C]'
                  }`}
                >
                  {category.label}
                  <span className="font-mono text-[11px] opacity-60">{countFor(category.id)}</span>
                </button>
              );
            })}
          </div>
        </div>

        {/* ── Le registre ────────────────────────────────────────────────── */}
        {filtered.length > 0 ? (
          <div className="mt-4">
            {groups.map(([year, entries]) => (
              <section
                key={String(year)}
                className="grid gap-x-10 border-t border-surface-text/10 py-8 first:border-t-0 lg:grid-cols-[7rem_1fr]"
              >
                <div className="mb-4 self-start lg:sticky lg:top-56 lg:mb-0">
                  <p className="manga-font text-3xl font-black italic leading-none tracking-tighter text-surface-muted">
                    {year === 'undated' ? '—' : year}
                  </p>
                  <p className="mt-1 font-mono text-[11px] text-[#6B7280] dark:text-[#767C8C]">
                    {entries.length} réf.
                  </p>
                </div>

                <ol className="space-y-9">
                  {entries.map(({ paper, date }, index) => (
                    <li
                      key={paper.id}
                      className="animate-register-rise"
                      style={{ animationDelay: `${Math.min(index * 35, 280)}ms` }}
                    >
                      <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
                        <a
                          href={paper.url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="group inline-flex items-baseline gap-1 font-mono text-xs text-[#6B7280] transition-colors hover:text-accent-ink focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-shu dark:text-[#767C8C]"
                        >
                          {paper.source.replace('arXiv:', '')}
                          <ArrowUpRight
                            className="h-3 w-3 shrink-0 transition-transform group-hover:-translate-y-0.5"
                            aria-hidden
                          />
                          <span className="sr-only">— ouvrir sur arXiv (nouvel onglet)</span>
                        </a>
                        <span
                          className="font-mono text-[11px] text-[#6B7280] dark:text-[#767C8C]"
                          aria-hidden
                        >
                          ·
                        </span>
                        <span className="font-mono text-[11px] text-[#6B7280] dark:text-[#767C8C]">
                          {date ? `${MONTHS[date.month - 1]} ${date.year}` : 'date inconnue'}
                        </span>
                        <span className="font-mono text-[11px] uppercase tracking-[0.14em] text-[#6B7280]/70 dark:text-[#767C8C]/70">
                          {CATEGORY_SHORT[paper.category] ?? paper.category}
                        </span>
                        {/* La seule encre de la ligne de méta. Le registre promet que
                            chaque entrée tourne en production ; celle-ci n'y est pas
                            encore, et c'est le premier fait à lire, pas une note de bas
                            de page. */}
                        {paper.status === 'wired' && (
                          <span className="font-mono text-[11px] uppercase tracking-[0.14em] text-accent-ink">
                            câblé — pas déployé
                          </span>
                        )}
                      </div>

                      <h3 className="mt-2 text-lg font-semibold leading-snug tracking-tight">
                        {paper.title}
                      </h3>

                      <p className="mt-1.5 max-w-2xl text-sm leading-relaxed text-[#6B7280] dark:text-[#767C8C]">
                        {paper.keyConcept}
                      </p>

                      {/* Le lien papier → produit : l'argument de la page. Un filet shu
                          plutôt qu'un glyphe — il tient à toutes les tailles et rythme
                          la colonne du registre. Quand une mesure existe, elle vit sous
                          le même filet : l'affirmation et sa preuve ne se séparent pas.

                          Le filet porte l'état plutôt que d'ajouter un second signe :
                          plein, le concept tourne ; pointillé, il est câblé et mesuré
                          mais aucun déploiement ne le porte. Même dispositif, deux
                          états — le lecteur qui a compris le premier lit le second
                          sans légende. */}
                      <div
                        className={`mt-3 max-w-2xl border-l-2 border-shu pl-3.5 ${
                          paper.status === 'wired' ? 'border-dashed' : ''
                        }`}
                      >
                        <p className="text-sm leading-relaxed">
                          <span className="sr-only">Dans le produit : </span>
                          {paper.implementation}
                        </p>
                        {paper.benchmark && (
                          <div className="mt-3">
                            <p className="font-mono text-[11px] uppercase tracking-[0.14em] text-[#6B7280] dark:text-[#767C8C]">
                              Mesuré
                              <span className="normal-case tracking-normal">
                                {' — '}
                                {paper.benchmark.protocol}
                              </span>
                            </p>
                            <dl className="mt-1.5 space-y-1">
                              {paper.benchmark.rows.map((row) => (
                                <div
                                  key={row.label}
                                  className={`flex flex-wrap items-baseline justify-between gap-x-6 gap-y-0.5 text-sm ${
                                    row.measured
                                      ? 'font-semibold'
                                      : 'text-[#6B7280] dark:text-[#767C8C]'
                                  }`}
                                >
                                  <dt>{row.label}</dt>
                                  <dd className="font-mono tabular-nums">{row.value}</dd>
                                </div>
                              ))}
                            </dl>
                          </div>
                        )}
                      </div>
                    </li>
                  ))}
                </ol>
              </section>
            ))}
          </div>
        ) : (
          <div className="mt-4 border-t border-surface-text/10 py-24 text-center">
            <p className="text-lg font-semibold">Aucun papier trouvé pour cette recherche.</p>
            <p className="mx-auto mt-2 max-w-md text-sm text-[#6B7280] dark:text-[#767C8C]">
              La recherche porte sur le titre et le concept clé. Essayez un terme plus court, ou
              repartez du corpus complet.
            </p>
            <button
              type="button"
              onClick={resetFilters}
              className="mt-6 inline-flex items-center gap-2 border-b border-shu pb-0.5 text-sm font-semibold text-accent-ink transition-opacity hover:opacity-70 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-shu"
            >
              <X className="h-4 w-4" aria-hidden />
              Afficher les {researchPapers.length} références
            </button>
          </div>
        )}

        {isFiltering && filtered.length > 0 && (
          <div className="mt-10 border-t border-surface-text/10 pt-6">
            <button
              type="button"
              onClick={resetFilters}
              className="font-mono text-xs text-[#6B7280] underline-offset-4 transition-colors hover:text-accent-ink hover:underline focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-shu dark:text-[#767C8C]"
            >
              Réinitialiser les filtres
            </button>
          </div>
        )}

        {/* ── Colophon : la règle d'entrée dans cette liste ───────────────── */}
        <section className="mt-20 border-t border-surface-text/10 pt-8">
          <h2 className="font-mono text-[11px] uppercase tracking-[0.18em] text-[#6B7280] dark:text-[#767C8C]">
            Comment cette liste évolue
          </h2>
          <p className="mt-4 max-w-2xl text-sm leading-relaxed text-[#6B7280] dark:text-[#767C8C]">
            Une publication entre dans ce registre quand son concept tourne réellement dans le
            moteur — pas quand elle est lue. Chaque entrée cite ce qu&apos;elle fait en production.
            Les travaux évalués puis écartés n&apos;y figurent pas.
          </p>
          <p className="mt-3 max-w-2xl text-sm leading-relaxed text-[#6B7280] dark:text-[#767C8C]">
            Une entrée porte parfois la mention{' '}
            <span className="font-mono text-[11px] uppercase tracking-[0.14em] text-accent-ink">
              câblé — pas déployé
            </span>{' '}
            et un filet en pointillé : le code est au dépôt et ses chiffres sont mesurés, mais aucun
            déploiement ne le porte encore. La mesure vaut alors pour le corpus décrit, pas pour le
            trafic réel.
          </p>
        </section>
      </div>
    </div>
  );
};

export default ResearchPapersPage;
