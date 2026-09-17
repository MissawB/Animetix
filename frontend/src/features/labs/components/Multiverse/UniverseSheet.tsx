import React from 'react';
import { useTranslation } from 'react-i18next';

/**
 * La fiche d'un univers conservé, composée comme un dossier de magazine :
 * le nom et la description à gauche, les repères chiffrés à droite sous le
 * sceau 界 ; la cosmologie en encart à filet ; les factions en deux colonnes ;
 * les personnages en sceaux d'initiale avec leur puissance (la valeur que le
 * modèle a rendue, sur 10 000) ; les épisodes en séquence numérotée — la
 * seule numérotation, parce que c'est la seule vraie suite.
 * Partagée par le studio (après une synthèse) et le catalogue (au clic).
 */

export interface UniverseFaction {
  name: string;
  description: string;
}
export interface UniverseCharacter {
  name: string;
  role: string;
  power_level?: number;
}
export interface UniverseEpisode {
  number: number;
  title: string;
  summary: string;
}
export interface Universe {
  id: number | string;
  name: string;
  genre: string;
  description: string;
  cosmology: string;
  factions?: UniverseFaction[];
  characters?: UniverseCharacter[];
  episodes?: UniverseEpisode[];
  created_at?: string | null;
  creator_name?: string | null;
}

const prose = 'text-[17px] leading-[1.65] text-surface-text max-w-[62ch]';
const subTitle = 'font-manga text-lg font-black uppercase italic tracking-tight text-surface-text';

export const formatDay = (iso?: string | null) => {
  if (!iso) return null;
  const d = new Date(iso);
  return Number.isNaN(d.getTime())
    ? null
    : d.toLocaleDateString('fr-FR', { day: 'numeric', month: 'long', year: 'numeric' });
};

export const UniverseSheet: React.FC<{ u: Universe; level?: 2 | 3 }> = ({ u, level = 3 }) => {
  const { t } = useTranslation();
  const Heading = level === 2 ? 'h2' : 'h3';
  const factions = u.factions ?? [];
  const characters = u.characters ?? [];
  const episodes = u.episodes ?? [];
  const day = formatDay(u.created_at);

  const facts: { label: string; value: React.ReactNode }[] = [
    { label: t('labs.multiverse.fact_genre', 'Genre'), value: u.genre },
    {
      label: t('labs.multiverse.fact_characters', 'Personnages'),
      value: characters.length,
    },
    { label: t('labs.multiverse.fact_factions', 'Factions'), value: factions.length },
    { label: t('labs.multiverse.fact_episodes', 'Épisodes'), value: episodes.length },
    ...(u.creator_name
      ? [{ label: t('labs.multiverse.fact_author', 'Écrit pour'), value: u.creator_name }]
      : []),
    ...(day ? [{ label: t('labs.multiverse.fact_date', 'Le'), value: day }] : []),
  ];

  return (
    <article className="space-y-12">
      <header className="grid gap-8 md:grid-cols-[minmax(0,1fr)_15rem] md:gap-12">
        <div>
          <Heading className="font-manga text-3xl font-black uppercase italic leading-[0.95] tracking-tighter text-surface-text md:text-5xl">
            {u.name}
          </Heading>
          {u.description && (
            <p className={`mt-6 ${prose} text-lg leading-[1.6]`}>{u.description}</p>
          )}
        </div>
        <aside className="md:pt-2">
          <span className="explore-stamp -rotate-2" aria-hidden>
            界
          </span>
          <dl className="mt-4 border-t-2 border-surface-text text-[15px] leading-snug">
            {facts.map((f) => (
              <div
                key={f.label}
                className="flex items-baseline justify-between gap-4 border-b border-dotted border-surface-text/40 py-2"
              >
                <dt className="text-surface-muted">{f.label}</dt>
                <dd className="font-semibold tabular-nums">{f.value}</dd>
              </div>
            ))}
          </dl>
        </aside>
      </header>

      {u.cosmology && (
        <section>
          <h4 className={subTitle}>{t('labs.multiverse.cosmology', 'Cosmologie')}</h4>
          <p className={`mt-3 border-l-[3px] border-shu pl-5 ${prose}`}>{u.cosmology}</p>
        </section>
      )}

      {factions.length > 0 && (
        <section>
          <h4 className={subTitle}>{t('labs.multiverse.factions', 'Factions')}</h4>
          <ul className="mt-3 grid gap-x-8 gap-y-6 sm:grid-cols-2">
            {factions.map((f) => (
              <li key={f.name} className="border-t-2 border-surface-text pt-3">
                <p className="font-manga text-base font-black uppercase italic tracking-tight text-surface-text">
                  {f.name}
                </p>
                <p className="mt-1 text-[15px] leading-snug text-surface-muted">{f.description}</p>
              </li>
            ))}
          </ul>
        </section>
      )}

      {characters.length > 0 && (
        <section>
          <h4 className={subTitle}>{t('labs.multiverse.characters', 'Personnages')}</h4>
          <ul className="mt-3 grid gap-x-8 gap-y-6 sm:grid-cols-2 lg:grid-cols-3">
            {characters.map((c) => {
              const power = Math.max(0, Math.min(10000, Number(c.power_level ?? 0)));
              return (
                <li key={c.name} className="flex gap-4">
                  <span
                    aria-hidden
                    className="flex h-12 w-12 shrink-0 -rotate-3 items-center justify-center rounded-full border-[3px] border-surface-text font-manga text-xl font-black italic text-surface-text"
                  >
                    {c.name.charAt(0).toUpperCase()}
                  </span>
                  <div className="min-w-0 flex-1">
                    <p className="text-[15px] font-semibold text-surface-text">{c.name}</p>
                    <p className="text-[15px] leading-snug text-surface-muted">{c.role}</p>
                    {c.power_level != null && (
                      <p className="mt-2 text-[13px] text-surface-muted">
                        <span className="mb-1 block h-1.5 w-full bg-surface-text/10" aria-hidden>
                          <span
                            className="block h-full bg-warning-ink"
                            style={{ width: `${(power / 10000) * 100}%` }}
                          />
                        </span>
                        {t('labs.multiverse.power', 'puissance {{value}}', {
                          value: power.toLocaleString('fr-FR'),
                        })}
                      </p>
                    )}
                  </div>
                </li>
              );
            })}
          </ul>
        </section>
      )}

      {episodes.length > 0 && (
        <section>
          <h4 className={subTitle}>{t('labs.multiverse.episodes', 'Épisodes')}</h4>
          <ol className="mt-3 max-w-3xl border-t-2 border-surface-text">
            {episodes.map((e) => (
              <li
                key={`${e.number}-${e.title}`}
                className="grid grid-cols-[3.5rem_minmax(0,1fr)] gap-4 border-b border-dotted border-surface-text/40 py-4"
              >
                <span
                  className="font-manga text-3xl font-black italic leading-none text-accent-ink"
                  aria-hidden
                >
                  {e.number}
                </span>
                <div>
                  <p className="text-[17px] font-semibold text-surface-text">
                    <span className="sr-only">{e.number}. </span>
                    {e.title}
                  </p>
                  <p className="mt-1 text-[15px] leading-snug text-surface-muted">{e.summary}</p>
                </div>
              </li>
            ))}
          </ol>
        </section>
      )}
    </article>
  );
};
