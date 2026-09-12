import React from 'react';
import { Link } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { AnimatedPage } from '../../components/ui/AnimatedPage';
import { useAuthStore } from '../../store/authStore';
import { usePassiveMiningStore } from '../../store/passiveMiningStore';
import { PassiveAdMiner } from '../../features/billing/components/PassiveAdMiner';
import { apiClient } from '../../utils/apiClient';
import type { WalletLedgerResponse } from '../../features/billing/types/walletTypes';
import { BerrixLedger, type LedgerDirection } from './components/BerrixLedger';

/**
 * Les Berrix : le carnet de compte (通帳) du site.
 *
 * Une seule page pour `/pricing/` et `/power-station/`. Elle dit ce que sont
 * les Berrix, comment on en gagne, ce que coûte chaque fonction — lu en direct
 * sur `/api/v1/billing/costs/`, jamais recopié — et le carnet des transactions.
 *
 * Ce qu'elle ne propose plus, parce que rien ne le portait : la « recharge
 * active » (un minuteur de 15 s sans aucune pub, que le backend refuse hors
 * DEBUG), le « Boost » (un `tier=premium` que rien ne lit), les dons (Patreon
 * inexistant, badge donné sans vérification). Le crédit quotidien, seul vrai
 * service de l'ancienne page /sponsors/, vit ici.
 */

interface CostsResponse {
  feature_costs: Record<string, number>;
  daily_grant_bx: number;
  daily_grant_cooldown_hours: number;
  mining_reward_bx: number;
  mining_cooldown_seconds: number;
}

const prose = 'text-[17px] leading-[1.65] text-surface-text max-w-[62ch]';
const sectionTitle =
  'font-manga font-black italic uppercase tracking-tight text-xl md:text-2xl text-surface-text';
const inlineLink = 'text-accent-ink underline underline-offset-4 decoration-1';
const primaryButton =
  'inline-flex items-center justify-center rounded-[2px] bg-shu px-5 py-2.5 font-manga text-sm font-black uppercase italic text-on-accent hover:bg-shu-bright focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent-ink disabled:cursor-not-allowed disabled:opacity-50';
const quietButton =
  'inline-flex items-center justify-center rounded-[2px] border-2 border-surface-text px-4 py-2 font-manga text-sm font-black uppercase italic text-surface-text hover:bg-surface-text hover:text-surface-bg focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent-ink';

