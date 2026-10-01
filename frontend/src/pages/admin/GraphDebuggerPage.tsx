import React, { useState } from 'react';
import {
  Zap,
  RefreshCw,
  Layers,
  ShieldCheck,
  Search,
  Loader2,
  AlertTriangle,
  CheckCircle2,
  Network,
  GitMerge,
} from 'lucide-react';
import { useQuery, useMutation } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { graphService } from '../../features/graph/services/graphService';
import { Card } from '../../components/ui/Card';
import { Button } from '../../components/ui/Button';
import { Badge } from '../../components/ui/Badge';
import { AnimatedPage } from '../../components/ui/AnimatedPage';

import { GraphAudit } from '../../types';

const GraphDebuggerPage: React.FC = () => {
  const { t } = useTranslation();
  const [healingId, setHealingId] = useState('');
  const [healingType, setHealingType] = useState('Anime');
  // Doit refléter `MediaItem.MEDIA_TYPES` (backend/api/animetix/models/catalog.py) :
  // le backend rejette tout couple (type, id) qu'il ne sait pas retrouver.
  const MEDIA_TYPES = ['Anime', 'Manga', 'Character', 'Game', 'Actor', 'Movie'];

  const {
    data: audit,
    isLoading,
    isError,
    refetch,
  } = useQuery<GraphAudit>({
    queryKey: ['graph-audit'],

    queryFn: () => graphService.getDebugger(),
  });

  const cleanupMutation = useMutation({
    mutationFn: () => graphService.postDebugger({ action: 'cleanup' }),
    onSuccess: () => refetch(),
  });

  const healMutation = useMutation({
    // `media_type` accompagne l'id : la clé d'un média est (type, id) côté
    // backend — les identifiants repartent de zéro pour chaque type, donc un
    // id seul ne désigne aucun nœud, et la vue refuse la requête sans lui.
    mutationFn: ({ mediaId, mediaType }: { mediaId: string; mediaType: string }) =>
      graphService.postDebugger({
        action: 'heal',
        media_id: mediaId,
        media_type: mediaType,
      }),
    onSuccess: () => {
      setHealingId('');
      refetch();
    },
  });

  const mergeDuplicatesMutation = useMutation({
    mutationFn: () => graphService.postDebugger({ action: 'merge_duplicates' }),
    onSuccess: () => refetch(),
  });

  // Sans cette branche, un audit en échec (backend arrêté, 503) laissait la
  // page sur « Auditing Knowledge Graph... » pour toujours : `!audit` restait
  // vrai et rien ne disait que la requête avait échoué.
  if (isError)
    return (
      <div className="max-w-7xl mx-auto px-6 py-32 text-center">
        <h1 className="font-manga text-3xl font-black uppercase italic text-surface-text">
          {t('admin.graph.error_title', 'Audit indisponible')}
        </h1>
        <p className="mt-4 text-sm leading-relaxed text-surface-muted">
          {t(
            'admin.graph.error_desc',
            'Le service du graphe ne répond pas pour le moment. Réessayez dans un instant.',
          )}
        </p>
        <Button className="mt-8" onClick={() => refetch()}>
          {t('admin.graph.retry', 'Réessayer')}
        </Button>
      </div>
    );

  if (isLoading || !audit)
    return (
      <div className="max-w-7xl mx-auto px-6 py-32 flex flex-col items-center justify-center">
        <div className="w-16 h-16 border-4 border-purple-500 border-t-transparent rounded-full animate-spin mb-8 shadow-[0_0_20px_rgba(168,85,247,0.5)]"></div>
        <p className="text-sm font-black uppercase tracking-[0.3em] animate-pulse text-surface-text">
          {t('admin.graph.loading', 'Auditing Knowledge Graph...')}
        </p>
      </div>
    );

  return (
    <AnimatedPage>
      <div className="min-h-[calc(100vh-64px)] bg-surface-bg transition-colors duration-500 bg-manga-overlay">
        <div className="max-w-7xl mx-auto px-6 py-12">
          {/* Header */}
          <header className="mb-16 relative text-surface-text">
            <div className="absolute -top-24 -left-24 w-96 h-96 bg-purple-500/10 blur-[120px] rounded-full -z-10" />
            <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-surface-text/5 border border-surface-text/5 text-[10px] font-black uppercase tracking-widest text-info-ink mb-4">
              <Network className="w-3 h-3" />{' '}
              {t('admin.graph.protocol', 'Lore Consistency Protocol')}
            </div>
            <h1 className="text-7xl font-black italic manga-font tracking-tighter uppercase mb-4">
              GRAPH <span className="text-info-ink text-glow">HEALER</span>
            </h1>
            <p className="text-xl font-bold text-surface-muted uppercase tracking-[0.3em] max-w-2xl leading-relaxed">
              {t(
                'admin.graph.subtitle',
                'Diagnostic et résolution des conflits de lore dans la base Neo4j.',
              )}
            </p>
          </header>

          {/* Top Stats Dashboard */}
          <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-4 gap-8 mb-16 text-surface-text">
            <Card
              padding="lg"
              className="bg-surface-card border-none shadow-xl relative overflow-hidden group"
            >
              <div className="absolute -right-4 -bottom-4 opacity-5 group-hover:scale-110 transition-transform">
                <AlertTriangle className="w-32 h-32" />
              </div>
              <p className="text-[10px] font-black uppercase text-surface-muted mb-4 tracking-widest">
                {t('admin.graph.isolated', 'Isolated Nodes')}
              </p>
              <div className="flex items-baseline gap-2">
                <span className="text-6xl font-black italic manga-font">
                  {audit.isolated_nodes}
                </span>
                <span className="text-xs font-bold text-surface-muted uppercase">
                  {t('admin.graph.entities', 'Entities')}
                </span>
              </div>
              <p className="text-[10px] font-bold text-surface-muted mt-4 leading-relaxed uppercase">
                {t(
                  'admin.graph.isolated_desc',
                  'Nœuds sans aucune relation sémantique ou temporelle.',
                )}
              </p>
            </Card>

            <Card
              padding="lg"
              className="bg-surface-card border-none shadow-xl relative overflow-hidden group"
            >
              <div className="absolute -right-4 -bottom-4 opacity-5 group-hover:scale-110 transition-transform text-accent-ink">
                <Zap className="w-32 h-32" />
              </div>
              <p className="text-[10px] font-black uppercase mb-4 tracking-widest text-accent-ink">
                {t('admin.graph.conflicts', 'Lore Conflicts')}
              </p>
              <div className="flex items-baseline gap-2">
                <span className="text-6xl font-black italic manga-font text-accent-ink">
                  {audit.temporal_conflicts}
                </span>
                <span className="text-xs font-bold text-surface-muted uppercase">
                  {t('admin.graph.detected', 'Detected')}
                </span>
              </div>
              <p className="text-[10px] font-bold text-surface-muted mt-4 leading-relaxed uppercase">
                {t(
                  'admin.graph.conflicts_desc',
                  "Contradictions temporelles (ex: suites antérieures à l'original).",
                )}
              </p>
            </Card>

            <Card
              padding="lg"
              className="bg-surface-card border-none shadow-xl relative overflow-hidden group"
            >
              <div className="absolute -right-4 -bottom-4 opacity-5 group-hover:scale-110 transition-transform text-info-ink">
                <Layers className="w-32 h-32" />
              </div>
              <p className="text-[10px] font-black uppercase mb-4 tracking-widest text-info-ink">
                {t('admin.graph.orphans', 'Orphan Entities')}
              </p>
              <div className="flex items-baseline gap-2">
                <span className="text-6xl font-black italic manga-font text-info-ink">
                  {audit.orphan_entities}
                </span>
                <span className="text-xs font-bold text-surface-muted uppercase">
                  {t('admin.graph.entities', 'Entities')}
                </span>
              </div>
              <p className="text-[10px] font-bold text-surface-muted mt-4 leading-relaxed uppercase">
                {t(
                  'admin.graph.orphan_desc',
                  'Entités extraites non rattachées à un média parent.',
                )}
              </p>
            </Card>

            <Card
              padding="lg"
              className="bg-surface-card border-none shadow-xl relative overflow-hidden group"
            >
              <div className="absolute -right-4 -bottom-4 opacity-5 group-hover:scale-110 transition-transform text-info-ink">
                <GitMerge className="w-32 h-32" />
              </div>
              <p className="text-[10px] font-black uppercase mb-4 tracking-widest text-info-ink">
                {t('admin.graph.duplicates', 'Duplicate Entities')}
              </p>
              <div className="flex items-baseline gap-2">
                <span className="text-6xl font-black italic manga-font text-info-ink">
                  {audit.duplicate_entities ?? 0}
                </span>
                <span className="text-xs font-bold text-surface-muted uppercase">
                  {t('admin.graph.entities', 'Entities')}
                </span>
              </div>
              <p className="text-[10px] font-bold text-surface-muted mt-4 leading-relaxed uppercase">
                {t('admin.graph.duplicate_desc', 'Entités doublons possédant le même nom/titre.')}
              </p>
            </Card>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-12 gap-12 text-surface-text">
            {/* Actions & Healing */}
            <div className="lg:col-span-4 space-y-8">
              <Card padding="lg" className="text-surface-text border-none shadow-2xl">
                <h3 className="text-2xl font-black italic manga-font uppercase mb-6 flex items-center gap-3">
                  <ShieldCheck className="w-8 h-8" /> {t('admin.graph.auto_heal', 'Auto-Heal')}
                </h3>
                <p className="text-sm font-bold text-surface-muted leading-relaxed uppercase mb-8">
                  {t(
                    'admin.graph.cleanup_desc',
                    "Lancer un cycle de nettoyage global pour supprimer les bruits d'extraction et les contradictions logiques triviales.",
                  )}
                </p>
                <Button
                  // Ce bouton portait `bg-black`, qui ne rendait JAMAIS : le
                  // <Button variant="primary"> pose `bg-brand-primary` (bleu),
                  // et dans le CSS compilé sa règle est émise APRÈS `.bg-black`
                  // (78137 contre 74718 dans dist/assets/*.css) — à spécificité
                  // égale, la dernière gagne. La classe morte est retirée le
                  // 2026-08-24 : le bleu du variant est désormais la couleur
                  // DÉCLARÉE, non plus le résultat accidentel d'une cascade.
                  // La déclaration ci-dessous reste nécessaire — sur ce bleu
                  // (rgb(37 99 235), luminance 0.1532) elle fait lire à
                  // `text-surface-text` l'encre de nuit (crème) plutôt que celle
                  // du jour : 3.54:1 -> 4.58:1, compositing WCAG exact.
                  // Le survol est celui du variant (`hover:bg-brand-primary/90`,
                  // même famille que le repos). Jusqu'au 2026-09-11 la page y
                  // superposait `hover:bg-navy-900`, VIVANT (une variante
                  // l'emporte sur la base) : bleu au repos, navy au survol. Le
                  // variant définit déjà son survol ; la page n'a pas à en poser
                  // un autre. Garde : `GraphDebuggerPage.test.tsx`.
                  data-bs-theme="dark"
                  onClick={() => cleanupMutation.mutate()}
                  disabled={cleanupMutation.isPending}
                  fullWidth
                  className="text-surface-text py-6 rounded-2xl font-black italic text-lg uppercase shadow-xl hover:scale-105 active:scale-95 transition-all border-none"
                >
                  {cleanupMutation.isPending ? (
                    <Loader2 className="w-6 h-6 animate-spin" />
                  ) : (
                    t('admin.graph.cleanup_btn', 'EXECUTE CLEANUP')
                  )}
                </Button>
              </Card>

              <Card padding="lg" className="text-surface-text border-none shadow-2xl">
                <h3 className="text-2xl font-black italic manga-font uppercase mb-6 flex items-center gap-3">
                  <GitMerge className="w-8 h-8" /> {t('admin.graph.merge', 'Merge Duplicates')}
                </h3>
                <p className="text-sm font-bold text-surface-muted leading-relaxed uppercase mb-8">
                  {t(
                    'admin.graph.merge_desc',
                    'Fusionner les entités en doublon partageant le même nom et combiner leurs relations sémantiques.',
                  )}
                </p>
                <Button
                  // Même cas que EXECUTE CLEANUP ci-dessus, explication complète
                  // là-bas : `bg-black` était mort, il est retiré ; la
                  // déclaration reste, elle vaut 3.54:1 -> 4.58:1 ; le survol
                  // est celui du variant.
                  data-bs-theme="dark"
                  onClick={() => mergeDuplicatesMutation.mutate()}
                  disabled={mergeDuplicatesMutation.isPending}
                  fullWidth
                  className="text-surface-text py-6 rounded-2xl font-black italic text-lg uppercase shadow-xl hover:scale-105 active:scale-95 transition-all border-none"
                >
                  {mergeDuplicatesMutation.isPending ? (
                    <Loader2 className="w-6 h-6 animate-spin" />
                  ) : (
                    'MERGE DUPLICATES'
                  )}
                </Button>
              </Card>

              <Card padding="lg" className="bg-surface-card border-none shadow-xl">
                <h3 className="text-xs font-black uppercase text-surface-muted mb-8 tracking-widest flex items-center gap-2">
                  <Search className="w-4 h-4 text-info-ink" /> Manual Healing
                </h3>
                <div className="space-y-6">
                  <div className="relative">
                    <input
                      type="text"
                      value={healingId}
                      onChange={(e) => setHealingId(e.target.value)}
                      aria-label="Identifiant du média à réparer"
                      placeholder="Media ID (ex: 123)"
                      className="w-full bg-gray-50 dark:bg-black/20 border-2 border-surface-text/5 rounded-2xl px-6 py-4 text-sm font-bold focus:border-purple-500 outline-none transition-all"
                    />
                  </div>
                  <div className="relative">
                    <select
                      value={healingType}
                      onChange={(e) => setHealingType(e.target.value)}
                      aria-label="Type du média à réparer"
                      className="w-full bg-gray-50 dark:bg-black/20 border-2 border-surface-text/5 rounded-2xl px-6 py-4 text-sm font-bold focus:border-purple-500 outline-none transition-all"
                    >
                      {MEDIA_TYPES.map((type) => (
                        <option key={type} value={type}>
                          {type}
                        </option>
                      ))}
                    </select>
                  </div>
                  <Button
                    onClick={() =>
                      healMutation.mutate({ mediaId: healingId, mediaType: healingType })
                    }
                    disabled={!healingId || healMutation.isPending}
                    fullWidth
                    className="bg-surface-text text-surface-bg hover:scale-105 py-4 rounded-xl font-black italic uppercase tracking-wider transition-all"
                  >
                    {healMutation.isPending ? (
                      <Loader2 className="w-5 h-5 animate-spin" />
                    ) : (
                      'RECONSTRUCT NODE'
                    )}
                  </Button>
                </div>
              </Card>
            </div>

            {/* Conflicts List */}
            <div className="lg:col-span-8">
              <Card
                padding="none"
                className="bg-surface-card border-none rounded-[3rem] overflow-hidden shadow-2xl"
              >
                <header className="px-12 py-8 border-b border-surface-text/5 flex justify-between items-center text-surface-text">
                  <h3 className="text-2xl font-black italic manga-font uppercase flex items-center gap-3">
                    <Zap className="w-6 h-6 text-accent-ink" /> Critical Conflicts
                  </h3>
                  <Badge
                    variant="neutral"
                    className="bg-red-500/10 text-accent-ink border-none uppercase font-black italic"
                  >
                    TOP 5
                  </Badge>
                </header>

                <div className="p-8">
                  {audit.details && audit.details.length > 0 ? (
                    <div className="space-y-4">
                      {audit.details.map(
                        (
                          conflict: { t1: string; y1: number; t2: string; y2: number },
                          i: number,
                        ) => (
                          <div
                            key={i}
                            className="group p-6 bg-gray-50 dark:bg-black/20 rounded-[2rem] border border-surface-text/5 hover:border-red-500/30 transition-all text-surface-text"
                          >
                            <div className="flex items-center justify-between gap-6">
                              <div className="flex-1">
                                <div className="flex items-center gap-3 mb-2">
                                  <span className="text-sm font-black italic uppercase text-accent-ink">
                                    {conflict.t1}
                                  </span>
                                  <Badge
                                    variant="neutral"
                                    className="bg-black/5 dark:bg-surface-text/5 border-none text-[8px] text-surface-text"
                                  >
                                    {conflict.y1}
                                  </Badge>
                                </div>
                                <div className="flex items-center gap-4 py-1">
                                  <div className="h-px flex-grow bg-black/5 dark:bg-surface-text/5" />
                                  <span className="text-[8px] font-black text-surface-muted uppercase tracking-[0.3em]">
                                    CONTRA-SEQUEL
                                  </span>
                                  <div className="h-px flex-grow bg-black/5 dark:bg-surface-text/5" />
                                </div>
                                <div className="flex items-center gap-3 mt-2">
                                  <span className="text-sm font-black italic uppercase">
                                    {conflict.t2}
                                  </span>
                                  <Badge
                                    variant="neutral"
                                    className="bg-black/5 dark:bg-surface-text/5 border-none text-[8px] text-surface-text"
                                  >
                                    {conflict.y2}
                                  </Badge>
                                </div>
                              </div>
                              <div className="w-12 h-12 rounded-2xl bg-red-500/10 flex items-center justify-center text-accent-ink group-hover:scale-110 transition-transform">
                                <RefreshCw className="w-6 h-6" />
                              </div>
                            </div>
                          </div>
                        ),
                      )}
                    </div>
                  ) : (
                    <div className="py-24 text-center text-surface-text">
                      <CheckCircle2 className="w-20 h-20 text-green-800 dark:text-green-400 mx-auto mb-6" />
                      <h4 className="text-2xl font-black italic manga-font uppercase text-surface-muted">
                        No critical conflicts
                      </h4>
                    </div>
                  )}
                </div>
              </Card>
            </div>
          </div>
        </div>
      </div>
    </AnimatedPage>
  );
};

export default GraphDebuggerPage;
