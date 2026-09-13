import React, { useEffect } from 'react';
import { Link } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { AnimatedPage } from '../../components/ui/AnimatedPage';
import { apiClient } from '../../utils/apiClient';
import { useAuthStore } from '../../store/authStore';
import { usePersonalizationStore } from '../../store/personalizationStore';
import { Specimen } from './aura/AuraSpecimen';

/**
 * Votre aura (気) — ce que le site retient de vous, et comment.
 *
 * L'« archétype » est un comptage de mots (shonen, cyberpunk, tsundere…) dans
 * ce que vous faites : le style de vos fusions, la cible de vos parties, vos
 * souvenirs, vos retours. Il teinte les cartes (l'aura), l'accent et la
 * police. La page montre l'aura sur un spécimen de carte — la même animation
 * que `DynamicAuraWrapper` applique aux vraies cartes —, le comptage en barres
 * d'encre, la main sur le réglage, et les signaux de retour s'il y en a.
 *
 * Elle remplace « Archetype Nexus » (affinités 85 % / 42 %, cohérence 92 %,
 * stabilité, fiabilité « HAUTE » et courbe d'évolution : des constantes) et
 * « Neuro-Memory » (règles Z3 « shonen == True », confiance 0,95 fixe), qui
 * répond 410.
 */

interface TallyRow {
  archetype: string;
  feedback: number;
  games: number;
  fusions: number;
  memories: number;
  score: number;
}

interface Signal {
  id: number;
  context: string;
  is_positive: boolean;
  is_ignored: boolean;
  created_at: string | null;
}

interface AuraResponse {
  archetype: {
    id: string;
    accent: string;
    aura_type: string;
    intensity: number;
    font_vibe: string;
  };
  mode: 'auto' | 'manual';
  manual_archetype?: string | null;
  tally: TallyRow[];
  signals: Signal[];
  archetypes: string[];
}

const prose = 'text-[17px] leading-[1.65] text-surface-text max-w-[62ch]';
const sectionTitle =
  'font-manga font-black italic uppercase tracking-tight text-xl md:text-2xl text-surface-text';
const inlineLink = 'text-accent-ink underline underline-offset-4 decoration-1';
const wordButton =
  'text-accent-ink underline underline-offset-4 decoration-1 hover:text-surface-text disabled:cursor-not-allowed disabled:opacity-50';
const quietButton =
  'inline-flex items-center justify-center rounded-[2px] border-2 border-surface-text px-4 py-2 font-manga text-sm font-black uppercase italic text-surface-text hover:bg-surface-text hover:text-surface-bg disabled:cursor-not-allowed disabled:opacity-50';
const choice = (on: boolean) =>
  `rounded-[2px] border-2 px-3 py-1.5 text-[15px] font-semibold ${
    on
      ? 'border-shu bg-shu text-on-accent'
      : 'border-surface-text/30 text-surface-text hover:border-surface-text'
  }`;

