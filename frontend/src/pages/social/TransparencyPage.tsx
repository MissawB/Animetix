import React from 'react';
import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { apiClient } from '../../utils/apiClient';
import { AnimatedPage } from '../../components/ui/AnimatedPage';
import { TransparencyData } from '../../types';
import { TransparencyEvolutionChart } from './components/TransparencyEvolutionChart';

/**
 * Transparence : la fiche de mesure de l'IA du site.
 *
 * Relevé en production le 2026-09-11 : 0 retour, aucune évaluation sur 30
 * jours, dérive « pas de point de référence », score éthique null — et la page
 * affichait par-dessus un comparatif codé en dur (« Qwen3.5-9B, DPO continu,
 * ELO 1248 ») qui ne correspondait à rien : le modèle servi est
 * `otaku-qwen3.8:27b`, un ajustement de Qwen 3.8 27B, dont personne n'a
 * mesuré l'ELO. La règle de cette page : un chiffre vient de l'API, un blanc
 * s'écrit en toutes lettres, et rien n'est inventé pour remplir.
 */

const ADAPTER_URL = 'https://huggingface.co/MissawB/otaku-qwen38-27b-adapter';

const sectionTitle =
  'font-manga font-black italic uppercase tracking-tight text-xl md:text-2xl text-surface-text';
const prose = 'text-[17px] leading-[1.65] text-surface-text max-w-[62ch]';
const inlineLink = 'text-accent-ink underline underline-offset-4 decoration-1';

const DRIFT_KEYS = ['anime', 'manga', 'character'] as const;

