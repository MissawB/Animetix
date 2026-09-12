import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { apiClient } from '../../utils/apiClient';
import { useAuthStore } from '../../store/authStore';
import {
  NexusMap,
  type MapData,
  type MapNode,
} from '../../features/labs/components/Multiverse/NexusMap';
import { LabGuide } from './components/shared/LabKit';

/**
 * Le multivers (多元) — un genre, un nom : le modèle écrit un univers inédit
 * (description, cosmologie, factions, personnages, épisodes), conservé en
 * base et montré tel quel. Le solde est vérifié avant, le débit a lieu après
 * un résultat conservé : un échec du modèle ne coûte rien.
 *
 * Jusqu'au 2026-09-12 la page glissait des « graines Genesis » sur une carte
 * Neo4j vide, pour un univers-gabarit (« Shinji of… », « Rei Zero ») facturé
 * 100 Bx et jamais conservé.
 */

interface Faction {
  name: string;
  description: string;
}
interface Character {
  name: string;
  role: string;
  power_level?: number;
}
interface Episode {
  number: number;
  title: string;
  summary: string;
}
interface Universe {
  id: number;
  name: string;
  genre: string;
  description: string;
  cosmology: string;
  factions: Faction[];
  characters: Character[];
  episodes: Episode[];
  created_at?: string | null;
  creator_name?: string | null;
}

const GENRES = ['Cyberpunk', 'Fantasy', 'Sci-Fi', 'Steampunk', 'Seinen', 'Isekai'];

const prose = 'text-[17px] leading-[1.65] text-surface-text max-w-[62ch]';
const sectionTitle =
  'font-manga font-black italic uppercase tracking-tight text-xl md:text-2xl text-surface-text';
const inlineLink = 'text-accent-ink underline underline-offset-4 decoration-1';
const primaryButton =
  'inline-flex items-center justify-center rounded-[2px] bg-shu px-5 py-2.5 font-manga text-sm font-black uppercase italic text-on-accent hover:bg-shu-bright focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent-ink disabled:cursor-not-allowed disabled:opacity-50';
const field =
  'w-full border-0 border-b-[3px] border-surface-text bg-transparent px-1 py-2 text-[17px] text-surface-text placeholder:text-surface-muted focus:border-accent-ink focus:outline-none';
const chip = (on: boolean) =>
  `rounded-[2px] border-2 px-3 py-1.5 text-[15px] font-semibold ${
    on
      ? 'border-shu bg-shu text-on-accent'
      : 'border-surface-text/30 text-surface-text hover:border-surface-text'
  }`;
const register = 'max-w-3xl border-t-2 border-surface-text text-[15px] leading-snug';
const row = 'border-b border-dotted border-surface-text/40 py-2.5';

const errorText = (status: number | undefined, t: (k: string, d: string) => string) => {
  if (status === 402)
    return t('labs.multiverse.error_berrix', 'Pas assez de Berrix pour cette synthèse.');
  if (status === 503)
    return t('labs.multiverse.error_model', 'Le modèle n’a pas répondu. Rien n’a été débité.');
  return t('labs.multiverse.error_other', 'La synthèse a échoué. Réessayez.');
};

const UniverseSheet: React.FC<{ u: Universe }> = ({ u }) => {
  const { t } = useTranslation();
  return (
    <article className="space-y-8">
      <header>
        <h3 className="font-manga text-3xl font-black uppercase italic leading-none tracking-tighter text-surface-text md:text-4xl">
          {u.name}
        </h3>
        <p className="mt-2 text-[15px] text-surface-muted">
          {[
            u.genre,
            u.creator_name
              ? t('labs.multiverse.by', 'par {{name}}', { name: u.creator_name })
              : null,
          ]
            .filter(Boolean)
            .join(', ')}
        </p>
      </header>
      <p className={prose}>{u.description}</p>
      <div>
        <h4 className="text-[15px] font-semibold">
          {t('labs.multiverse.cosmology', 'Cosmologie')}
        </h4>
        <p className={`mt-1 ${prose}`}>{u.cosmology}</p>
      </div>
      {u.factions.length > 0 && (
        <div>
          <h4 className="text-[15px] font-semibold">{t('labs.multiverse.factions', 'Factions')}</h4>
          <dl className={`mt-2 ${register}`}>
            {u.factions.map((f) => (
              <div
                key={f.name}
                className={`${row} sm:grid sm:grid-cols-[14rem_minmax(0,1fr)] sm:gap-6`}
              >
                <dt className="font-semibold">{f.name}</dt>
                <dd className="text-surface-muted">{f.description}</dd>
              </div>
            ))}
          </dl>
        </div>
      )}
      {u.characters.length > 0 && (
        <div>
          <h4 className="text-[15px] font-semibold">
            {t('labs.multiverse.characters', 'Personnages')}
          </h4>
          <dl className={`mt-2 ${register}`}>
            {u.characters.map((c) => (
              <div
                key={c.name}
                className={`${row} sm:grid sm:grid-cols-[14rem_minmax(0,1fr)] sm:gap-6`}
              >
                <dt className="font-semibold">{c.name}</dt>
                <dd className="text-surface-muted">{c.role}</dd>
              </div>
            ))}
          </dl>
        </div>
      )}
      {u.episodes.length > 0 && (
        <div>
          <h4 className="text-[15px] font-semibold">{t('labs.multiverse.episodes', 'Épisodes')}</h4>
          <ol className={`mt-2 ${register}`}>
            {u.episodes.map((e) => (
              <li
                key={`${e.number}-${e.title}`}
                className={`${row} sm:grid sm:grid-cols-[14rem_minmax(0,1fr)] sm:gap-6`}
              >
                <span className="font-semibold">
                  {e.number}. {e.title}
                </span>
                <span className="text-surface-muted">{e.summary}</span>
              </li>
            ))}
          </ol>
        </div>
      )}
    </article>
  );
};

