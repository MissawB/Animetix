import React from 'react';
import { useTranslation } from 'react-i18next';
import { Check, Vote } from 'lucide-react';
import { SketchixTimer } from './SketchixTimer';
import type { SketchixPlayer, SketchixRound } from './sketchixTypes';

interface Props {
  round: SketchixRound;
  players: SketchixPlayer[];
  myId: string;
  /** `cid` déjà voté (état serveur `my_vote`) ; `null` tant que je n'ai pas voté. */
  myVote: string | null;
  serverNow: number;
  onVote(cid: string): void;
}

// Le chrono de vote est purement indicatif : c'est le serveur qui clôt le
// vote (`voting_until` ou tous les présents ont voté), le client ne fait rien.
const noop = () => undefined;

/** Galerie de vote du mode gratuit : une vignette par joueur, la mienne et
 *  celles sans dessin ne sont pas cliquables ; un seul vote, ensuite tout se
 *  fige et la vignette choisie porte « Ton vote ». */
export const SketchixVote: React.FC<Props> = ({
  round,
  players,
  myId,
  myVote,
  serverNow,
  onVote,
}) => {
  const { t } = useTranslation();
  const voted = Object.values(round.votes ?? {}).reduce((sum, n) => sum + n, 0);
  const done = myVote !== null;
  return (
    <section className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h2 className="flex items-center gap-2 font-manga text-3xl font-black italic uppercase tracking-tight text-surface-text">
            <Vote className="w-7 h-7 text-accent-ink" aria-hidden />
            {t('games.sketchix.vote.title', 'Vote pour le meilleur dessin')}
          </h2>
          <p className="mt-1 text-[11px] font-bold uppercase tracking-widest text-surface-muted">
            {t('games.sketchix.vote.count', '{{n}}/{{m}} ont voté', {
              n: voted,
              m: players.length,
            })}
          </p>
        </div>
        <SketchixTimer
          endsAt={round.voting_until ?? serverNow}
          serverNow={serverNow}
          onExpire={noop}
        />
      </div>
      <ul className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-4">
        {players.map((p) => {
          const thumb = round.submissions[p.id]?.thumbnail;
          const isMe = p.id === myId;
          const isMyVote = myVote === p.id;
          const disabled = isMe || done;
          const label = t('games.sketchix.results.drawing_of', 'Dessin de {{name}}', {
            name: p.name,
          });
          return (
            <li
              key={p.id}
              className={`rounded-2xl border p-3 flex flex-col gap-2 bg-surface-card ${
                isMyVote ? 'border-accent-ink' : 'border-surface-text/10'
              }`}
            >
              {/* Seule une data-URL image sort du canvas ; tout autre contenu
                  (URL externe glissée dans le salon) n'est pas rendu. */}
              {thumb?.startsWith('data:image/') ? (
                <button
                  type="button"
                  disabled={disabled}
                  aria-disabled={disabled || undefined}
                  aria-label={label}
                  onClick={() => onVote(p.id)}
                  className={`w-full aspect-square rounded-lg bg-surface-bg overflow-hidden border-2 p-0 transition ${
                    isMyVote ? 'border-accent-ink' : 'border-transparent'
                  } ${
                    disabled
                      ? 'cursor-default'
                      : 'cursor-pointer hover:border-accent-ink focus-visible:border-accent-ink'
                  }`}
                >
                  <img src={thumb} alt={label} className="w-full h-full object-contain" />
                </button>
              ) : (
                <div className="w-full aspect-square rounded-lg bg-surface-bg grid place-items-center text-[10px] uppercase tracking-widest text-surface-muted">
                  {t('games.sketchix.results.no_drawing', 'Pas de dessin')}
                </div>
              )}
              <div className="flex items-center justify-between gap-2">
                <span className="text-sm font-bold text-surface-text truncate">{p.name}</span>
                {isMe && (
                  <span className="text-[10px] uppercase tracking-widest text-surface-muted">
                    {t('games.sketchix.vote.mine', 'Ton dessin')}
                  </span>
                )}
                {isMyVote && (
                  <span className="flex items-center gap-1 text-[10px] font-black uppercase tracking-widest text-accent-ink">
                    <Check className="w-3 h-3" aria-hidden />
                    {t('games.sketchix.vote.yours', 'Ton vote')}
                  </span>
                )}
              </div>
            </li>
          );
        })}
      </ul>
    </section>
  );
};
