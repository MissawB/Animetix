import React from 'react';
import { useTranslation } from 'react-i18next';
import { ArrowRight, Home, Trophy } from 'lucide-react';
import type { SketchixHistoryEntry, SketchixPlayer, SketchixRound } from './sketchixTypes';

interface Props {
  state: 'results' | 'final';
  round: SketchixRound;
  players: SketchixPlayer[];
  history: SketchixHistoryEntry[];
  isHost: boolean;
  onNext(): void;
  onLobby(): void;
}

export const SketchixResults: React.FC<Props> = ({
  state,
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
  return (
    <div className="space-y-8">
      <section>
        <h2 className="font-manga text-3xl font-black italic uppercase tracking-tight text-surface-text">
          {t('games.sketchix.results.title', 'Verdict de l’IA — {{title}}', {
            title: round.character.title,
          })}
        </h2>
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
                  {r.status === 'scored' && (
                    <span className="font-manga text-2xl font-black text-surface-text">
                      {r.score} %
                    </span>
                  )}
                  {r.status === 'guest' && (
                    <span className="text-[10px] uppercase tracking-widest text-surface-muted">
                      {t('games.sketchix.results.guest', 'Invité')}
                    </span>
                  )}
                  {(r.status === 'failed' || r.status === 'pending') && (
                    <span className="text-[10px] uppercase tracking-widest text-surface-muted">
                      {t('games.sketchix.results.failed', 'Non noté')}
                    </span>
                  )}
                </div>
                {sub?.recognized_rank && (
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
