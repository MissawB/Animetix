import React from 'react';
import { useTranslation } from 'react-i18next';
import type { TFunction } from 'i18next';
import { ArrowRight, Home, Trophy } from 'lucide-react';
import type {
  SketchixHistoryEntry,
  SketchixMode,
  SketchixPlayer,
  SketchixRound,
  SketchixSubject,
} from './sketchixTypes';

interface Props {
  state: 'results' | 'final';
  mode: SketchixMode;
  round: SketchixRound;
  players: SketchixPlayer[];
  history: SketchixHistoryEntry[];
  isHost: boolean;
  onNext(): void;
  onLobby(): void;
}

/** Libellés des filtres hardcore (noms alignés sur `sketchix_filters.py`) ;
 *  un nom inconnu est affiché tel quel plutôt que caché. */
const filterLabel = (t: TFunction, name: string): string => {
  switch (name) {
    case 'pixelate':
      return t('games.sketchix.filters.pixelate', 'Pixelisé');
    case 'blur':
      return t('games.sketchix.filters.blur', 'Flou');
    case 'posterize':
      return t('games.sketchix.filters.posterize', 'Postérisé');
    case 'invert':
      return t('games.sketchix.filters.invert', 'Négatif');
    case 'edges':
      return t('games.sketchix.filters.edges', 'Contours');
    case 'swirl':
      return t('games.sketchix.filters.swirl', 'Vrille');
    case 'tiles':
      return t('games.sketchix.filters.tiles', 'Puzzle');
    case 'hue_shift':
      return t('games.sketchix.filters.hue_shift', 'Teinte décalée');
    default:
      return name;
  }
};

/** Révélation hardcore : l'image déformée que les joueurs ont vue à côté de
 *  l'original, avec la chaîne des filtres appliqués. */
const HardcoreReveal: React.FC<{ subject: SketchixSubject; original: string }> = ({
  subject,
  original,
}) => {
  const { t } = useTranslation();
  const filters = (subject.filters ?? []).map((f) => filterLabel(t, f)).join(' + ');
  return (
    <div className="mt-4 rounded-2xl border border-surface-text/10 bg-surface-card p-4 grid sm:grid-cols-2 gap-4">
      <figure className="flex flex-col gap-2">
        <img
          src={subject.image}
          alt={t('games.sketchix.results.filtered_alt', 'Image filtrée')}
          className="w-full aspect-square object-contain rounded-xl bg-surface-bg"
        />
        <figcaption className="text-[10px] font-black uppercase tracking-widest text-warning-ink">
          {t('games.sketchix.results.filters', 'Filtres')}
          {filters && <span className="ml-2 text-surface-text">{filters}</span>}
        </figcaption>
      </figure>
      <figure className="flex flex-col gap-2">
        <img
          src={original}
          alt={t('games.sketchix.results.original_alt', "Image d'origine")}
          className="w-full aspect-square object-contain rounded-xl bg-surface-bg"
        />
        <figcaption className="text-[10px] font-black uppercase tracking-widest text-accent-ink">
          {t('games.sketchix.results.original', 'Original')}
          <span className="ml-2 text-surface-text">{subject.title}</span>
        </figcaption>
      </figure>
    </div>
  );
};

