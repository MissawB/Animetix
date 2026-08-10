import React from 'react';
import type { ResearchPaper } from '../data/papers';
import type { PaperDate } from '../data/arxiv';

/** Géométrie de la bande, en unités du viewBox (le SVG se met à l'échelle). */
const COL = 12;
const ROW = 10;
const DOT_R = 4;
const AXIS_H = 20;

export interface CorpusDot {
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
export const CorpusStrip: React.FC<{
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

export default CorpusStrip;
