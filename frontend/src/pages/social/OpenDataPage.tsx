import React, { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { AnimatedPage } from '../../components/ui/AnimatedPage';
import { labService } from '../../features/labs/services/labService';
import { OpenDataset } from '../../types';

/**
 * Open Data : les jeux de données publics du site, présentés par l'échantillon.
 *
 * Ce qui caractérise un jeu de données, c'est à quoi ressemble une ligne :
 * chaque fiche en montre une, réelle, telle quelle (relevée sur le Hub le
 * 2026-09-11), puis les faits — lignes, format, langues, licence, date — et
 * le lien. Les deux jeux sont publics sous Apache 2.0 :
 *   - otaku-gold-dataset  : 77 questions écrites à la main, le jeu de test que
 *     cite la page Transparence ;
 *   - otaku-expert-dataset : 39 392 paires, en français ET en anglais
 *     (l'ancienne page disait « rédigé en français »).
 *
 * La liste « téléchargement direct » vient de l'API ; en prod elle est vide
 * (les fichiers ne sont pas dans l'image), et la section n'apparaît pas.
 */

const ADAPTER_URL = 'https://huggingface.co/MissawB/otaku-qwen38-27b-adapter';

const sectionTitle =
  'font-manga font-black italic uppercase tracking-tight text-xl md:text-2xl text-surface-text';
const prose = 'text-[17px] leading-[1.65] text-surface-text max-w-[62ch]';
const inlineLink = 'text-accent-ink underline underline-offset-4 decoration-1';
const quietButton =
  'inline-flex items-center justify-center rounded-[2px] border-2 border-surface-text px-5 py-2.5 font-manga text-sm font-black uppercase italic text-surface-text hover:bg-surface-text hover:text-surface-bg focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent-ink disabled:cursor-not-allowed disabled:opacity-50';

interface Sheet {
  key: 'gold' | 'expert';
  name: string;
  url: string;
  sample: { question: string; answer: string };
  facts: { term: string; detail: string }[];
}

const Ledger: React.FC<{ rows: { term: string; detail: React.ReactNode }[] }> = ({ rows }) => (
  <dl className="mt-5 max-w-3xl text-[15px] leading-snug border-t-2 border-surface-text">
    {rows.map((row) => (
      <div
        key={row.term}
        className="flex items-baseline justify-between gap-6 border-b border-dotted border-surface-text/40 py-2.5"
      >
        <dt className="shrink-0 text-surface-muted">{row.term}</dt>
        <dd className="text-right text-surface-text">{row.detail}</dd>
      </div>
    ))}
  </dl>
);

const OpenDataPage: React.FC = () => {
  const { t, i18n } = useTranslation();
  const [downloadingId, setDownloadingId] = useState<string | null>(null);
  const [downloadError, setDownloadError] = useState<string | null>(null);

  const { data: direct } = useQuery<OpenDataset[]>({
    queryKey: ['open-datasets'],
    queryFn: async () => {
      const response = await labService.getOpenDatasets();
      return response.status === 'success' ? response.datasets : [];
    },
  });

  const numberFmt = new Intl.NumberFormat(i18n.language);
  const dateFmt = new Intl.DateTimeFormat(i18n.language, { dateStyle: 'long' });
  const formatBytes = (bytes: number): string => {
    if (bytes < 1024) return `${bytes} o`;
    const units = ['Ko', 'Mo', 'Go'];
    let value = bytes / 1024;
    let unit = 0;
    while (value >= 1024 && unit < units.length - 1) {
      value /= 1024;
      unit += 1;
    }
    return `${numberFmt.format(Math.round(value * 10) / 10)} ${units[unit]}`;
  };

  const sheets: Sheet[] = [
    {
      key: 'gold',
      name: 'Otaku Gold Dataset',
      url: 'https://huggingface.co/datasets/MissawB/otaku-gold-dataset',
      sample: {
        question: 'Quel est l’animé où un jeune garçon cherche son père qui est un Hunter ?',
        answer:
          'Hunter x Hunter (2011). L’histoire suit Gon Freecss qui passe l’examen de Hunter pour retrouver son père Ging.',
      },
      facts: [
        { term: t('social.opendata.facts.rows', 'Lignes'), detail: numberFmt.format(77) },
        { term: t('social.opendata.facts.format', 'Format'), detail: 'JSON' },
        {
          term: t('social.opendata.facts.languages', 'Langues'),
          detail: t('social.opendata.gold.languages', 'français'),
        },
        { term: t('social.opendata.facts.license', 'Licence'), detail: 'Apache 2.0' },
        {
          term: t('social.opendata.facts.updated', 'Mis à jour'),
          detail: dateFmt.format(new Date('2026-07-02')),
        },
      ],
    },
    {
      key: 'expert',
      name: 'Otaku Expert Dataset',
      url: 'https://huggingface.co/datasets/MissawB/otaku-expert-dataset',
      sample: {
        question: 'Which work does Shorter Wong come from?',
        answer: 'Shorter Wong is a character from ‘BANANA FISH’.',
      },
      facts: [
        { term: t('social.opendata.facts.rows', 'Lignes'), detail: numberFmt.format(39392) },
        { term: t('social.opendata.facts.format', 'Format'), detail: 'JSON Lines' },
        {
          term: t('social.opendata.facts.languages', 'Langues'),
          detail: t('social.opendata.expert.languages', 'français, anglais'),
        },
        { term: t('social.opendata.facts.license', 'Licence'), detail: 'Apache 2.0' },
        {
          term: t('social.opendata.facts.updated', 'Mis à jour'),
          detail: dateFmt.format(new Date('2026-07-17')),
        },
      ],
    },
  ];

  const sheetLede: Record<Sheet['key'], React.ReactNode> = {
    gold: (
      <>
        {t(
          'social.opendata.gold.lede',
          '77 questions écrites à la main, chacune avec la réponse attendue et l’œuvre visée. C’est le jeu de test dont',
        )}{' '}
        <Link to="/social/transparency/" className={inlineLink}>
          {t('social.opendata.gold.transparency_link', 'la page Transparence')}
        </Link>{' '}
        {t('social.opendata.gold.lede_end', 'tire ses mesures.')}
      </>
    ),
    expert: t(
      'social.opendata.expert.lede',
      '39 392 paires instruction / réponse sur l’anime et le manga, en français et en anglais — avec une part de culture générale.',
    ),
  };

  const download = async (dataset: OpenDataset) => {
    setDownloadingId(dataset.id);
    setDownloadError(null);
    const filename =
      dataset.id === 'dpo_pairs' ? 'dpo_train_validated.jsonl' : 'gameplay_sessions.jsonl';
    try {
      await labService.downloadDataset(dataset.id, filename);
    } catch {
      setDownloadError(dataset.id);
    } finally {
      setDownloadingId(null);
    }
  };

  return (
    <AnimatedPage>
      <div className="min-h-[calc(100vh-64px)] bg-surface-bg text-surface-text">
        <div className="max-w-5xl mx-auto px-6 py-14 md:py-20">
          <header className="mb-14">
            <div className="flex items-start gap-4">
              <span className="explore-stamp -rotate-2 mt-2 shrink-0" aria-hidden>
                開
              </span>
              <h1 className="font-manga font-black italic uppercase tracking-tighter text-4xl md:text-5xl lg:text-6xl leading-[0.95] max-w-[18ch] text-surface-text">
                {t('social.opendata.title', 'Deux jeux de données, publics, à emporter.')}
              </h1>
            </div>
            <p
              className={`mt-6 ${prose} text-lg md:text-xl leading-[1.55] text-surface-muted font-medium`}
            >
              {t(
                'social.opendata.intro',
                'Ce qui a servi à ajuster l’IA du site ou à la mesurer est public, sous licence Apache 2.0, sur Hugging Face. Voici ce qu’il y a dedans : une ligne réelle de chaque jeu, puis les faits.',
              )}
            </p>
          </header>

          <div className="space-y-16">
            {sheets.map((sheet) => (
              <section key={sheet.key} aria-labelledby={`dataset-${sheet.key}`}>
                <h2 id={`dataset-${sheet.key}`} className={sectionTitle}>
                  {sheet.name}
                </h2>
                <p className={`mt-4 ${prose}`}>{sheetLede[sheet.key]}</p>

                {/* L'échantillon : une ligne réelle, question puis réponse
                    attendue, telle quelle. */}
                <figure className="mt-6 max-w-[62ch] border-l-[3px] border-surface-text pl-5">
                  <blockquote className="text-[17px] leading-[1.6] text-surface-text">
                    <p className="font-semibold">« {sheet.sample.question} »</p>
                    <p className="mt-2 text-surface-muted">→ {sheet.sample.answer}</p>
                  </blockquote>
                  <figcaption className="mt-2 text-[13px] text-surface-muted">
                    {t('social.opendata.sample_caption', 'Une ligne du fichier, telle quelle.')}
                  </figcaption>
                </figure>

                <Ledger rows={sheet.facts} />

                <p className="mt-5 text-[15px]">
                  <a href={sheet.url} className={inlineLink} rel="noreferrer">
                    {t('social.opendata.view_hf', 'Voir sur Hugging Face')}
                  </a>
                </p>
              </section>
            ))}

            {direct && direct.length > 0 && (
              <section aria-labelledby="dataset-direct">
                <h2 id="dataset-direct" className={sectionTitle}>
                  {t('social.opendata.direct.heading', 'Fichiers en téléchargement direct')}
                </h2>
                <p className={`mt-4 ${prose}`}>
                  {t(
                    'social.opendata.direct.lede',
                    'Servis depuis le site, sans compte. Le fichier part tel quel.',
                  )}
                </p>
                <div className="mt-2 space-y-8">
                  {direct.map((dataset) => (
                    <article key={dataset.id}>
                      <h3 className="mt-6 text-[17px] font-semibold">{dataset.name}</h3>
                      <p className="mt-1 max-w-[62ch] text-[15px] text-surface-muted">
                        {dataset.description}
                      </p>
                      <Ledger
                        rows={[
                          {
                            term: t('social.opendata.facts.format', 'Format'),
                            detail: dataset.format,
                          },
                          {
                            term: t('social.opendata.facts.size', 'Taille'),
                            detail: formatBytes(dataset.size_bytes),
                          },
                          {
                            term: t('social.opendata.facts.updated', 'Mis à jour'),
                            detail: dateFmt.format(new Date(dataset.updated_at)),
                          },
                        ]}
                      />
                      <div className="mt-4 flex flex-wrap items-center gap-4">
                        <button
                          type="button"
                          className={quietButton}
                          disabled={downloadingId !== null}
                          onClick={() => download(dataset)}
                        >
                          {downloadingId === dataset.id
                            ? t('social.opendata.direct.preparing', 'Préparation…')
                            : t('social.opendata.direct.download', 'Télécharger')}
                        </button>
                        {downloadError === dataset.id && (
                          <p role="alert" className="text-[15px] text-accent-ink">
                            {t(
                              'social.opendata.direct.error',
                              'Le téléchargement a échoué. Réessayez dans un instant.',
                            )}
                          </p>
                        )}
                      </div>
                    </article>
                  ))}
                </div>
              </section>
            )}

            <p className={`${prose} text-[15px] text-surface-muted`}>
              {t(
                'social.opendata.adapter_lead',
                'Le modèle ajusté avec ces données est public aussi :',
              )}{' '}
              <a href={ADAPTER_URL} className={inlineLink} rel="noreferrer">
                MissawB/otaku-qwen38-27b-adapter
              </a>
              .
            </p>
          </div>
        </div>
      </div>
    </AnimatedPage>
  );
};

export default OpenDataPage;