const BerrixPage: React.FC = () => {
  const { t, i18n } = useTranslation();
  const queryClient = useQueryClient();
  const user = useAuthStore((s) => s.user);
  const refetchUser = useAuthStore((s) => s.refetchUser);
  const mining = usePassiveMiningStore();

  const [direction, setDirection] = React.useState<LedgerDirection>('all');
  const [page, setPage] = React.useState(1);
  const [dailyNote, setDailyNote] = React.useState<string | null>(null);

  const numberFmt = new Intl.NumberFormat(i18n.language);

  const costs = useQuery<CostsResponse>({
    queryKey: ['berrix-costs'],
    queryFn: () => apiClient('/api/v1/billing/costs/', { skipToast: true }),
    staleTime: 60 * 60 * 1000,
  });

  const ledger = useQuery<WalletLedgerResponse>({
    queryKey: ['berrix-ledger', direction, page],
    enabled: Boolean(user),
    queryFn: () =>
      apiClient(
        `/api/v1/billing/wallet/balance/?${new URLSearchParams({
          page: String(page),
          page_size: '10',
          direction,
        })}`,
      ),
  });

  const dailyCredit = useMutation({
    mutationFn: () =>
      apiClient('/api/v1/profiles/refill_quota/', { method: 'POST', skipToast: true }) as Promise<{
        new_balance?: number;
      }>,
    onSuccess: async () => {
      setDailyNote(
        t('billing.berrix.earn.daily_done', '+{{n}} Bx, crédités.', {
          n: numberFmt.format(costs.data?.daily_grant_bx ?? 1000),
        }),
      );
      await refetchUser();
      queryClient.invalidateQueries({ queryKey: ['berrix-ledger'] });
    },
    onError: (error: Error & { status?: number }) => {
      setDailyNote(
        error.status === 429
          ? t('billing.berrix.earn.daily_taken', 'Déjà pris : {{when}}', {
              when: error.message,
            })
          : t('billing.berrix.earn.daily_error', 'Le crédit n’a pas pu être pris. Réessayez.'),
      );
    },
  });

  const dailyBx = costs.data?.daily_grant_bx ?? 1000;
  const dailyHours = costs.data?.daily_grant_cooldown_hours ?? 24;
  const miningBx = costs.data?.mining_reward_bx ?? 10;
  const miningMinutes = Math.round((costs.data?.mining_cooldown_seconds ?? 180) / 60);

  // Les fonctions montrées, avec leur nom pour la personne. Les clés absentes
  // de cette liste (ex. `akinetix_rl`, dont le prélèvement a été retiré) ne
  // sont pas affichées : on ne publie pas un prix qui n'est pas facturé.
  const costLabels: Record<string, string> = {
    vision_clip: t('billing.berrix.costs.vision_clip', 'Vision Quest, une analyse'),
    paradox: t('billing.berrix.costs.paradox', 'Le Paradoxe, une partie'),
    vs_battle: t('billing.berrix.costs.vs_battle', 'Versus Battle, un combat'),
    sketchix_score: t('billing.berrix.costs.sketchix_score', 'Sketchix, une note'),
    animinator: t('billing.berrix.costs.animinator', 'Animinator, une partie'),
    companion: t('billing.berrix.costs.companion', 'Compagnon, un message'),
    agentic_rag: t('billing.berrix.costs.agentic_rag', 'Recherche IA, une question'),
    knowledge_graph: t('billing.berrix.costs.knowledge_graph', 'Graphe, une exploration'),
    manga_clean: t('billing.berrix.costs.manga_clean', 'Manga, nettoyage d’une page'),
    manga_translate: t('billing.berrix.costs.manga_translate', 'Manga, traduction d’une page'),
    manga_voice: t('billing.berrix.costs.manga_voice', 'Manga, lecture à voix haute'),
    vn_script: t('billing.berrix.costs.vn_script', 'Forge, un scénario'),
    creative_fusion: t('billing.berrix.costs.creative_fusion', 'Forge, une fusion'),
    voice_clone: t('billing.berrix.costs.voice_clone', 'Voix clonée'),
    speech_to_speech: t('billing.berrix.costs.speech_to_speech', 'Parole vers parole'),
    voice_ingest: t('billing.berrix.costs.voice_ingest', 'Voix, ingestion'),
    soundscape: t('billing.berrix.costs.soundscape', 'Paysage sonore'),
    multiverse_synth: t('billing.berrix.costs.multiverse_synth', 'Multivers, une synthèse'),
    depth_estimation: t('billing.berrix.costs.depth_estimation', 'Profondeur d’une image'),
    image_to_3d: t('billing.berrix.costs.image_to_3d', 'Image vers 3D'),
    cinematic_3d: t('billing.berrix.costs.cinematic_3d', 'Reconstruction cinématique'),
    style_transfer: t('billing.berrix.costs.style_transfer', 'Transfert de style'),
    tree_of_thoughts: t('billing.berrix.costs.tree_of_thoughts', 'Arbre de pensées'),
    ai_debate: t('billing.berrix.costs.ai_debate', 'Débat IA'),
    cove_oracle: t('billing.berrix.costs.cove_oracle', 'Oracle de la Crique'),
    neural_diagnostics: t('billing.berrix.costs.neural_diagnostics', 'Diagnostics neuronaux'),
    counterfactual: t('billing.berrix.costs.counterfactual', 'Simulateur contrefactuel'),
  };
  // Cinq familles, pour lire la page d'un coup d'œil ; la fourchette de
  // chacune est calculée sur les vraies valeurs de l'API.
  const families: { key: string; label: string; keys: string[] }[] = [
    {
      key: 'games',
      label: t('billing.berrix.costs.family_games', 'Les jeux à IA'),
      keys: ['vision_clip', 'paradox', 'vs_battle', 'sketchix_score', 'animinator'],
    },
    {
      key: 'assist',
      label: t('billing.berrix.costs.family_assist', 'Compagnon, recherche, graphe'),
      keys: ['companion', 'agentic_rag', 'knowledge_graph'],
    },
    {
      key: 'manga',
      label: t('billing.berrix.costs.family_manga', 'Lecteur de manga'),
      keys: ['manga_clean', 'manga_translate', 'manga_voice'],
    },
    {
      key: 'forge',
      label: t('billing.berrix.costs.family_forge', 'Forge et voix'),
      keys: ['vn_script', 'creative_fusion', 'voice_clone', 'speech_to_speech', 'voice_ingest'],
    },
    {
      key: 'labs',
      label: t('billing.berrix.costs.family_labs', 'Labs de création et 3D'),
      keys: [
        'soundscape',
        'multiverse_synth',
        'depth_estimation',
        'image_to_3d',
        'cinematic_3d',
        'style_transfer',
        'tree_of_thoughts',
        'ai_debate',
        'cove_oracle',
        'neural_diagnostics',
        'counterfactual',
      ],
    },
  ];
  const table = costs.data?.feature_costs ?? {};
  const familyRows = families
    .map((f) => ({
      ...f,
      rows: f.keys
        .filter((k) => k in table && k in costLabels)
        .map((k) => [k, table[k]] as const)
        .sort((x, y) => x[1] - y[1]),
    }))
    .filter((f) => f.rows.length > 0);
  const rangeLabel = (rows: readonly (readonly [string, number])[]) => {
    const min = rows[0][1];
    const max = rows[rows.length - 1][1];
    return min === max
      ? t('billing.berrix.costs.single', '{{n}} Bx', { n: numberFmt.format(min) })
      : t('billing.berrix.costs.range', '{{min}} à {{max}} Bx', {
          min: numberFmt.format(min),
          max: numberFmt.format(max),
        });
  };

  const mmss = (seconds: number) =>
    `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`;

  return (
    <AnimatedPage>
      <PassiveAdMiner />
      <div className="min-h-[calc(100vh-64px)] bg-surface-bg text-surface-text">
        <div className="max-w-5xl mx-auto px-6 py-14 md:py-20">
          <header className="mb-14">
            <div className="flex items-start gap-4">
              <span className="explore-stamp -rotate-2 mt-2 shrink-0" aria-hidden>
                貯
              </span>
              <h1 className="font-manga font-black italic uppercase tracking-tighter text-4xl md:text-5xl lg:text-6xl leading-[0.95] max-w-[18ch] text-surface-text">
                {t('billing.berrix.title', 'Les Berrix ne s’achètent pas.')}
              </h1>
            </div>
            <p
              className={`mt-6 ${prose} text-lg md:text-xl leading-[1.55] text-surface-muted font-medium`}
            >
              {t(
                'billing.berrix.intro',
                'Ce sont les crédits qui paient le GPU quand vous appelez l’IA du site. On les gagne en jouant et en étant là ; ils ne coûtent rien et ne valent rien ailleurs.',
              )}
            </p>
            {user && (
              <p className="mt-6 text-[17px]">
                {t('billing.berrix.balance', 'Votre solde :')}{' '}
                <span className="font-manga text-2xl font-black italic tabular-nums">
                  {numberFmt.format(user.wallet_balance ?? 0)} Bx
                </span>
              </p>
            )}
          </header>

          <div className="space-y-14">
            <section aria-labelledby="berrix-earn">
              <h2 id="berrix-earn" className={sectionTitle}>
                {t('billing.berrix.earn.heading', 'Comment on en gagne')}
              </h2>
              <dl className="mt-5 max-w-3xl border-t-2 border-surface-text text-[15px] leading-snug">
                <div className="border-b border-dotted border-surface-text/40 py-3 sm:grid sm:grid-cols-[minmax(0,1fr)_minmax(0,1.4fr)] sm:gap-x-6">
                  <dt className="font-semibold text-surface-text">
                    {t('billing.berrix.earn.daily', 'Le crédit du jour')}
                  </dt>
                  <dd className="mt-1 sm:mt-0">
                    <span>
                      {t('billing.berrix.earn.daily_value', '{{n}} Bx, une fois par {{h}} h', {
                        n: numberFmt.format(dailyBx),
                        h: dailyHours,
                      })}
                    </span>
                    <span className="mt-2 flex flex-wrap items-center gap-3">
                      {user ? (
                        <>
                          <button
                            type="button"
                            className={primaryButton}
                            disabled={dailyCredit.isPending}
                            onClick={() => dailyCredit.mutate()}
                          >
                            {t('billing.berrix.earn.daily_cta', 'Prendre mon crédit')}
                          </button>
                          {dailyNote && (
                            <span role="status" className="text-surface-muted">
                              {dailyNote}
                            </span>
                          )}
                        </>
                      ) : (
                        <Link to="/auth/login/" className={inlineLink}>
                          {t('billing.berrix.earn.login', 'Connectez-vous pour le prendre')}
                        </Link>
                      )}
                    </span>
                  </dd>
                </div>
                <div className="border-b border-dotted border-surface-text/40 py-3 sm:grid sm:grid-cols-[minmax(0,1fr)_minmax(0,1.4fr)] sm:gap-x-6">
                  <dt className="font-semibold text-surface-text">
                    {t('billing.berrix.earn.presence', 'La présence')}
                  </dt>
                  <dd className="mt-1 sm:mt-0">
                    <span>
                      {t(
                        'billing.berrix.earn.presence_value',
                        '{{n}} Bx toutes les {{m}} minutes passées sur le site',
                        { n: numberFmt.format(miningBx), m: miningMinutes },
                      )}
                    </span>
                    {user && (
                      <span className="mt-2 flex flex-wrap items-center gap-3">
                        <button
                          type="button"
                          className={quietButton}
                          aria-pressed={mining.isEnabled}
                          onClick={() => mining.setEnabled(!mining.isEnabled)}
                        >
                          {mining.isEnabled
                            ? t('billing.berrix.earn.presence_on', 'Activée')
                            : t('billing.berrix.earn.presence_off', 'Désactivée')}
                        </button>
                        {mining.isEnabled && (
                          <span className="text-surface-muted tabular-nums">
                            {t('billing.berrix.earn.presence_next', 'prochain crédit dans {{t}}', {
                              t: mmss(mining.timeLeft),
                            })}
                          </span>
                        )}
                      </span>
                    )}
                  </dd>
                </div>
              </dl>
            </section>

            <section aria-labelledby="berrix-costs">
              <h2 id="berrix-costs" className={sectionTitle}>
                {t('billing.berrix.costs.heading', 'Ce que ça coûte')}
              </h2>
              <p className={`mt-4 ${prose}`}>
                {t(
                  'billing.berrix.costs.lede',
                  'Les jeux de logique et le lecteur ne coûtent rien. Chaque appel à l’IA débite le compte du prix ci-dessous, une fois le résultat rendu — une panne n’est jamais facturée.',
                )}
              </p>
              {costs.isLoading ? (
                <p className="mt-5 text-[15px] text-surface-muted">
                  {t('billing.berrix.costs.loading', 'Lecture des prix…')}
                </p>
              ) : costs.isError ? (
                <p className="mt-5 text-[15px]">
                  {t(
                    'billing.berrix.costs.error',
                    'Les prix n’ont pas pu être lus. Rechargez la page.',
                  )}
                </p>
              ) : (
                <div className="mt-5 max-w-3xl border-t-2 border-surface-text text-[15px] leading-snug">
                  {familyRows.map((f, i) => (
                    <details
                      key={f.key}
                      open={i === 0}
                      className="group border-b border-dotted border-surface-text/40"
                    >
                      <summary className="flex cursor-pointer list-none items-baseline justify-between gap-4 py-3 marker:content-none [&::-webkit-details-marker]:hidden">
                        <span className="text-surface-text">
                          <span
                            aria-hidden
                            className="mr-2 inline-block text-[11px] transition-transform group-open:rotate-90"
                          >
                            ▶
                          </span>
                          {f.label}
                        </span>
                        <span className="shrink-0 text-right tabular-nums text-surface-text">
                          {rangeLabel(f.rows)}
                        </span>
                      </summary>
                      <dl className="mb-3 ml-5 border-l border-surface-text/30 pl-4 text-[14px]">
                        {f.rows.map(([key, bx]) => (
                          <div key={key} className="flex items-baseline justify-between gap-4 py-1">
                            <dt className="text-surface-muted">{costLabels[key]}</dt>
                            <dd className="shrink-0 tabular-nums text-surface-text">
                              {numberFmt.format(bx)} Bx
                            </dd>
                          </div>
                        ))}
                      </dl>
                    </details>
                  ))}
                </div>
              )}
            </section>

            <section aria-labelledby="berrix-ledger">
              <div className="flex items-start gap-3">
                <span className="explore-stamp -rotate-2 mt-1 shrink-0" aria-hidden>
                  帳
                </span>
                <h2 id="berrix-ledger" className={sectionTitle}>
                  {t('billing.berrix.ledger.heading', 'Le carnet')}
                </h2>
              </div>
              {user ? (
                <div className="mt-5">
                  <BerrixLedger
                    history={ledger.data?.history ?? []}
                    isLoading={ledger.isLoading}
                    isError={ledger.isError}
                    direction={direction}
                    setDirection={setDirection}
                    page={page}
                    totalPages={ledger.data?.pagination?.total_pages ?? 1}
                    setPage={setPage}
                  />
                </div>
              ) : (
                <p className={`mt-4 ${prose}`}>
                  <Link to="/auth/login/" className={inlineLink}>
                    {t('billing.berrix.ledger.login', 'Connectez-vous')}
                  </Link>{' '}
                  {t('billing.berrix.ledger.login_end', 'pour voir votre carnet.')}
                </p>
              )}
            </section>
          </div>
        </div>
      </div>
    </AnimatedPage>
  );
};

export default BerrixPage;
