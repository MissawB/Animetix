import React from 'react';
import { TrendingUp } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import Plot from '../../../components/LazyPlot';
import { LabPanel } from '../../labs/components/shared/LabKit';
import { useThemeInk } from '../../../hooks/useThemeInk';

/** Semantic-accuracy evolution chart. The Plotly chart (lazy-loaded) renders
 *  only from two data points on; otherwise a "not enough data" placeholder. */
export const TransparencyEvolutionChart: React.FC<{
  timeline: Array<{ date: string; accuracy: number }>;
}> = ({ timeline }) => {
  const { t } = useTranslation();
  const chartRef = React.useRef<HTMLDivElement>(null);
  const ink = useThemeInk(chartRef);
  return (
    <LabPanel
      title={t('social.transparency.evolution_title', 'Précision des réponses, mois par mois')}
      corner={
        <span className="flex items-center gap-1.5">
          <TrendingUp className="h-3.5 w-3.5" aria-hidden="true" /> Metric: Semantic Accuracy
        </span>
      }
    >
      <div className="h-[420px]" ref={chartRef}>
        {timeline.length >= 2 ? (
          <Plot
            data={[
              {
                x: timeline.map((d) => d.date),
                y: timeline.map((d) => d.accuracy),
                type: 'scatter',
                mode: 'lines',
                fill: 'tozeroy',
                line: { color: ink.warningInk, width: 4, shape: 'spline' },
                fillcolor: ink.a('warningInk', 0.15),
                hovertemplate: 'Accuracy: %{y:.0%}<extra></extra>',
              },
            ]}
            layout={{
              autosize: true,
              paper_bgcolor: 'rgba(0,0,0,0)',
              plot_bgcolor: 'rgba(0,0,0,0)',
              margin: { l: 44, r: 20, t: 10, b: 36 },
              xaxis: {
                gridcolor: ink.a('text', 0.05),
                tickfont: { color: ink.muted, size: 10 },
                showline: false,
                zeroline: false,
              },
              yaxis: {
                gridcolor: ink.a('text', 0.05),
                tickfont: { color: ink.muted, size: 10 },
                showline: false,
                zeroline: false,
                tickformat: '.0%',
              },
              font: { family: 'Montserrat', color: ink.text },
              hovermode: 'x unified',
              showlegend: false,
            }}
            config={{ responsive: true, displayModeBar: false }}
            style={{ width: '100%', height: '100%' }}
            useResizeHandler
          />
        ) : (
          <div className="flex h-full flex-col items-center justify-center text-center text-surface-muted">
            <TrendingUp className="mb-4 h-12 w-12 opacity-40" aria-hidden="true" />
            <p className="text-xs font-black uppercase tracking-widest">
              {t(
                'social.transparency.not_enough_data',
                'Pas encore assez d’évaluations pour tracer une courbe',
              )}
            </p>
            <p className="mt-1 text-[10px] font-bold uppercase tracking-widest text-surface-muted">
              {t(
                'social.transparency.chart_hint',
                "La courbe apparaîtra dès plusieurs cycles d'évaluation enregistrés.",
              )}
            </p>
          </div>
        )}
      </div>
    </LabPanel>
  );
};
