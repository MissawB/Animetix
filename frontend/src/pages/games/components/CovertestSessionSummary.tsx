import React from 'react';
import { useTranslation } from 'react-i18next';
import { Trophy } from 'lucide-react';

interface CovertestSessionSummaryProps {
  sessionLength: number;
  results: { score: number; won: boolean; secret?: string }[];
  totalScore: number;
  onNewSession: () => void;
}

export const CovertestSessionSummary: React.FC<CovertestSessionSummaryProps> = ({
  sessionLength,
  results,
  totalScore,
  onNewSession,
}) => {
  const { t } = useTranslation();
  const maxScore = sessionLength * 100;
  const wins = results.filter((r) => r.won).length;

  return (
    <div className="min-h-screen bg-surface-bg text-surface-text">
      <div className="max-w-2xl mx-auto px-6 py-20">
        <div className="rounded-2xl border border-surface-text/10 bg-surface-card p-8 md:p-10 text-center">
          <Trophy className="w-14 h-14 text-warning-ink mx-auto mb-4" />
          <h1 className="font-manga text-4xl font-black italic uppercase text-surface-text">
            {t('games.covertest.session_over_title', 'Session terminée')}
          </h1>
          <p className="font-manga mt-6 text-6xl font-black italic text-warning-ink">
            {totalScore}
          </p>
          <p className="text-xs font-black uppercase tracking-widest text-surface-muted mt-1">
            {t('games.covertest.session_score_summary', {
              defaultValue: 'sur {{maxScore}} points · {{wins}}/{{total}} trouvés',
              maxScore,
              wins,
              total: sessionLength,
            })}
          </p>
          <div className="mt-8 grid grid-cols-5 sm:grid-cols-10 gap-1.5">
            {results.map((r, i) => (
              <div
                key={i}
                title={
                  t('games.covertest.round_tooltip', {
                    defaultValue: 'Manche {{num}}: {{score}} pts',
                    num: i + 1,
                    score: r.score,
                  }) + (r.secret ? ` — ${r.secret}` : '')
                }
                className={`h-8 rounded-md grid place-items-center text-[10px] font-black ${
                  r.won
                    ? 'bg-[#FDB913]/15 text-warning-ink'
                    : // `shu-bright` : sur la teinte rouge à 15 % composée avec
                      // le panneau `surface-card`, le rouge de marque tombe à 4.17:1.
                      'bg-shu/15 text-accent-ink'
                }`}
              >
                {r.score}
              </div>
            ))}
          </div>
          <div className="flex gap-3 justify-center mt-10">
            <button
              onClick={onNewSession}
              className="inline-flex items-center justify-center gap-2 px-8 py-4 rounded-xl bg-shu hover:bg-shu-bright text-on-accent font-manga font-black italic uppercase tracking-wide transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-warning-ink"
            >
              {t('games.covertest.new_session', 'NOUVELLE SESSION')}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};
