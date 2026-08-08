import React from 'react';
import Plot from '../../components/LazyPlot';
import { Data } from 'plotly.js';
import { Layers, Clock, ChevronRight, Target, BarChart3, Cpu, TrendingUp } from 'lucide-react';
import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { apiClient } from '../../utils/apiClient';
import { CardSkeleton } from '../../components/ui/Skeleton';
import { motion } from 'framer-motion';
import { useTranslation } from 'react-i18next';
import {
  LabPage,
  LabHeader,
  LabPanel,
  LabGuide,
  LAB_BTN_GHOST,
} from '../labs/components/shared/LabKit';
import { useThemeInk } from '../../hooks/useThemeInk';

/** Encre du module (synapse 型 du noyau cognitif) — accents de données.
 *  Consommée en CSS (cascade native), sans passer par le hook. */
const NEXUS_INK = 'rgb(var(--color-info-ink))';
const NEXUS_INK_SOFT = 'rgb(var(--color-info-ink) / 0.4)';
const NEXUS_INK_FAINT = 'rgb(var(--color-info-ink) / 0.1)';

interface StatBarProps {
  label: string;
  value: number;
  color: string;
}

const StatBar: React.FC<StatBarProps> = ({ label, value, color }) => (
  <div className="space-y-2">
    <div className="flex items-end justify-between">
      <span className="text-[9px] font-black uppercase tracking-widest text-surface-muted">
        {label}
      </span>
      <span className="text-xs font-black italic text-surface-text">
        {Math.round(value * 100)}%
      </span>
    </div>
    <div className="h-1.5 w-full overflow-hidden rounded-full bg-surface-text/10">
      <motion.div
        initial={{ width: 0 }}
        animate={{ width: `${value * 100}%` }}
        transition={{ duration: 1, ease: 'easeOut' }}
        className={`h-full ${color}`}
      />
    </div>
  </div>
);

interface ArchetypeData {
  id: string;
  aura_type: string;
  intensity: number;
  accent: string;
}

interface CognitiveStats {
  shonen_affinity: number;
  seinen_affinity: number;
  logic_consistency: number;
  memory_depth: number;
}

interface RecentSignal {
  context: string;
  is_positive: boolean;
}

interface DriftHistoryEntry {
  date: string;
  shonen: number;
  seinen: number;
}

interface ArchetypeNexusResponse {
  archetype: ArchetypeData;
  logical_rules: string[];
  recent_signals: RecentSignal[];
  cognitive_stats: CognitiveStats;
  drift_history: DriftHistoryEntry[];
}