const MultiverseStudioPage: React.FC = () => {
  const { t } = useTranslation();
  const user = useAuthStore((s) => s.user);
  const qc = useQueryClient();
  const [genre, setGenre] = useState(GENRES[0]);
  const [customGenre, setCustomGenre] = useState('');
  const [name, setName] = useState('');
  const [selected, setSelected] = useState<MapNode | null>(null);

  const map = useQuery<MapData>({
    queryKey: ['multiverse-gallery'],
    queryFn: () => apiClient('/api/v1/multiverse/gallery/'),
  });
  const costs = useQuery<{ feature_costs?: Record<string, number> }>({
    queryKey: ['billing-costs'],
    queryFn: () => apiClient('/api/v1/billing/costs/'),
  });
  const cost = costs.data?.feature_costs?.multiverse_synth;

  const synth = useMutation<{ universe: Universe }, Error & { status?: number }, void>({
    mutationFn: () =>
      apiClient('/api/v1/singularity-lab/', {
        method: 'POST',
        body: JSON.stringify({
          action: 'synthesize',
          universe_name: name.trim(),
          genre: (customGenre.trim() || genre).trim(),
        }),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['multiverse-gallery'] });
      qc.invalidateQueries({ queryKey: ['multiverse-catalog'] });
    },
  });

  const nodes = map.data?.nodes ?? [];
  const universes = nodes.filter((n) => n.type === 'universe');

  return (
    <div className="min-h-[calc(100vh-64px)] bg-surface-bg text-surface-text">
      <div className="max-w-5xl mx-auto px-6 py-14 md:py-20">
        <header className="mb-12">
          <div className="flex items-start gap-4">
            <span className="explore-stamp -rotate-2 mt-2 shrink-0" aria-hidden>
              多元
            </span>
            <h1 className="font-manga font-black italic uppercase tracking-tighter text-4xl md:text-5xl lg:text-6xl leading-[0.95] max-w-[18ch] text-surface-text">
              {t('labs.multiverse.title', 'Le multivers.')}
            </h1>
          </div>
          <p
            className={`mt-6 ${prose} text-lg md:text-xl leading-[1.55] text-surface-muted font-medium`}
          >
            {t(
              'labs.multiverse.intro',
              'Un genre, un nom : le modèle écrit un univers d’anime inédit — sa cosmologie, ses factions, ses personnages, ses premiers épisodes — et le conserve. Ce qui est conservé se lit ici, sur la carte et au catalogue.',
            )}
          </p>
        </header>

        <div className="space-y-14">
          <section aria-labelledby="mv-synth">
            <h2 id="mv-synth" className={sectionTitle}>
              {t('labs.multiverse.synth_heading', 'Synthétiser un univers')}
            </h2>
            {!user ? (
              <p className={`mt-4 ${prose}`}>
                <Link to="/auth/login/" className={inlineLink}>
                  {t('labs.multiverse.login', 'Connectez-vous')}
                </Link>{' '}
                {t(
                  'labs.multiverse.login_end',
                  'pour synthétiser un univers ; chaque synthèse coûte des Berrix.',
                )}
              </p>
            ) : (
              <form
                className="mt-4 max-w-3xl space-y-6"
                onSubmit={(e) => {
                  e.preventDefault();
                  if (name.trim()) synth.mutate();
                }}
              >
                <div role="group" aria-label={t('labs.multiverse.genre', 'Le genre')}>
                  <p className="text-[15px] font-semibold">
                    {t('labs.multiverse.genre', 'Le genre')}
                  </p>
                  <div className="mt-2 flex flex-wrap gap-2">
                    {GENRES.map((g) => (
                      <button
                        key={g}
                        type="button"
                        className={chip(!customGenre.trim() && genre === g)}
                        aria-pressed={!customGenre.trim() && genre === g}
                        onClick={() => {
                          setGenre(g);
                          setCustomGenre('');
                        }}
                      >
                        {g}
                      </button>
                    ))}
                  </div>
                  <label htmlFor="mv-genre" className="sr-only">
                    {t('labs.multiverse.genre_custom', 'Un autre genre')}
                  </label>
                  <input
                    id="mv-genre"
                    aria-label={t('labs.multiverse.genre_custom', 'Un autre genre')}
                    type="text"
                    value={customGenre}
                    onChange={(e) => setCustomGenre(e.target.value)}
                    placeholder={t(
                      'labs.multiverse.genre_placeholder',
                      'ou un autre : mecha, tranche de vie…',
                    )}
                    className={`${field} mt-3 max-w-md`}
                  />
                </div>
                <div>
                  <label htmlFor="mv-name" className="block text-[15px] font-semibold">
                    {t('labs.multiverse.name', 'Le nom de l’univers')}
                  </label>
                  <input
                    id="mv-name"
                    aria-label={t('labs.multiverse.name', 'Le nom de l’univers')}
                    type="text"
                    required
                    maxLength={120}
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    placeholder={t('labs.multiverse.name_placeholder', 'La Tour de Pluie')}
                    className={`${field} max-w-md`}
                  />
                </div>
                {synth.isError && (
                  <p className={prose} role="alert">
                    {errorText(synth.error?.status, t)}
                  </p>
                )}
                <button
                  type="submit"
                  className={primaryButton}
                  disabled={synth.isPending || !name.trim()}
                >
                  {synth.isPending
                    ? t('labs.multiverse.synthesizing', 'Le modèle écrit…')
                    : cost != null
                      ? t('labs.multiverse.synthesize_cost', 'Synthétiser — {{cost}} Bx', { cost })
                      : t('labs.multiverse.synthesize', 'Synthétiser')}
                </button>
              </form>
            )}

            {synth.data?.universe && (
              <div className="mt-10 border-t-2 border-surface-text pt-8">
                <p className="mb-6 text-[15px] text-surface-muted">
                  {t('labs.multiverse.kept', 'Conservé : il est sur la carte et au catalogue.')}
                </p>
                <UniverseSheet u={synth.data.universe} />
              </div>
            )}
          </section>

          <section aria-labelledby="mv-map">
            <h2 id="mv-map" className={sectionTitle}>
              {t('labs.multiverse.map_heading', 'Ce qui a été conservé')}
            </h2>
            {map.isLoading ? (
              <p className="mt-4 text-[15px] text-surface-muted">
                {t('labs.multiverse.sync_nexus', 'Lecture du graphe…')}
              </p>
            ) : universes.length === 0 ? (
              <p className={`mt-4 ${prose}`}>
                {t(
                  'labs.multiverse.graph_empty',
                  'Aucun univers conservé pour l’instant. Le premier s’affichera ici, relié à son genre.',
                )}
              </p>
            ) : (
              <>
                <p className={`mt-4 ${prose} text-surface-muted`}>
                  {t(
                    'labs.multiverse.map_lede',
                    '{{count}} univers, reliés à leur genre. Cliquez sur un nœud pour lire sa fiche.',
                    {
                      count: universes.length,
                    },
                  )}
                </p>
                <div className="mt-4">
                  <NexusMap data={map.data ?? { nodes: [], links: [] }} onNodeClick={setSelected} />
                </div>
                {selected && selected.type === 'universe' && (
                  <dl className={`mt-6 ${register}`}>
                    <div className={`${row} sm:grid sm:grid-cols-[14rem_minmax(0,1fr)] sm:gap-6`}>
                      <dt className="font-semibold">{selected.name}</dt>
                      <dd className="text-surface-muted">
                        {selected.metadata?.description ||
                          selected.metadata?.cosmology ||
                          t(
                            'labs.multiverse.no_cosmology',
                            'Aucune description conservée pour cet univers.',
                          )}
                        {selected.metadata?.characters &&
                          selected.metadata.characters.length > 0 && (
                            <span className="mt-1 block">
                              {t('labs.multiverse.characters', 'Personnages')} :{' '}
                              {selected.metadata.characters.join(', ')}
                            </span>
                          )}
                      </dd>
                    </div>
                  </dl>
                )}
              </>
            )}
            <p className="mt-6 text-[15px]">
              <Link to="/multiverse/catalog/" className={inlineLink}>
                {t('labs.multiverse.catalog_btn', 'Le catalogue')}
              </Link>
            </p>
          </section>

          <LabGuide
            steps={[
              {
                title: t('labs.multiverse.guide_creation_title', 'Un genre, un nom'),
                body: t(
                  'labs.multiverse.guide_creation_desc',
                  'Choisissez un genre, donnez un nom. Le modèle écrit la fiche entière en une fois ; s’il ne répond pas, rien n’est débité.',
                ),
              },
              {
                title: t('labs.multiverse.guide_map_title', 'La carte'),
                body: t(
                  'labs.multiverse.guide_map_desc',
                  'Chaque univers conservé est un nœud relié à son genre. Cliquez-en un pour lire sa fiche.',
                ),
              },
              {
                title: t('labs.multiverse.guide_catalog_title', 'Le catalogue'),
                body: t(
                  'labs.multiverse.guide_catalog_desc',
                  'Tous les univers conservés, à chercher, filtrer par genre et exporter en fiche PDF.',
                ),
              },
            ]}
            note={t(
              'labs.multiverse.guide_footer_1',
              'Ce que vous lisez est exactement ce que le modèle a rendu et ce qui est conservé en base : rien n’est ajouté après coup.',
            )}
          />
        </div>
      </div>
    </div>
  );
};

export default MultiverseStudioPage;
