import { useState } from 'react';

export interface RoundResult {
  score: number;
  won: boolean;
  secret?: string;
}

/**
 * Session machinery shared by round-based games (Blindtest, Covertest):
 * round counter, cumulative score, per-round results and end-of-session flag.
 * `recordRound` reports whether the caller should load the next round or
 * show the session summary.
 */
export const useGameSession = (sessionLength: number) => {
  const [round, setRound] = useState(1);
  const [totalScore, setTotalScore] = useState(0);
  const [results, setResults] = useState<RoundResult[]>([]);
  const [sessionOver, setSessionOver] = useState(false);

  const lastRound = round >= sessionLength;

  const recordRound = (result: RoundResult): 'next' | 'finished' => {
    setResults((r) => [...r, result]);
    setTotalScore((t) => t + result.score);
    if (round >= sessionLength) {
      setSessionOver(true);
      return 'finished';
    }
    setRound((r) => r + 1);
    return 'next';
  };

  return { round, totalScore, results, sessionOver, lastRound, recordRound };
};
