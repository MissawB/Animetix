import React, { useMemo, useState } from 'react';
import { Compass, ImageOff, Layers, MapPin, Radar } from 'lucide-react';
import { useQuery } from '@tanstack/react-query';
import { motion, useReducedMotion } from 'framer-motion';
import { apiClient } from '../../utils/apiClient';
import { AnimatedPage } from '../../components/ui/AnimatedPage';
import {
  LANDSCAPE,
  PORTRAIT,
  entityEnglish,
  entityImage,
  entityNative,
  entityTitle,
  isGenerating,
  surveyMap,
  useNarrow,
  type LoreCommunity,
  type LoreEntity,
  type WorldMapResponse,
} from './loreCartography';
import PlaceholderMapNotice from './PlaceholderMapNotice';
import { Graticule, Plate } from './components/MapPlate';
import { MapGuide } from './components/MapGuide';
import { Modal } from '../../components/ui/Modal';

/** Nombre d'œuvres montrées directement dans le dossier ; le reste ouvre la popup. */
const DOSSIER_WORKS = 3;

/** L'encre des marques de la carte : halos, contours et plots. Or en nuit,
 *  ambre imprimé en matin — le token suit l'édition. */
const MARK = 'rgb(var(--color-warning-ink))';

/** Label court pour la planche : on retire le préfixe « Communauté » (redondant,
 *  chaque territoire en est une) et on tronque les noms longs — le nom complet
 *  reste dans le dossier et dans l'aria-label. Évite le télescopage des labels. */
const mapLabel = (name: string): string => {
  const short = name.replace(/^Communaut[ée]s?\s+/i, '').trim();
  return short.length > 22 ? `${short.slice(0, 21).trimEnd()}…` : short;
};

/** Une œuvre : affiche (jaquette) + titre principal (romaji) + titres
 *  alternatifs (anglais · original). */
const WorkRow: React.FC<{ entity: LoreEntity }> = ({ entity }) => {
  const title = entityTitle(entity);
  const english = entityEnglish(entity);
  const image = entityImage(entity);
  const alt = [english && english !== title ? english : null, entityNative(entity)]
    .filter(Boolean)
    .join(' · ');
  return (
    <li className="flex items-center gap-3 rounded-xl border border-warning-ink/15 bg-[#FDB913]/[0.04] p-2">
      <div className="h-14 w-10 shrink-0 overflow-hidden rounded-md border border-surface-text/10 bg-surface-bg">
        {image ? (
          <img
            src={image}
            alt=""
            loading="lazy"
            decoding="async"
            className="h-full w-full object-cover"
          />
        ) : (
          <span className="grid h-full w-full place-items-center text-surface-muted/40" aria-hidden>
            <ImageOff className="h-4 w-4" />
          </span>
        )}
      </div>
      <div className="min-w-0">
        <p className="truncate text-[13px] font-bold leading-tight text-surface-text">{title}</p>
        {alt && (
          <p className="mt-0.5 truncate text-[11px] leading-tight text-surface-muted">{alt}</p>
        )}
      </div>
    </li>
  );
};

