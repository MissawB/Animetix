import React from 'react';
import { Link } from 'react-router-dom';
import {
  ShieldAlert,
  Activity,
  BarChart2,
  Database,
  ShieldCheck,
  ArrowRight,
  Brain,
  Zap,
  Terminal,
  Trophy,
  Network,
  Wand2,
  Lock,
  Coins,
} from 'lucide-react';
import { Card } from '../../components/ui/Card';
import { Badge } from '../../components/ui/Badge';
import { AnimatedPage } from '../../components/ui/AnimatedPage';
import { useTranslation } from 'react-i18next';
import ClusterHealthPanel from './ClusterHealthPanel';

const MLOpsDashboard: React.FC = () => {
  const { t } = useTranslation();
  const adminModules = [
    {
      titleKey: 'admin.mlops.module_curation_title',
      titleDefault: 'Curation IA',
      descKey: 'admin.mlops.module_curation_desc',
      descDefault: 'Corrigez les dérives sémantiques et les contradictions du Knowledge Graph.',
      icon: ShieldAlert,
      path: '/admin/curation/',
      color: 'text-red-500',
      count: 12,
      status: 'Attention',
    },
    {
      titleKey: 'admin.mlops.module_health_title',
      titleDefault: 'Santé Système',
      descKey: 'admin.mlops.module_health_desc',
      descDefault: 'Monitoring en temps réel et pilotage des pipelines (Sync, Scrapers).',
      icon: Activity,
      path: '/admin/health/',
      color: 'text-cyan-500',
      status: 'Stable',
    },
    {
      titleKey: 'admin.mlops.module_eval_title',
      titleDefault: 'Évaluation IA',
      descKey: 'admin.mlops.module_eval_desc',
      descDefault: 'Benchmarks de régression et tests de qualité sémantique automatisés.',
      icon: BarChart2,
      path: '/admin/eval/',
      color: 'text-purple-500',
      status: 'Active',
    },
    {
      titleKey: 'admin.mlops.module_safety_title',
      titleDefault: 'Audit Sécurité',
      descKey: 'admin.mlops.module_safety_desc',
      descDefault: 'Surveillance des guardrails, blocages et tentatives de jailbreak.',
      icon: Lock,
      path: '/admin/safety/',
      color: 'text-red-500',
      status: 'Critique',
    },
    {
      titleKey: 'admin.mlops.module_gold_title',
      titleDefault: 'Gold Dataset',
      descKey: 'admin.mlops.module_gold_desc',
      descDefault: "Édition et validation des données d'entraînement haute fidélité (SOTA).",
      icon: Database,
      path: '/admin/gold-dataset/',
      color: 'text-amber-500',
      status: 'Actif',
    },
    {
      titleKey: 'admin.mlops.module_graph_title',
      titleDefault: 'Knowledge Graph',
      descKey: 'admin.mlops.module_graph_desc',
      descDefault: 'Gestion de Neo4j, résolution de conflits et audit de relations.',
      icon: Zap,
      path: '/admin/graph-debugger/',
      color: 'text-purple-500',
      status: 'Maintenance',
    },
    {
      titleKey: 'admin.mlops.module_ledger_title',
      titleDefault: 'Open Ledger',
      descKey: 'admin.mlops.module_ledger_desc',
      descDefault: 'Dashboard de transparence publique, éthique et coûts IA.',
      icon: ShieldCheck,
      path: '/social/transparency/',
      color: 'text-emerald-500',
      status: 'Public',
    },
    {
      titleKey: 'admin.mlops.module_sota_title',
      titleDefault: 'Benchmarks SOTA',
      descKey: 'admin.mlops.module_sota_desc',
      descDefault: 'Suivi des performances mondiales des modèles (ELO score, MMLU accuracy).',
      icon: Trophy,
      path: '/admin/sota-benchmark/',
      color: 'text-cyan-500',
      status: 'Global',
    },
    {
      titleKey: 'admin.mlops.module_healer_title',
      titleDefault: 'Graph Healer',
      descKey: 'admin.mlops.module_healer_desc',
      descDefault: 'Analyse et résolution des conflits de lore dans Neo4j.',
      icon: Network,
      path: '/admin/graph-debugger/',
      color: 'text-purple-500',
      status: 'Beta',
    },
    {
      titleKey: 'admin.mlops.module_dspy_title',
      titleDefault: 'Optimiseur DSPy',
      descKey: 'admin.mlops.module_dspy_desc',
      descDefault: 'Auto-optimisation des prompts et mutation de templates via DSPy.',
      icon: Wand2,
      path: '/admin/dspy/',
      color: 'text-blue-500',
      status: 'SOTA',
    },
    {
      titleKey: 'admin.mlops.module_ttc_title',
      titleDefault: 'Dynamic Budget TTC',
      descKey: 'admin.mlops.module_ttc_desc',
      descDefault:
        "Monitoring de la consommation et de l'efficacité cognitive (Test-Time Compute).",
      icon: Brain,
      path: '/admin/ttc-monitoring/',
      color: 'text-yellow-500',
      status: 'Actif',
    },
    {
      titleKey: 'admin.mlops.module_economics_title',
      titleDefault: 'Audit Économique',
      descKey: 'admin.mlops.module_economics_desc',
      descDefault: "Suivi de la masse monétaire, de l'inflation et de la vélocité des Berrix (Bx).",
      icon: Coins,
      path: '/admin/economics/',
      color: 'text-amber-500',
      status: 'Finance',
    },
  ];

  return (
    <AnimatedPage>
      <div className="max-w-7xl mx-auto px-6 py-16">
        <header className="mb-16 flex flex-col md:flex-row justify-between items-end gap-6">
          <div>
            <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-cyan-500/10 border border-cyan-500/20 text-[10px] font-black uppercase tracking-widest text-cyan-500 mb-4">
              <Terminal className="w-3 h-3" /> Command Center v4.0
            </div>
            <h1 className="text-7xl font-black italic manga-font tracking-tighter uppercase mb-2">
              MLOPS <span className="text-cyan-500 text-glow">DASHBOARD</span>
            </h1>
            <p className="text-xl font-bold opacity-30 uppercase tracking-[0.3em] leading-relaxed">
              {t(
                'admin.mlops.subtitle',
                "Pilotage de l'infrastructure neuronale et alignement éthique.",
              )}
            </p>
          </div>

          <div className="flex gap-4">
            <div className="text-right">
              <p className="text-[10px] font-black uppercase opacity-40 mb-1">Inference Cluster</p>
              <Badge
                variant="success"
                className="bg-emerald-500/10 text-emerald-500 border-emerald-500/20"
              >
                H100 x 8 ONLINE
              </Badge>
            </div>
          </div>
        </header>

        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6 mb-12">
          {adminModules.map((m) => (
            <Link key={m.titleKey} to={m.path} className="no-underline group">
              <Card
                padding="lg"
                className="h-full bg-gray-900/40 border-surface-text/5 hover:border-cyan-500/30 transition-all duration-300"
              >
                <div className="flex justify-between items-start mb-6">
                  <div
                    className={`p-3 rounded-xl bg-surface-text/5 group-hover:scale-110 transition-transform ${m.color}`}
                  >
                    <m.icon className="w-6 h-6" />
                  </div>
                  <Badge variant="neutral" className="text-[9px] uppercase font-black">
                    {m.status}
                  </Badge>
                </div>
                <h3 className="text-lg font-black italic manga-font uppercase mb-2 group-hover:text-cyan-400 transition-colors">
                  {t(m.titleKey, m.titleDefault)}
                </h3>
                <p className="text-[10px] font-bold opacity-40 uppercase leading-relaxed tracking-wider mb-6">
                  {t(m.descKey, m.descDefault)}
                </p>
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-1 text-cyan-500 text-[10px] font-black uppercase tracking-widest opacity-0 group-hover:opacity-100 transition-opacity">
                    {t('common.access', 'Accéder')} <ArrowRight className="w-3 h-3" />
                  </div>
                  {m.count && <span className="text-xs font-black text-red-500">{m.count}</span>}
                </div>
              </Card>
            </Link>
          ))}
        </div>

        {/* ── Cluster Health Dashboard ─────────────────────── */}
        <div className="mb-12">
          <ClusterHealthPanel />
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
          {/* Quick Metrics */}
          <Card padding="lg" className="lg:col-span-2 bg-black border-surface-text/10 shadow-2xl">
            <h3 className="text-xs font-black uppercase opacity-40 mb-8 tracking-widest flex items-center gap-2">
              <Activity className="w-4 h-4 text-cyan-400" />{' '}
              {t('admin.mlops.inf_metrics_title', "Métriques d'Inférence (Global)")}
            </h3>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-8">
              <div className="space-y-2">
                <p className="text-[10px] font-black uppercase opacity-30">
                  {t('admin.mlops.metric_latency', 'Latence Moyenne')}
                </p>
                <div className="flex items-end gap-2">
                  <span className="text-4xl font-black italic manga-font text-surface-text">
                    420
                  </span>
                  <span className="text-xs font-black opacity-30 mb-1">ms</span>
                </div>
                <div className="w-full h-1 bg-surface-text/5 rounded-full overflow-hidden">
                  <div className="w-[40%] h-full bg-cyan-500" />
                </div>
              </div>
              <div className="space-y-2">
                <p className="text-[10px] font-black uppercase opacity-30">
                  {t('admin.mlops.metric_hallucination', 'Taux de Hallucination')}
                </p>
                <div className="flex items-end gap-2">
                  <span className="text-4xl font-black italic manga-font text-emerald-400">
                    0.8
                  </span>
                  <span className="text-xs font-black opacity-30 mb-1">%</span>
                </div>
                <div className="w-full h-1 bg-surface-text/5 rounded-full overflow-hidden">
                  <div className="w-[15%] h-full bg-emerald-500" />
                </div>
              </div>
              <div className="space-y-2">
                <p className="text-[10px] font-black uppercase opacity-30">
                  {t('admin.mlops.metric_calls', 'Appels / min')}
                </p>
                <div className="flex items-end gap-2">
                  <span className="text-4xl font-black italic manga-font text-amber-400">
                    12.5k
                  </span>
                </div>
                <div className="w-full h-1 bg-surface-text/5 rounded-full overflow-hidden">
                  <div className="w-[70%] h-full bg-amber-500" />
                </div>
              </div>
            </div>
          </Card>

          {/* Neural Summary */}
          <Card
            padding="lg"
            className="bg-cyan-600 text-white border-none flex flex-col justify-between"
          >
            <div>
              <Brain className="w-12 h-12 mb-6" />
              <h3 className="text-2xl font-black italic manga-font uppercase mb-4 leading-tight">
                {t('admin.mlops.singularity_status', 'État de la Singularité')}
              </h3>
              <p className="text-sm font-bold italic opacity-90 leading-relaxed uppercase">
                {t(
                  'admin.mlops.singularity_desc',
                  'Les poids synaptiques globaux sont stables. Le cluster DPO a ingéré 4.2k corrections cette semaine, augmentant la précision sémantique de 12%.',
                )}
              </p>
            </div>
            <div className="mt-8 pt-8 border-t border-surface-text/20 flex justify-between items-center">
              <span className="text-[10px] font-black uppercase tracking-widest opacity-60">
                IA Trust Score
              </span>
              <span className="text-4xl font-black italic manga-font font-glow">98.4%</span>
            </div>
          </Card>
        </div>
      </div>
    </AnimatedPage>
  );
};

export default MLOpsDashboard;