const TransparencyPage: React.FC = () => {
  const { t, i18n } = useTranslation();

  const { data, isLoading, isError } = useQuery<TransparencyData>({
    queryKey: ['transparency'],
    queryFn: () => apiClient('/api/v1/transparency/'),
  });

  const numberFmt = new Intl.NumberFormat(i18n.language);
  const dateFmt = new Intl.DateTimeFormat(i18n.language, { dateStyle: 'long' });

  const rows = (d: TransparencyData): { term: string; detail: string }[] => {
    const m = d.global_metrics;
    const windowDays = d.window_days ?? 30;
    const minSample = d.min_eval_sample ?? 20;
    const recent = d.recent_evals ?? 0;
    const halluc = d.ethics_audit?.hallucination_rate;

    const driftLabel = (status: string): string => {
      switch (status) {
        case 'healthy':
          return t('social.transparency.drift.healthy', 'stable');
        case 'alert':
          return t('social.transparency.drift.alert', 'dérive détectée');
        case 'error':
          return t('social.transparency.drift.error', 'index vide ou injoignable');
        default:
          return t('social.transparency.drift.unknown', 'pas de point de référence');
      }
    };
    const driftNames: Record<(typeof DRIFT_KEYS)[number], string> = {
      anime: t('social.transparency.drift.anime', 'animes'),
      manga: t('social.transparency.drift.manga', 'mangas'),
      character: t('social.transparency.drift.character', 'personnages'),
    };

    return [
      {
        term: t('social.transparency.rows.model', 'Modèle servi'),
        detail: m.model_version,
      },
      {
        term: t('social.transparency.rows.nodes', 'Fiches indexées pour la recherche'),
        detail: numberFmt.format(m.knowledge_nodes ?? 0),
      },
      {
        term: t('social.transparency.rows.feedback', 'Retours sur les réponses de l’IA'),
        detail:
          m.total_feedbacks > 0
            ? t('social.transparency.rows.feedback_value', '{{n}} reçus, {{pct}} % positifs', {
                n: numberFmt.format(m.total_feedbacks),
                pct: Math.round((m.community_satisfaction ?? 0) * 100),
              })
            : t('social.transparency.rows.feedback_none', 'aucun pour l’instant'),
      },
      {
        term: t('social.transparency.rows.evals', 'Réponses évaluées'),
        detail:
          recent >= minSample && halluc != null
            ? t(
                'social.transparency.rows.evals_value',
                '{{n}} sur {{days}} jours, {{pct}} % d’hallucinations détectées',
                {
                  n: numberFmt.format(recent),
                  days: windowDays,
                  pct: Math.round(halluc * 100),
                },
              )
            : t(
                'social.transparency.rows.evals_few',
                '{{n}} sur {{days}} jours, moins de {{min}} : pas de taux publié',
                { n: numberFmt.format(recent), days: windowDays, min: minSample },
              ),
      },
      ...DRIFT_KEYS.map((key) => ({
        term: t('social.transparency.rows.drift', 'Dérive de l’index — {{name}}', {
          name: driftNames[key],
        }),
        detail: driftLabel(d.embedding_drift?.[key]?.status ?? 'unknown'),
      })),
      {
        term: t('social.transparency.rows.last_eval', 'Dernière évaluation'),
        detail: m.last_training
          ? dateFmt.format(new Date(m.last_training))
          : t('social.transparency.rows.last_eval_none', 'aucune'),
      },
    ];
  };

  return (
    <AnimatedPage>
      <div className="min-h-[calc(100vh-64px)] bg-surface-bg text-surface-text">
        <div className="max-w-5xl mx-auto px-6 py-14 md:py-20">
          <header className="mb-14">
            <div className="flex items-start gap-4">
              <span className="explore-stamp -rotate-2 mt-2 shrink-0" aria-hidden>
                透
              </span>
              <h1 className="font-manga font-black italic uppercase tracking-tighter text-4xl md:text-5xl lg:text-6xl leading-[0.95] max-w-[18ch] text-surface-text">
                {t(
                  'social.transparency.title',
                  'Ce qu’on mesure, et ce qu’on ne mesure pas encore.',
                )}
              </h1>
            </div>
            <p
              className={`mt-6 ${prose} text-lg md:text-xl leading-[1.55] text-surface-muted font-medium`}
            >
              {t(
                'social.transparency.intro',
                'Cette page dit ce que le site sait de son IA : le modèle qui tourne, ce qui est mesuré, et ce qui ne l’est pas. Les chiffres viennent de la base au moment où vous chargez la page ; les blancs sont écrits en toutes lettres.',
              )}
            </p>
          </header>

          <div className="space-y-14">
            <section aria-labelledby="transparency-model">
              <h2 id="transparency-model" className={sectionTitle}>
                {t('social.transparency.model.heading', 'Le modèle')}
              </h2>
              <p className={`mt-4 ${prose}`}>
                {t(
                  'social.transparency.model.p1',
                  'Les jeux et les ateliers qui font appel à l’IA tournent sur un seul modèle, hébergé sur un GPU du site : Qwen 3.8, 27 milliards de paramètres, ajusté par l’auteur sur des questions d’anime et de manga. L’adaptateur est public :',
                )}{' '}
                <a href={ADAPTER_URL} className={inlineLink} rel="noreferrer">
                  MissawB/otaku-qwen38-27b-adapter
                </a>
                .
              </p>
              <p className={`mt-4 ${prose}`}>
                {t(
                  'social.transparency.model.p2',
                  'Mesuré le 9 septembre 2026 sur 77 questions écrites à la main : le modèle ajusté rappelle moins de faits que le modèle de base (0,34 contre 0,47). Sur un jeu de test tiré des mêmes données que l’entraînement, c’est l’inverse (0,43 contre 0,33). Ce qu’il gagne à coup sûr, c’est la forme : des réponses de 194 caractères en moyenne contre 725, sans listes ni gras.',
                )}
              </p>
              <p className={`mt-4 ${prose}`}>
                {t(
                  'social.transparency.model.p3',
                  'Il n’apprend pas de vos parties : rien n’est réentraîné en continu. Les retours que vous laissez sur ses réponses sont comptés ci-dessous, et c’est tout ce qu’ils font pour l’instant.',
                )}
              </p>
            </section>

            <section aria-labelledby="transparency-register">
              <h2 id="transparency-register" className={sectionTitle}>
                {t('social.transparency.register.heading', 'Le relevé')}
              </h2>
              {isLoading ? (
                <p className="mt-4 text-[15px] text-surface-muted">
                  {t('social.transparency.register.loading', 'Relevé en cours…')}
                </p>
              ) : isError || !data ? (
                <p className={`mt-4 ${prose}`}>
                  {t(
                    'social.transparency.register.error',
                    'Le relevé n’a pas pu être chargé. Rechargez la page.',
                  )}
                </p>
              ) : (
                <>
                  <table
                    role="table"
                    className="mt-6 w-full max-w-3xl border-collapse text-[15px] leading-snug"
                  >
                    <caption className="sr-only">
                      {t(
                        'social.transparency.register.caption',
                        'Relevé des mesures de l’IA du site',
                      )}
                    </caption>
                    <tbody className="border-t-2 border-surface-text">
                      {rows(data).map((row) => (
                        <tr
                          key={row.term}
                          className="border-b border-dotted border-surface-text/40"
                        >
                          <th
                            scope="row"
                            className="py-3 pr-6 text-left align-top font-semibold text-surface-text"
                          >
                            {row.term}
                          </th>
                          <td className="py-3 text-right align-top text-surface-text">
                            {row.detail}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                  {data.evolution_timeline && data.evolution_timeline.length >= 2 && (
                    <div className="mt-8">
                      <TransparencyEvolutionChart timeline={data.evolution_timeline} />
                    </div>
                  )}
                </>
              )}
            </section>

            <section aria-labelledby="transparency-removed">
              <h2 id="transparency-removed" className={sectionTitle}>
                {t('social.transparency.removed.heading', 'Ce qui n’est plus affiché, et pourquoi')}
              </h2>
              <ul className={`mt-4 ${prose} space-y-3 list-disc pl-5`}>
                <li>
                  {t(
                    'social.transparency.removed.safety',
                    'Un taux de « conformité sécurité ». Il divisait des blocages du garde-fou par un nombre d’évaluations sans rapport, et valait 100 % par construction. Il reviendra quand le trafic réellement modéré sera compté.',
                  )}
                </li>
                <li>
                  {t(
                    'social.transparency.removed.benchmarks',
                    'Un face-à-face avec des modèles de plusieurs centaines de milliards de paramètres sur des classements généralistes. Rien n’y était mesuré ici, et les chiffres attribués à notre modèle étaient inventés.',
                  )}
                </li>
                <li>
                  {t(
                    'social.transparency.removed.ethics',
                    'Un « score éthique » composite. Ses parties ne sont pas mesurées ; une moyenne de blancs n’est pas un score.',
                  )}
                </li>
              </ul>
            </section>

            <p className={`${prose} text-[15px] text-surface-muted`}>
              {t('social.transparency.links.lead', 'Pour aller voir soi-même :')}{' '}
              <Link to="/social/open-data/" className={inlineLink}>
                {t('social.transparency.links.open_data', 'les jeux de données')}
              </Link>
              {', '}
              <Link to="/research/papers/" className={inlineLink}>
                {t('social.transparency.links.papers', 'les papiers de recherche')}
              </Link>
              {t('social.transparency.links.and', ', et ')}
              <Link to="/privacy/" className={inlineLink}>
                {t('social.transparency.links.privacy', 'ce que le site garde de vous')}
              </Link>
              .
            </p>
          </div>
        </div>
      </div>
    </AnimatedPage>
  );
};

export default TransparencyPage;