const ArchetypeNexusPage: React.FC = () => {
  const { t } = useTranslation();
  const user = useAuthStore((s) => s.user);
  const qc = useQueryClient();
  const settings = usePersonalizationStore((s) => s.settings);
  const updateSettings = usePersonalizationStore((s) => s.updateSettings);
  const fetchSettings = usePersonalizationStore((s) => s.fetchSettings);
  const enabled = usePersonalizationStore((s) => s.isPersonalizationEnabled);
  const setEnabled = usePersonalizationStore((s) => s.setPersonalizationEnabled);

  useEffect(() => {
    if (user) void fetchSettings();
  }, [user, fetchSettings]);

  const aura = useQuery<AuraResponse>({
    queryKey: ['aura'],
    queryFn: () => apiClient('/api/v1/cognition/archetype-nexus/'),
    enabled: Boolean(user),
  });

  const signalAction = useMutation({
    mutationFn: (body: { action: 'revoke' | 'restore' | 'reset'; feedback_id?: number }) =>
      apiClient('/api/v1/cognition/neuro-memory/', {
        method: 'POST',
        body: JSON.stringify(body),
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['aura'] }),
  });

  const archetypeName = (id: string) => t(`social.aura.archetypes.${id}`, id.replace(/_/g, ' '));
  const auraName = (kind: string) => t(`social.aura.kinds.${kind}`, kind);
  const mentions = (row: TallyRow) =>
    [
      row.fusions > 0 &&
        t('social.aura.count_fusions', '{{count}} fusions', { count: row.fusions }),
      row.games > 0 && t('social.aura.count_games', '{{count}} parties', { count: row.games }),
      row.memories > 0 &&
        t('social.aura.count_memories', '{{count}} souvenirs', { count: row.memories }),
      row.feedback > 0 &&
        t('social.aura.count_feedback', '{{count}} retours', { count: row.feedback }),
    ]
      .filter(Boolean)
      .join(', ');

  const data = aura.data;
  const dominant = data?.archetype;
  // Le spécimen montre ce que les vraies cartes montrent : rien quand l'aura
  // est coupée (`DynamicAuraWrapper` lit le même drapeau).
  const tallyNeutral = !dominant || dominant.id === 'default';
  const specimen = enabled ? dominant : undefined;
  const isNeutral = !specimen || specimen.id === 'default';
  const topScore = data?.tally[0]?.score ?? 1;

  return (
    <AnimatedPage>
      <div className="min-h-[calc(100vh-64px)] bg-surface-bg text-surface-text">
        <div className="max-w-5xl mx-auto px-6 py-14 md:py-20">
          <header className="mb-12 grid gap-10 md:grid-cols-[minmax(0,1fr)_auto] md:items-start">
            <div>
              <div className="flex items-start gap-4">
                <span className="explore-stamp -rotate-2 mt-2 shrink-0" aria-hidden>
                  気
                </span>
                <h1 className="font-manga font-black italic uppercase tracking-tighter text-4xl md:text-5xl lg:text-6xl leading-[0.95] max-w-[18ch] text-surface-text">
                  {t('social.aura.title', 'Votre aura.')}
                </h1>
              </div>
              <p
                className={`mt-6 ${prose} text-lg md:text-xl leading-[1.55] text-surface-muted font-medium`}
              >
                {t(
                  'social.aura.intro',
                  'Le site compte les mots qui reviennent dans ce que vous faites — le style de vos fusions, vos parties, vos souvenirs — et en tire un archétype qui teinte les cartes. Voici ce comptage, tel quel, et la main sur le résultat.',
                )}
              </p>
            </div>
            {user && data && (
              <Specimen
                name={
                  isNeutral || !specimen
                    ? t('social.aura.specimen_neutral', 'neutre')
                    : archetypeName(specimen.id)
                }
                kind={isNeutral ? 'none' : (specimen?.aura_type ?? 'none')}
                accent={isNeutral ? '#000000' : (specimen?.accent ?? '#000000')}
                intensity={isNeutral ? 0 : (specimen?.intensity ?? 0)}
                caption={
                  isNeutral || !specimen
                    ? t('social.aura.specimen_caption_neutral', 'Une carte sans aura.')
                    : t('social.aura.specimen_caption', 'Une carte avec votre aura {{kind}}.', {
                        kind: auraName(specimen.aura_type),
                      })
                }
              />
            )}
          </header>

          {!user ? (
            <p className={prose}>
              <Link to="/auth/login/" className={inlineLink}>
                {t('social.aura.login', 'Connectez-vous')}
              </Link>{' '}
              {t(
                'social.aura.login_end',
                'pour voir ce que le site retient de vous et régler votre aura.',
              )}
            </p>
          ) : aura.isLoading ? (
            <p className="text-[15px] text-surface-muted">
              {t('social.aura.loading', 'Comptage en cours…')}
            </p>
          ) : aura.isError || !data ? (
            <p className={prose}>
              {t('social.aura.error', 'Le comptage n’a pas pu être lu. Rechargez la page.')}
            </p>
          ) : (
            <div className="space-y-14">
              <section aria-labelledby="aura-tally">
                <h2 id="aura-tally" className={sectionTitle}>
                  {t('social.aura.tally.heading', 'Ce que le site retient')}
                </h2>
                {tallyNeutral || !dominant ? (
                  <p className={`mt-4 ${prose}`}>
                    {t(
                      'social.aura.tally.neutral',
                      'Rien encore : aucune fusion, partie ou souvenir ne porte le nom d’un archétype. L’aura reste neutre.',
                    )}
                  </p>
                ) : (
                  <p className={`mt-4 ${prose}`}>
                    {data.mode === 'manual'
                      ? t(
                          'social.aura.tally.manual',
                          'Vous avez choisi {{name}} à la main ; le comptage ci-dessous ne décide plus.',
                          { name: archetypeName(dominant.id) },
                        )
                      : t(
                          'social.aura.tally.dominant',
                          'Le mot qui revient le plus est {{name}} : {{share}} des mentions comptées. Son aura est {{kind}}.',
                          {
                            name: archetypeName(dominant.id),
                            share: `${Math.round(dominant.intensity * 100)} %`,
                            kind: auraName(dominant.aura_type),
                          },
                        )}
                  </p>
                )}
                {data.tally.length > 0 && (
                  <>
                    <ol className="mt-6 max-w-3xl space-y-3">
                      {data.tally.map((row, i) => (
                        <li
                          key={row.archetype}
                          className="grid grid-cols-[8rem_minmax(0,1fr)] items-center gap-4 sm:grid-cols-[10rem_minmax(0,1fr)_auto]"
                        >
                          <span className="truncate text-[15px] font-semibold">
                            {archetypeName(row.archetype)}
                          </span>
                          <span className="h-4 w-full bg-surface-text/10" aria-hidden>
                            <span
                              className={`block h-full ${i === 0 ? 'bg-shu' : 'bg-surface-text/70'}`}
                              style={{ width: `${Math.max(4, (row.score / topScore) * 100)}%` }}
                            />
                          </span>
                          <span className="col-span-2 text-[13px] text-surface-muted tabular-nums sm:col-span-1 sm:text-right">
                            {mentions(row)}
                            <span className="ml-3 font-semibold text-surface-text">
                              {row.score}
                            </span>
                          </span>
                        </li>
                      ))}
                    </ol>
                    <p className="mt-4 max-w-3xl text-[13px] text-surface-muted">
                      {t(
                        'social.aura.tally.note',
                        'Une mention vaut un point ; un souvenir en vaut un et demi. Le nom d’un archétype doit apparaître tel quel — le titre d’une œuvre ne compte donc presque jamais.',
                      )}
                    </p>
                  </>
                )}
              </section>

              <section aria-labelledby="aura-settings">
                <h2 id="aura-settings" className={sectionTitle}>
                  {t('social.aura.settings.heading', 'L’aura')}
                </h2>
                <p className={`mt-4 ${prose}`}>
                  {t(
                    'social.aura.settings.lede',
                    'L’archétype teinte le halo des cartes, l’accent et la police. Laissez le comptage décider, ou choisissez.',
                  )}
                </p>
                <div className="mt-6 space-y-6 max-w-3xl">
                  {/* L'interrupteur : le seul endroit où l'aura se coupe ou se rallume
                      (le halo des cartes, l'accent et la police le lisent). */}
                  <label className="flex items-center gap-3 text-[17px] font-semibold">
                    <input
                      type="checkbox"
                      aria-label={t('social.aura.settings.enabled', 'Appliquer l’aura sur le site')}
                      checked={enabled}
                      onChange={(e) => setEnabled(e.target.checked)}
                      className="h-5 w-5 accent-shu"
                    />
                    {t('social.aura.settings.enabled', 'Appliquer l’aura sur le site')}
                  </label>
                  {!enabled && (
                    <p className="text-[15px] leading-snug text-surface-muted">
                      {t(
                        'social.aura.settings.disabled_note',
                        'Coupée : les cartes, l’accent et la police gardent leur teinte de base. Vos réglages sont conservés.',
                      )}
                    </p>
                  )}
                  {enabled && (
                    <>
                      <div
                        className="flex flex-wrap items-center gap-3"
                        role="group"
                        aria-label={t('social.aura.settings.mode', 'Mode')}
                      >
                        <button
                          type="button"
                          className={choice(settings.mode === 'auto')}
                          aria-pressed={settings.mode === 'auto'}
                          onClick={() => void updateSettings({ mode: 'auto' })}
                        >
                          {t('social.aura.settings.auto', 'Selon le comptage')}
                        </button>
                        <button
                          type="button"
                          className={choice(settings.mode === 'manual')}
                          aria-pressed={settings.mode === 'manual'}
                          onClick={() =>
                            void updateSettings({
                              mode: 'manual',
                              manual_archetype: settings.manual_archetype ?? data.archetypes[0],
                            })
                          }
                        >
                          {t('social.aura.settings.manual', 'Choisie à la main')}
                        </button>
                      </div>
                      {settings.mode === 'manual' && (
                        <div
                          className="flex flex-wrap gap-2"
                          role="group"
                          aria-label={t('social.aura.settings.pick', 'Archétype')}
                        >
                          {data.archetypes.map((id) => (
                            <button
                              key={id}
                              type="button"
                              className={choice(settings.manual_archetype === id)}
                              aria-pressed={settings.manual_archetype === id}
                              onClick={() => void updateSettings({ manual_archetype: id })}
                            >
                              {archetypeName(id)}
                            </button>
                          ))}
                        </div>
                      )}
                      <div>
                        <label
                          id="aura-intensity-label"
                          htmlFor="aura-intensity"
                          className="block text-[15px] font-semibold"
                        >
                          {t('social.aura.settings.intensity', 'Intensité')}
                          <span className="ml-2 font-normal text-surface-muted tabular-nums">
                            ×{settings.intensity_multiplier.toFixed(1)}
                          </span>
                        </label>
                        <input
                          id="aura-intensity"
                          aria-labelledby="aura-intensity-label"
                          type="range"
                          min={0.2}
                          max={2}
                          step={0.1}
                          value={settings.intensity_multiplier}
                          onChange={(e) =>
                            void updateSettings({ intensity_multiplier: Number(e.target.value) })
                          }
                          className="mt-2 w-full max-w-md accent-shu"
                        />
                      </div>
                      <fieldset className="flex flex-wrap gap-6">
                        <legend className="sr-only">
                          {t('social.aura.settings.features', 'Ce que l’archétype change')}
                        </legend>
                        {(
                          [
                            {
                              key: 'aura',
                              label: t('social.aura.settings.feature_aura', 'le halo des cartes'),
                            },
                            {
                              key: 'accent',
                              label: t('social.aura.settings.feature_accent', 'l’accent'),
                            },
                            {
                              key: 'font',
                              label: t('social.aura.settings.feature_font', 'la police'),
                            },
                          ] as const
                        ).map((f) => (
                          <label key={f.key} className="flex items-center gap-2 text-[15px]">
                            <input
                              type="checkbox"
                              aria-label={f.label}
                              checked={settings.features[f.key]}
                              onChange={(e) =>
                                void updateSettings({
                                  features: { ...settings.features, [f.key]: e.target.checked },
                                })
                              }
                              className="h-4 w-4 accent-shu"
                            />
                            {f.label}
                          </label>
                        ))}
                      </fieldset>
                    </>
                  )}
                </div>
              </section>

              <section aria-labelledby="aura-signals">
                <h2 id="aura-signals" className={sectionTitle}>
                  {t('social.aura.signals.heading', 'Vos signaux')}
                </h2>
                {data.signals.length === 0 ? (
                  <p className={`mt-4 ${prose}`}>
                    {t(
                      'social.aura.signals.none',
                      'Aucun signal. Un signal est un retour donné sur une réponse de l’IA — et le site n’a pas encore de bouton pour ça.',
                    )}
                  </p>
                ) : (
                  <>
                    <p className={`mt-4 ${prose}`}>
                      {t(
                        'social.aura.signals.lede',
                        'Les retours que vous avez donnés sur des réponses de l’IA. Un signal ignoré ne compte plus.',
                      )}
                    </p>
                    <ul className="mt-4 max-w-3xl border-t-2 border-surface-text text-[15px] leading-snug">
                      {data.signals.map((sig) => (
                        <li
                          key={sig.id}
                          className="flex items-baseline justify-between gap-4 border-b border-dotted border-surface-text/40 py-2.5"
                        >
                          <span
                            className={`min-w-0 ${sig.is_ignored ? 'text-surface-muted line-through' : ''}`}
                          >
                            <span className="mr-2 text-surface-muted">
                              {sig.is_positive
                                ? t('social.aura.signals.positive', 'pour')
                                : t('social.aura.signals.negative', 'contre')}
                            </span>
                            {sig.context || t('social.aura.signals.empty_context', '(sans texte)')}
                          </span>
                          <button
                            type="button"
                            className={wordButton}
                            disabled={signalAction.isPending}
                            onClick={() =>
                              signalAction.mutate({
                                action: sig.is_ignored ? 'restore' : 'revoke',
                                feedback_id: sig.id,
                              })
                            }
                          >
                            {sig.is_ignored
                              ? t('social.aura.signals.restore', 'Reprendre')
                              : t('social.aura.signals.ignore', 'Ignorer')}
                          </button>
                        </li>
                      ))}
                    </ul>
                    <button
                      type="button"
                      className={`mt-6 ${quietButton}`}
                      disabled={signalAction.isPending}
                      onClick={() => signalAction.mutate({ action: 'reset' })}
                    >
                      {t('social.aura.signals.reset', 'Tout ignorer')}
                    </button>
                  </>
                )}
              </section>
            </div>
          )}
        </div>
      </div>
    </AnimatedPage>
  );
};

export default ArchetypeNexusPage;