const ArchetypeNexusPage: React.FC = () => {
  const { t } = useTranslation();
  const { data, isLoading, isError } = useQuery<ArchetypeNexusResponse>({
    queryKey: ['archetype-nexus'],
    queryFn: () => apiClient('/api/v1/cognition/archetype-nexus/'),
  });
  const chartRef = React.useRef<HTMLDivElement>(null);
  const ink = useThemeInk(chartRef);

  if (isLoading)
    return (
      <div className="flex min-h-screen w-full flex-col items-center justify-center bg-surface-bg">
        <CardSkeleton />
        <div className="mt-12 grid w-full max-w-7xl grid-cols-1 gap-8 px-6 md:grid-cols-3">
          <CardSkeleton />
          <CardSkeleton />
          <CardSkeleton />
        </div>
      </div>
    );

  if (isError || !data)
    return (
      <div className="flex min-h-screen w-full flex-col items-center justify-center bg-surface-bg text-center">
        <h2 className="font-manga text-3xl font-black uppercase italic text-accent-ink">
          {t('social.nexus.cognitive_failure', 'Défaillance Cognitive')}
        </h2>
        <p className="mt-4 text-sm leading-relaxed text-surface-muted">
          {t('social.nexus.sync_error', 'Impossible de synchroniser le profil neuronal.')}
        </p>
      </div>
    );

  const { archetype, logical_rules, recent_signals, cognitive_stats, drift_history } = data;

  const driftPlotData =
    drift_history && drift_history.length > 0
      ? [
          {
            x: drift_history.map((h) => h.date),
            y: drift_history.map((h) => h.shonen),
            name: 'Shonen',
            type: 'scatter',
            mode: 'lines+markers',
            line: { color: ink.warningInk, width: 3, shape: 'spline' },
            marker: { size: 8, color: ink.warningInk },
            hovertemplate: 'Shonen : %{y:.0%}<extra></extra>',
          },
          {
            x: drift_history.map((h) => h.date),
            y: drift_history.map((h) => h.seinen),
            name: 'Seinen',
            type: 'scatter',
            mode: 'lines+markers',
            line: { color: ink.infoInk, width: 3, shape: 'spline' },
            marker: { size: 8, color: ink.infoInk },
            hovertemplate: 'Seinen : %{y:.0%}<extra></extra>',
          },
        ]
      : [];

  return (
    <LabPage>
      <LabHeader
        glyph="型"
        code={t('social.nexus.header_code', 'Votre profil de goûts')}
        title="Archetype"
        accent="Nexus"
        lede={t(
          'social.nexus.subtitle',
          "Visualisation de votre empreinte sémantique et de vos biais narratifs déduits par l'IA.",
        )}
      />

      <div className="mb-12 grid grid-cols-1 gap-8 lg:grid-cols-12">
        {/* Colonne Gauche: Archétype Dominant & Aura */}
        <div className="space-y-8 lg:col-span-4">
          <LabPanel title={t('social.nexus.master_archetype', 'Votre profil dominant')}>
            <p className="mb-6 text-xs leading-relaxed text-surface-muted">
              {t(
                'social.nexus.master_archetype_desc',
                'Le style qui vous décrit le mieux en ce moment.',
              )}
            </p>
            <div className="text-center">
              <div
                className="mx-auto mb-6 flex h-28 w-28 items-center justify-center rounded-full border-2 bg-surface-bg text-5xl font-bold leading-none"
                style={{ borderColor: NEXUS_INK_SOFT, color: NEXUS_INK }}
                aria-hidden
              >
                型
              </div>
              <p className="font-manga text-2xl font-black uppercase italic tracking-tighter text-surface-text">
                {archetype.id.replace('_', ' ')}
              </p>
              <p className="mt-2 text-[10px] font-black uppercase tracking-widest text-surface-muted">
                {t('social.nexus.aura_intensity', "Aura: {{type}} ({{percent}}% d'intensité)", {
                  type: archetype.aura_type,
                  percent: Math.round(archetype.intensity * 100),
                })}
              </p>
            </div>
            <div className="mt-8 grid grid-cols-2 gap-4 border-t border-surface-text/10 pt-6">
              <div className="text-center">
                <p className="text-[9px] font-black uppercase tracking-[0.25em] text-surface-muted">
                  {t('social.nexus.stability', 'Stabilité')}
                </p>
                <p
                  className="font-manga mt-1 text-xl font-black italic"
                  style={{ color: NEXUS_INK }}
                >
                  92%
                </p>
                <p className="mt-1 text-[9px] leading-tight text-surface-muted/70">
                  {t('social.nexus.stability_hint', 'À quel point vos goûts restent constants.')}
                </p>
              </div>
              <div className="border-l border-surface-text/10 text-center">
                <p className="text-[9px] font-black uppercase tracking-[0.25em] text-surface-muted">
                  {t('social.nexus.convergence', 'Fiabilité')}
                </p>
                <p className="font-manga mt-1 text-xl font-black italic text-surface-text">
                  {t('social.nexus.convergence_high', 'HAUTE')}
                </p>
                <p className="mt-1 text-[9px] leading-tight text-surface-muted/70">
                  {t('social.nexus.convergence_hint', 'À quel point ce portrait est sûr de lui.')}
                </p>
              </div>
            </div>
          </LabPanel>

          <LabPanel
            title={t('social.nexus.neural_profile', 'Vos affinités')}
            corner={
              <span className="flex items-center gap-1.5">
                <BarChart3 className="h-3.5 w-3.5" aria-hidden="true" /> 4 axes
              </span>
            }
          >
            <p className="mb-6 text-xs leading-relaxed text-surface-muted">
              {t(
                'social.nexus.neural_profile_desc',
                'À quel point chaque trait vous correspond, de 0 à 100 %.',
              )}
            </p>
            <div className="space-y-6">
              <StatBar
                label={t('social.nexus.shonen_affinity', 'Goût pour le Shonen')}
                value={cognitive_stats.shonen_affinity}
                color="bg-[#FDB913]"
              />
              <StatBar
                label={t('social.nexus.seinen_affinity', 'Goût pour le Seinen')}
                value={cognitive_stats.seinen_affinity}
                color="bg-kon"
              />
              <StatBar
                label={t('social.nexus.logic_consistency', 'Cohérence de vos choix')}
                value={cognitive_stats.logic_consistency}
                color="bg-kon"
              />
              <StatBar
                label={t('social.nexus.memory_depth', "Profondeur d'historique")}
                value={Math.min(cognitive_stats.memory_depth / 50, 1)}
                color="bg-kon"
              />
            </div>
          </LabPanel>
        </div>

        {/* Colonne Droite: Graphique de Drift & Z3 Rules */}
        <div className="flex flex-col space-y-8 lg:col-span-8">
          {/* Archetype Drift Evolution (Le Graphique) */}
          <LabPanel
            title={t('social.nexus.drift_title', 'Évolution de vos goûts')}
            corner={
              <span className="flex items-center gap-1.5">
                <TrendingUp className="h-3.5 w-3.5" aria-hidden="true" />{' '}
                {t('social.nexus.drift_tag', 'évolution dans le temps')}
              </span>
            }
            className="flex flex-grow flex-col"
          >
            <p className="mb-6 text-xs leading-relaxed text-surface-muted">
              {t(
                'social.nexus.drift_desc',
                'Comment votre attrait pour le Shonen (action, héros qui progressent) et le Seinen (récits plus adultes et nuancés) a évolué au fil du temps.',
              )}
            </p>
            <div className="relative min-h-[300px] flex-grow" ref={chartRef}>
              {drift_history && drift_history.length > 0 ? (
                <Plot
                  data={driftPlotData as unknown as Data[]}
                  layout={{
                    autosize: true,
                    height: 300,
                    paper_bgcolor: 'rgba(0,0,0,0)',
                    plot_bgcolor: 'rgba(0,0,0,0)',
                    margin: { l: 48, r: 20, b: 40, t: 10 },
                    showlegend: true,
                    legend: { font: { color: ink.muted, size: 10 }, orientation: 'h', y: -0.2 },
                    // Une seule infobulle propre par date (les deux séries d'un coup),
                    // habillée aux couleurs de l'édition résolues plutôt que le blanc par défaut.
                    hovermode: 'x unified',
                    hoverlabel: {
                      bgcolor: ink.card,
                      bordercolor: ink.a('text', 0.15),
                      font: { color: ink.text, family: 'Inter, system-ui, sans-serif', size: 12 },
                      align: 'left',
                    },
                    xaxis: {
                      type: 'date',
                      hoverformat: '%d/%m/%Y',
                      gridcolor: ink.a('text', 0.05),
                      tickfont: { color: ink.muted, size: 8 },
                      showgrid: true,
                    },
                    yaxis: {
                      gridcolor: ink.a('text', 0.05),
                      tickfont: { color: ink.muted, size: 8 },
                      tickformat: '.0%',
                      range: [0, 1.1],
                      showgrid: true,
                    },
                  }}
                  config={{ responsive: true, displayModeBar: false }}
                  style={{ width: '100%' }}
                />
              ) : (
                <div className="absolute inset-0 flex flex-col items-center justify-center rounded-2xl border border-dashed border-surface-text/15 text-center text-surface-muted">
                  <TrendingUp className="mb-4 h-12 w-12 opacity-40" aria-hidden="true" />
                  <p className="text-[10px] font-black uppercase tracking-widest">
                    {t(
                      'social.nexus.insufficient_history',
                      'Historique insuffisant pour projection',
                    )}
                  </p>
                </div>
              )}
            </div>
          </LabPanel>

          {/* Z3 Deduced Rules */}
          <LabPanel
            title={t('social.nexus.rules_title', "Ce que l'IA en déduit")}
            corner={
              <span className="flex items-center gap-1.5">
                <Cpu className="h-3.5 w-3.5" aria-hidden="true" />{' '}
                {t('social.nexus.rules_tag', 'moteur logique')}
              </span>
            }
          >
            <div className="mb-6 flex items-center justify-between gap-4">
              <p className="text-xs leading-relaxed text-surface-muted">
                {t('social.nexus.z3_desc', 'Contraintes formelles déduites de vos interactions.')}
              </p>
              <Link to="/social/neuro-memory/" className={`${LAB_BTN_GHOST} flex-none`}>
                {t('social.nexus.manage', 'Gérer')}{' '}
                <ChevronRight className="h-3 w-3" aria-hidden="true" />
              </Link>
            </div>
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
              {logical_rules.map((rule: string, i: number) => (
                <motion.div
                  key={i}
                  initial={{ opacity: 0, y: 10 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ delay: i * 0.1 }}
                  className="flex items-center gap-4 rounded-xl border border-surface-text/10 bg-surface-bg p-4 transition-colors hover:border-kon/40"
                >
                  <div
                    className="flex h-8 w-8 flex-none items-center justify-center rounded-lg font-mono text-[10px] font-black"
                    style={{ backgroundColor: NEXUS_INK_FAINT, color: NEXUS_INK }}
                  >
                    {i + 1}
                  </div>
                  <code className="text-xs font-bold uppercase tracking-wider text-surface-text/80">
                    {rule}
                  </code>
                </motion.div>
              ))}
            </div>
          </LabPanel>
        </div>
      </div>

      {/* Bottom Section: Signals */}
      <LabPanel
        title={t('social.nexus.episodic_memory', 'Vos dernières interactions')}
        corner={
          <span className="flex items-center gap-1.5">
            <Clock className="h-3.5 w-3.5" aria-hidden="true" /> {recent_signals.length} signaux
          </span>
        }
      >
        <p className="mb-6 text-xs leading-relaxed text-surface-muted">
          {t(
            'social.nexus.episodic_desc',
            'Vos actions récentes qui ont fait bouger ce portrait, de la plus récente à la plus ancienne.',
          )}
        </p>
        <div className="relative space-y-6">
          <div className="absolute bottom-0 left-5 top-0 w-0.5 bg-surface-text/10" aria-hidden />

          {recent_signals.map((sig, i) => (
            <div key={i} className="relative flex gap-6">
              <div
                className={`relative z-10 flex h-10 w-10 shrink-0 items-center justify-center rounded-xl ${
                  sig.is_positive ? 'bg-[#FDB913]/15 text-warning-ink' : 'bg-shu/15 text-accent-ink'
                }`}
              >
                {sig.is_positive ? (
                  <Target className="h-5 w-5" aria-hidden="true" />
                ) : (
                  <Layers className="h-5 w-5" aria-hidden="true" />
                )}
              </div>
              <div className="flex-grow pt-2">
                <div className="mb-1 flex items-center justify-between">
                  <p
                    className={`text-[10px] font-black uppercase tracking-widest ${
                      sig.is_positive ? 'text-warning-ink' : 'text-accent-ink'
                    }`}
                  >
                    {sig.is_positive
                      ? t('social.nexus.positive_signal', 'A RENFORCÉ VOS GOÛTS')
                      : t('social.nexus.negative_signal', 'A NUANCÉ VOS GOÛTS')}
                  </p>
                  <span className="font-mono text-[8px] text-surface-muted">
                    STEP_0{recent_signals.length - i}
                  </span>
                </div>
                <p className="text-sm font-bold italic text-surface-text/80">"{sig.context}"</p>
              </div>
            </div>
          ))}

          {recent_signals.length === 0 && (
            <div className="py-12 text-center text-xs font-black uppercase tracking-widest text-surface-muted">
              {t('social.nexus.no_signal', 'Aucun signal indexé')}
            </div>
          )}
        </div>
      </LabPanel>

      {/* Comment lire cette page — repères en clair pour un non-spécialiste. */}
      <LabGuide
        steps={[
          {
            title: t('social.nexus.guide_1_title', 'Votre profil dominant'),
            body: t(
              'social.nexus.guide_1_body',
              'En haut à gauche : le style qui vous ressemble le plus en ce moment, et sa force.',
            ),
          },
          {
            title: t('social.nexus.guide_2_title', 'Vos affinités'),
            body: t(
              'social.nexus.guide_2_body',
              'Des barres de 0 à 100 % : plus la barre est longue, plus le trait vous correspond.',
            ),
          },
          {
            title: t('social.nexus.guide_3_title', "L'évolution"),
            body: t(
              'social.nexus.guide_3_body',
              'La courbe montre comment vos goûts ont bougé dans le temps. Survolez un point pour voir le détail d’une date.',
            ),
          },
          {
            title: t('social.nexus.guide_4_title', 'Les déductions'),
            body: t(
              'social.nexus.guide_4_body',
              'En bas : les règles que l’IA en tire, et vos dernières actions qui ont fait bouger le portrait.',
            ),
          },
        ]}
        note={t(
          'social.nexus.guide_note',
          'Rien n’est figé : ce portrait s’ajuste tout seul à mesure que vous jouez, forgez et débattez.',
        )}
      />
    </LabPage>
  );
};

export default ArchetypeNexusPage;