export const SketchixResults: React.FC<Props> = ({
  state,
  mode,
  round,
  players,
  history,
  isHost,
  onNext,
  onLobby,
}) => {
  const { t } = useTranslation();
  const last = history[history.length - 1];
  const byId = Object.fromEntries(players.map((p) => [p.id, p]));
  const cumul = [...players].sort((a, b) => b.total_score - a.total_score);
  const free = mode === 'free';
  return (
    <div className="space-y-8">
      <section>
        <h2 className="font-manga text-3xl font-black italic uppercase tracking-tight text-surface-text">
          {free
            ? t('games.sketchix.results.title_free', 'Verdict des joueurs — {{title}}', {
                title: round.subject.title,
              })
            : t('games.sketchix.results.title', 'Verdict de l’IA — {{title}}', {
                title: round.subject.title,
              })}
        </h2>
        {round.subject.original_image && (
          <HardcoreReveal subject={round.subject} original={round.subject.original_image} />
        )}
        <ul className="mt-4 grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-4">
          {(last?.ranking ?? []).map((r, i) => {
            const sub = round.submissions[r.cid];
            const name = byId[r.cid]?.name ?? r.name;
            return (
              <li
                key={r.cid}
                className="rounded-2xl border border-surface-text/10 bg-surface-card p-3 flex flex-col gap-2"
              >
                {/* Seule une data-URL image sort du canvas ; tout autre
                    contenu (URL externe glissée dans le salon) n'est pas rendu. */}
                {sub?.thumbnail?.startsWith('data:image/') ? (
                  <img
                    src={sub.thumbnail}
                    alt={t('games.sketchix.results.drawing_of', 'Dessin de {{name}}', { name })}
                    className="w-full aspect-square object-contain rounded-lg bg-surface-bg"
                  />
                ) : (
                  <div className="w-full aspect-square rounded-lg bg-surface-bg grid place-items-center text-[10px] uppercase tracking-widest text-surface-muted">
                    {t('games.sketchix.results.no_drawing', 'Pas de dessin')}
                  </div>
                )}
                <div className="flex items-center justify-between">
                  <span className="text-sm font-bold text-surface-text">
                    {i === 0 && r.score !== null && (
                      <Trophy className="w-4 h-4 inline mr-1 text-warning-ink" aria-hidden />
                    )}
                    {name}
                  </span>
                  {free && (
                    <span className="font-manga text-2xl font-black text-surface-text">
                      {t('games.sketchix.results.votes', '{{count}} vote(s)', {
                        count: r.score ?? 0,
                      })}
                    </span>
                  )}
                  {!free && r.status === 'scored' && (
                    <span className="font-manga text-2xl font-black text-surface-text">
                      {r.score} %
                    </span>
                  )}
                  {!free && r.status === 'guest' && (
                    <span className="text-[10px] uppercase tracking-widest text-surface-muted">
                      {t('games.sketchix.results.guest', 'Invité')}
                    </span>
                  )}
                  {!free && (r.status === 'failed' || r.status === 'pending') && (
                    <span className="text-[10px] uppercase tracking-widest text-surface-muted">
                      {t('games.sketchix.results.failed', 'Non noté')}
                    </span>
                  )}
                </div>
                {!free && sub?.recognized_rank && (
                  <span className="text-[10px] font-black uppercase tracking-widest text-accent-ink">
                    {t('games.sketchix.results.recognized', 'Reconnu par l’IA — rang {{rank}}', {
                      rank: sub.recognized_rank,
                    })}
                  </span>
                )}
              </li>
            );
          })}
        </ul>
      </section>
      <section className="rounded-2xl border border-surface-text/10 bg-surface-card p-4">
        <h3 className="text-[11px] font-black uppercase tracking-[0.25em] text-surface-muted">
          {t('games.sketchix.results.cumul', 'Cumul')}
        </h3>
        <ol className="mt-2 space-y-1">
          {cumul.map((p, i) => (
            <li key={p.id} className="flex justify-between text-sm text-surface-text">
              <span>
                {i + 1}. {p.name}
              </span>
              <span className="font-black">{p.total_score}</span>
            </li>
          ))}
        </ol>
      </section>
      {isHost && (
        <div className="flex gap-3">
          {state === 'results' && (
            <button
              type="button"
              onClick={onNext}
              className="flex-1 py-4 rounded-xl bg-shu hover:bg-shu-bright text-on-accent font-manga font-black italic uppercase tracking-widest flex items-center justify-center gap-2 border-none cursor-pointer"
            >
              {t('games.sketchix.results.next', 'Manche suivante')}{' '}
              <ArrowRight className="w-5 h-5" />
            </button>
          )}
          <button
            type="button"
            onClick={onLobby}
            className="flex-1 py-4 rounded-xl border border-surface-text/15 text-surface-text font-black uppercase tracking-widest flex items-center justify-center gap-2 cursor-pointer"
          >
            <Home className="w-5 h-5" /> {t('games.sketchix.results.lobby', 'Retour au salon')}
          </button>
        </div>
      )}
    </div>
  );
};