const LoreWorldMapPage: React.FC = () => {
  const reduceMotion = useReducedMotion();
  const narrow = useNarrow();
  const VIEW = narrow ? PORTRAIT : LANDSCAPE;
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [hoveredId, setHoveredId] = useState<string | null>(null);
  const [worksOpen, setWorksOpen] = useState(false);

  const { data, isLoading, isError } = useQuery<WorldMapResponse>({
    queryKey: ['graph-world-map'],
    queryFn: () => apiClient('/api/v1/graph/world-map/'),
    // While the backend reports "generating", poll until the map lands.
    refetchInterval: (query) => (isGenerating(query.state.data) ? 5000 : false),
  });

  // Anything that is not a list of communities renders as "nothing surveyed yet"
  // rather than throwing (a malformed payload must not take the page down).
  const communities: LoreCommunity[] = useMemo(() => (Array.isArray(data) ? data : []), [data]);
  const generating = isGenerating(data);
  // Le backend marque les communautés issues de son repli codé en dur. Servies
  // sans le dire, elles se faisaient passer pour une analyse du catalogue
  // (constaté en prod les 5 et 6 septembre 2026). `some` et non `every` : une
  // seule communauté d'exemple suffit à rendre la carte non fiable.
  const isPlaceholderMap = communities.some((c) => c.is_placeholder);

  const territories = useMemo(() => surveyMap(communities, VIEW), [communities, VIEW]);
  const entityCount = communities.reduce((n, c) => n + (c.entities?.length ?? 0), 0);

  const selected = territories.find((t) => String(t.community.id) === selectedId) ?? territories[0];
  const selectedIndex = selected ? territories.indexOf(selected) : -1;

  if (isLoading) {
    return (
      <div className="min-h-screen bg-surface-bg">
        <div className="mx-auto max-w-7xl px-6 py-16">
          <Plate className="h-[520px] animate-pulse">
            <svg viewBox={`0 0 ${VIEW.w} ${VIEW.h}`} className="h-full w-full">
              <Graticule view={VIEW} />
            </svg>
          </Plate>
        </div>
      </div>
    );
  }

  if (isError) {
    return (
      <div className="min-h-screen bg-surface-bg">
        <div className="mx-auto max-w-7xl px-6 py-24">
          <Plate className="p-12 text-center">
            <h2 className="font-manga text-3xl font-black uppercase italic text-accent-ink">
              Carte indisponible
            </h2>
            <p className="mt-4 text-sm leading-relaxed text-surface-muted">
              Le service de cartographie ne répond pas pour le moment. Réessayez dans un instant.
            </p>
          </Plate>
        </div>
      </div>
    );
  }

  return (
    <AnimatedPage>
      <div className="min-h-screen bg-surface-bg bg-manga-overlay text-surface-text">
        <div className="mx-auto max-w-7xl px-6 py-12">
          {/* En-tête de page, en clair, avant la planche. */}
          <header className="mb-8">
            <div className="mb-3 flex items-center gap-3">
              <span className="explore-stamp -rotate-2" aria-hidden>
                図
              </span>
              <span className="text-[10px] font-black uppercase tracking-[0.3em] text-accent-ink">
                Atlas du lore
              </span>
            </div>
            <h1 className="font-manga text-4xl font-black uppercase italic leading-none tracking-tighter text-surface-text md:text-6xl">
              Lore World <span className="text-accent-ink">Map</span>
            </h1>
            <p className="mt-4 max-w-2xl text-base leading-relaxed text-surface-muted">
              Une carte des univers d&apos;anime : les œuvres qui se ressemblent sont regroupées en
              territoires. Cliquez sur l&apos;un d&apos;eux pour découvrir ce qu&apos;il contient.
            </p>
            {isPlaceholderMap && <PlaceholderMapNotice />}
            <span className="mt-6 block h-px bg-surface-text/10" aria-hidden />
          </header>

          <div className="grid grid-cols-1 gap-8 lg:grid-cols-12">
            {/* ── La planche : la carte EST le héros ── */}
            <div className="lg:col-span-8">
              <Plate>
                <svg
                  viewBox={`0 0 ${VIEW.w} ${VIEW.h}`}
                  className="h-full w-full"
                  role="img"
                  aria-label={`Carte du lore : ${communities.length} territoires relevés`}
                >
                  <defs>
                    <radialGradient id="land" cx="35%" cy="30%">
                      <stop offset="0%" style={{ stopColor: MARK }} stopOpacity="0.30" />
                      <stop offset="100%" style={{ stopColor: MARK }} stopOpacity="0.07" />
                    </radialGradient>
                    <radialGradient id="landActive" cx="35%" cy="30%">
                      <stop offset="0%" style={{ stopColor: MARK }} stopOpacity="0.55" />
                      <stop offset="100%" style={{ stopColor: MARK }} stopOpacity="0.18" />
                    </radialGradient>
                  </defs>

                  <Graticule view={VIEW} />

                  {territories.map((t, i) => {
                    const id = String(t.community.id);
                    const isActive = selected && String(selected.community.id) === id;
                    const isDimmed = hoveredId !== null && hoveredId !== id;

                    return (
                      <motion.g
                        key={id}
                        role="button"
                        tabIndex={0}
                        aria-label={`${t.community.name} — ${t.community.entities?.length ?? 0} entités`}
                        aria-pressed={!!isActive}
                        className="cursor-pointer outline-none focus-visible:[&>path]:stroke-white"
                        onClick={() => setSelectedId(id)}
                        onKeyDown={(e) => {
                          if (e.key === 'Enter' || e.key === ' ') {
                            e.preventDefault();
                            setSelectedId(id);
                          }
                        }}
                        onMouseEnter={() => setHoveredId(id)}
                        onMouseLeave={() => setHoveredId(null)}
                        onFocus={() => setHoveredId(id)}
                        onBlur={() => setHoveredId(null)}
                        initial={reduceMotion ? false : { opacity: 0 }}
                        animate={{ opacity: isDimmed ? 0.28 : 1 }}
                        transition={{ delay: reduceMotion ? 0 : i * 0.12, duration: 0.5 }}
                      >
                        {/* Coastline: drawn in, like a survey being plotted. */}
                        <motion.path
                          d={t.path}
                          fill={isActive ? 'url(#landActive)' : 'url(#land)'}
                          style={{ stroke: MARK }}
                          strokeWidth={isActive ? 2 : 1}
                          strokeOpacity={isActive ? 0.9 : 0.35}
                          initial={reduceMotion ? false : { pathLength: 0 }}
                          animate={{ pathLength: 1 }}
                          transition={{
                            delay: reduceMotion ? 0 : 0.2 + i * 0.12,
                            duration: reduceMotion ? 0 : 1.1,
                            ease: 'easeInOut',
                          }}
                        />

                        {/* Landmarks = the community's entities. Containment is the
                            only relation we actually know, so it is the only one drawn. */}
                        {t.landmarks.map((m) => (
                          <circle
                            key={m.label}
                            cx={m.x}
                            cy={m.y}
                            r={isActive ? 3 : 2}
                            style={{ fill: MARK }}
                            fillOpacity={isActive ? 0.95 : 0.5}
                          />
                        ))}

                        <text
                          x={t.cx}
                          y={t.cy + t.r + 16}
                          textAnchor="middle"
                          className="pointer-events-none select-none font-mono uppercase"
                          fontSize={10.5}
                          letterSpacing={1.5}
                          fill="#f1f2f6"
                          fillOpacity={isActive ? 0.95 : 0.45}
                        >
                          {mapLabel(t.community.name)}
                        </text>
                      </motion.g>
                    );
                  })}

                  {/* Unsurveyed plate: the empty state speaks the map's language. */}
                  {territories.length === 0 && (
                    <text
                      x={VIEW.w / 2}
                      y={VIEW.h / 2}
                      textAnchor="middle"
                      className="font-mono uppercase"
                      fontSize={13}
                      letterSpacing={4}
                      style={{ fill: MARK }}
                      fillOpacity={0.55}
                    >
                      {generating ? 'RELEVÉ EN COURS' : 'AUCUN TERRITOIRE RELEVÉ'}
                    </text>
                  )}

                  {/* Échelle — un instrument, pas une décoration : elle dit l'encodage. */}
                  <g transform={`translate(32, ${VIEW.h - 34})`}>
                    <line
                      x1={0}
                      y1={0}
                      x2={60}
                      y2={0}
                      style={{ stroke: MARK }}
                      strokeOpacity={0.5}
                      strokeWidth={2}
                    />
                    <text
                      x={70}
                      y={4}
                      className="font-mono uppercase"
                      fontSize={9}
                      letterSpacing={2}
                      fill="#f1f2f6"
                      fillOpacity={0.35}
                    >
                      Taille = nombre d&apos;œuvres
                    </text>
                  </g>
                </svg>

                {/* Cartouche discret sur la planche (le titre principal est au-dessus). */}
                <div className="pointer-events-none absolute left-6 top-6 flex items-center gap-2 lg:left-8 lg:top-8">
                  <span className="font-mono text-[9px] uppercase tracking-[0.35em] text-warning-ink/80">
                    {communities.length} territoires · {entityCount} œuvres
                  </span>
                </div>

                {generating && (
                  <div className="pointer-events-none absolute right-8 top-8 flex items-center gap-2 rounded-full border border-warning-ink/30 bg-[#FDB913]/10 px-4 py-2">
                    <Radar className="h-3.5 w-3.5 animate-spin text-warning-ink [animation-duration:3s]" />
                    <span className="font-mono text-[9px] uppercase tracking-[0.2em] text-warning-ink">
                      Relevé en cours
                    </span>
                  </div>
                )}
              </Plate>

              {/* Relevés : le tableau de bord de la planche. */}
              <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-3">
                {[
                  { icon: Layers, label: 'Territoires', value: communities.length },
                  { icon: MapPin, label: 'Œuvres', value: entityCount },
                  { icon: Compass, label: 'Méthode', value: 'Leiden' },
                ].map(({ icon: Icon, label, value }) => (
                  <div
                    key={label}
                    className="flex items-center gap-3 rounded-2xl border border-surface-text/10 bg-surface-card px-4 py-3"
                  >
                    <Icon className="h-4 w-4 shrink-0 text-warning-ink/70" />
                    <div className="min-w-0">
                      <p className="text-[9px] font-black uppercase tracking-[0.2em] text-surface-muted">
                        {label}
                      </p>
                      <p className="font-manga truncate text-lg font-black uppercase italic text-surface-text">
                        {value}
                      </p>
                    </div>
                  </div>
                ))}
              </div>
            </div>

            {/* ── Dossier : ce que contient le territoire sélectionné ── */}
            <div className="lg:col-span-4">
              <div className="sticky top-24 overflow-hidden rounded-[2rem] border border-surface-text/10 bg-surface-card">
                {/* Habillage « fiche de relevé » : filet shu, trame, sceau or. */}
                <span
                  className="pointer-events-none absolute inset-x-0 top-0 h-px bg-gradient-to-r from-[#E8442B] via-[#E8442B]/20 to-transparent"
                  aria-hidden
                />
                <div
                  className="explore-halftone pointer-events-none absolute inset-0 opacity-[0.04]"
                  aria-hidden
                />
                <div
                  className="pointer-events-none absolute -bottom-16 -right-16 h-56 w-56 rounded-full bg-[#FDB913]/[0.06] blur-[80px]"
                  aria-hidden
                />

                <div className="relative p-8">
                  {selected ? (
                    <motion.div
                      key={String(selected.community.id)}
                      initial={reduceMotion ? false : { opacity: 0, y: 8 }}
                      animate={{ opacity: 1, y: 0 }}
                      transition={{ duration: 0.35 }}
                    >
                      {/* En-tête de fiche : sceau + libellé + numéro de dossier. */}
                      <div className="mb-5 flex items-start justify-between gap-3">
                        <div className="flex items-center gap-3">
                          <span
                            className="font-manga grid h-11 w-11 shrink-0 place-items-center rounded-xl border border-warning-ink/30 bg-surface-bg text-xl font-black text-warning-ink"
                            aria-hidden
                          >
                            領
                          </span>
                          <div>
                            <p className="text-[10px] font-black uppercase tracking-[0.3em] text-accent-ink">
                              Territoire
                            </p>
                            <p className="font-mono text-[9px] uppercase tracking-[0.2em] text-surface-muted">
                              Dossier · {communities.length} au total
                            </p>
                          </div>
                        </div>
                        {selectedIndex >= 0 && (
                          <span className="font-mono text-[10px] font-black tracking-widest text-surface-muted">
                            N° {String(selectedIndex + 1).padStart(2, '0')}
                          </span>
                        )}
                      </div>

                      <h2 className="font-manga text-2xl font-black uppercase italic leading-tight text-surface-text">
                        {selected.community.name}
                      </h2>

                      {/* Chiffre-clé : le poids du territoire, voix données (or). */}
                      <div className="mt-5 flex items-baseline gap-2">
                        <span className="font-manga text-4xl font-black italic tabular-nums leading-none text-warning-ink">
                          {selected.community.entities?.length ?? 0}
                        </span>
                        <span className="text-[10px] font-black uppercase tracking-widest text-surface-muted">
                          œuvres regroupées
                        </span>
                      </div>

                      {/* Tags/genres qui définissent le cluster — mis en avant (encre shu). */}
                      {(selected.community.themes?.length ?? 0) > 0 && (
                        <div className="mt-7">
                          <p className="mb-3 flex items-center gap-2 text-[10px] font-black uppercase tracking-[0.25em] text-surface-muted">
                            <span className="h-3 w-0.5 bg-shu" aria-hidden /> Thèmes du regroupement
                          </p>
                          <ul className="flex flex-wrap gap-2">
                            {(selected.community.themes ?? []).slice(0, 8).map((theme) => (
                              <li
                                key={theme}
                                className="rounded-md border border-shu/30 bg-shu/10 px-2.5 py-1 text-[10px] font-black uppercase tracking-wide text-accent-ink"
                              >
                                {theme}
                              </li>
                            ))}
                          </ul>
                        </div>
                      )}

                      <div className="mt-7">
                        <p className="mb-3 flex items-center gap-2 text-[10px] font-black uppercase tracking-[0.25em] text-surface-muted">
                          <span className="h-3 w-0.5 bg-[#FDB913]" aria-hidden /> Œuvres clés
                        </p>
                        <ul className="space-y-2">
                          {(selected.community.entities ?? [])
                            .slice(0, DOSSIER_WORKS)
                            .map((entity) => (
                              <WorkRow key={entityTitle(entity)} entity={entity} />
                            ))}
                        </ul>
                        {(selected.community.entities?.length ?? 0) > DOSSIER_WORKS && (
                          <button
                            type="button"
                            onClick={() => setWorksOpen(true)}
                            className="mt-3 inline-flex items-center gap-1.5 rounded-full border border-warning-ink/25 bg-[#FDB913]/[0.06] px-4 py-2 text-[11px] font-black uppercase tracking-widest text-warning-ink transition-colors hover:border-warning-ink/60 hover:bg-[#FDB913]/10"
                          >
                            + {(selected.community.entities?.length ?? 0) - DOSSIER_WORKS} autres
                            œuvres
                          </button>
                        )}
                      </div>

                      <p className="mt-8 border-t border-surface-text/10 pt-5 text-xs leading-relaxed text-surface-muted">
                        Cliquez un autre territoire sur la carte pour ouvrir son dossier.
                      </p>

                      {/* Popup : toutes les œuvres du territoire (triées par popularité). */}
                      <Modal
                        isOpen={worksOpen}
                        onClose={() => setWorksOpen(false)}
                        title={selected.community.name}
                        size="lg"
                        contentClassName="!bg-surface-card !border-surface-text/10"
                        closeButtonAriaLabel="Fermer la liste des œuvres"
                      >
                        <p className="mb-4 text-[10px] font-black uppercase tracking-[0.25em] text-surface-muted">
                          {selected.community.entities?.length ?? 0} œuvres · triées par popularité
                        </p>
                        <ul className="grid max-h-[60vh] grid-cols-1 gap-2 overflow-y-auto pr-1 sm:grid-cols-2">
                          {(selected.community.entities ?? []).map((entity) => (
                            <WorkRow key={entityTitle(entity)} entity={entity} />
                          ))}
                        </ul>
                      </Modal>
                    </motion.div>
                  ) : (
                    <div>
                      <p className="text-[10px] font-black uppercase tracking-[0.3em] text-accent-ink">
                        {generating ? 'Relevé en cours' : 'Carte vierge'}
                      </p>
                      <h2 className="font-manga mt-2 text-2xl font-black uppercase italic leading-tight text-surface-text">
                        {generating ? 'La carte se prépare' : 'Aucun territoire relevé'}
                      </h2>
                      <p className="mt-5 text-sm leading-relaxed text-surface-muted">
                        {generating
                          ? "Les territoires s'afficheront ici dès que la carte est prête. Cette page se met à jour toute seule."
                          : 'La carte est reconstruite chaque nuit : les œuvres sont regroupées et chaque territoire reçoit un résumé.'}
                      </p>
                    </div>
                  )}
                </div>
              </div>
            </div>
          </div>

          {/* ── Deux repères en clair : lire la carte, et d'où elle vient ── */}
          <MapGuide />
        </div>
      </div>
    </AnimatedPage>
  );
};

export default LoreWorldMapPage;
