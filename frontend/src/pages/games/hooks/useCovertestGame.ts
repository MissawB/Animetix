import { useEffect, useMemo, useRef, useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { useCovertest } from '../../../features/games/hooks/useCovertest';
import { useGameSession } from '../../../features/games/hooks/useGameSession';
import {
  covertestService,
  type CovertestTitle,
} from '../../../features/games/services/covertestService';
import { pickFxCombo, fxFilter, type FxCombo } from '../../../features/games/utils/covertestFx';
import { normalizeText as norm } from '../../../utils/normalizeText';

export const MAX_ATTEMPTS: Record<string, number> = {
  Easy: 6,
  Normal: 4,
  Hard: 3,
  Impossible: 2,
  Tryhard: 3,
};

export const useCovertestGame = () => {
  const { gameState, loading, handleGuess, isGuessing, startGame, revealAnswer } = useCovertest();
  const location = useLocation();
  const navigate = useNavigate();
  const cfg = location.state as {
    mode?: 'session' | 'single';
    difficulty?: string;
    length?: number;
    guessVolume?: boolean;
    guessAuthor?: boolean;
    origin?: string;
  } | null;
  const mode = cfg?.mode ?? 'single';
  const sessionLength = cfg?.length ?? 1;
  const difficulty = cfg?.difficulty ?? 'Normal';
  const origin = cfg?.origin || undefined;
  const maxAttempts = MAX_ATTEMPTS[difficulty] ?? 4;
  const guessVolume = !!cfg?.guessVolume;
  const guessAuthor = !!cfg?.guessAuthor;
  const tryhard = difficulty === 'Tryhard';

  const { round, totalScore, results, sessionOver, lastRound, recordRound } =
    useGameSession(sessionLength);

  const [guess, setGuess] = useState('');
  const [titles, setTitles] = useState<CovertestTitle[]>([]);
  const [suggestions, setSuggestions] = useState<{ title: string; via?: string }[]>([]);
  const [showSug, setShowSug] = useState(false);
  const [loadedUrl, setLoadedUrl] = useState<string | null>(null);
  const [volumeGuess, setVolumeGuess] = useState('');
  const [authorGuess, setAuthorGuess] = useState('');
  const [bonusDone, setBonusDone] = useState(false);
  const [volumeCorrect, setVolumeCorrect] = useState(false);
  const [authorCorrect, setAuthorCorrect] = useState(false);
  const [fxCombo, setFxCombo] = useState<FxCombo>(() => pickFxCombo());
  const [advancing, setAdvancing] = useState(false);
  const [initializing, setInitializing] = useState(true);
  const started = useRef(false);

  useEffect(() => {
    if (started.current) return;
    started.current = true;
    startGame({ origin })
      .catch(() => {})
      .finally(() => setInitializing(false));
  }, [startGame, origin]);

  useEffect(() => {
    let active = true;
    covertestService
      .getTitles()
      .then((t) => {
        if (active) setTitles(t);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, []);

  const guesses = gameState?.guesses ?? [];
  const attemptsUsed = guesses.length;
  const won = guesses.some((g) => g.is_correct);
  const over = !!gameState?.game_over;
  const outOfTries = attemptsUsed >= maxAttempts;
  const coverLoaded = !!gameState?.cover_url && loadedUrl === gameState.cover_url;

  useEffect(() => {
    if (gameState && !over && !won && outOfTries) {
      revealAnswer().catch(() => {});
    }
  }, [gameState, over, won, outOfTries, revealAnswer]);

  const winningIdx = guesses.findIndex((g) => g.is_correct);
  const baseScore =
    won && winningIdx >= 0 ? Math.max(5, Math.round(100 * (1 - winningIdx / maxAttempts))) : 0;
  const volumeAvailable = gameState?.volume != null && gameState?.volume !== '';
  const authorAvailable = !!gameState?.author;
  const volumeOn = guessVolume && volumeAvailable;
  const authorOn = guessAuthor && authorAvailable;
  const bonusActive = won && (volumeOn || authorOn);
  const bonusPending = bonusActive && !bonusDone;
  const bonusScore = (volumeOn && volumeCorrect ? 30 : 0) + (authorOn && authorCorrect ? 30 : 0);
  const roundScore = baseScore + bonusScore;

  const resetBonus = () => {
    setBonusDone(false);
    setVolumeCorrect(false);
    setAuthorCorrect(false);
    setVolumeGuess('');
    setAuthorGuess('');
  };
  const nextCover = async () => {
    resetBonus();
    setFxCombo(pickFxCombo());
    await startGame({ origin }).catch(() => {});
  };

  const validateBonus = () => {
    if (volumeOn) {
      const want = String(gameState?.volume ?? '').replace(/[^0-9]/g, '');
      const got = volumeGuess.replace(/[^0-9]/g, '');
      setVolumeCorrect(!!got && got === want);
    }
    if (authorOn) {
      const g = norm(authorGuess);
      const want = norm(String(gameState?.author ?? ''));
      setAuthorCorrect(
        !!g && g.length >= 2 && (want.includes(g) || g.includes(want.split(',')[0].trim())),
      );
    }
    setBonusDone(true);
  };

  const blurPx = over ? 0 : Math.round(4 + Math.max(0, 1 - attemptsUsed / maxAttempts) * 20);
  const fxLevel = over ? 0 : Math.max(0, 1 - attemptsUsed / maxAttempts);
  const coverFilter = tryhard ? fxFilter(fxCombo, fxLevel, blurPx) : `blur(${blurPx}px)`;

  const onChange = (val: string) => {
    setGuess(val);
    const q = norm(val.trim());
    if (q.length < 2) {
      setSuggestions([]);
      setShowSug(false);
      return;
    }
    const starts: { title: string; via?: string }[] = [];
    const incl: { title: string; via?: string }[] = [];
    for (const t of titles) {
      if (norm(t.title).startsWith(q)) {
        starts.push({ title: t.title });
        continue;
      }
      const aliasStart = t.aliases.find((a) => norm(a).startsWith(q));
      if (aliasStart) {
        starts.push({ title: t.title, via: aliasStart });
        continue;
      }
      if (norm(t.title).includes(q)) {
        incl.push({ title: t.title });
        continue;
      }
      const aliasIncl = t.aliases.find((a) => norm(a).includes(q));
      if (aliasIncl) incl.push({ title: t.title, via: aliasIncl });
    }
    const sug = [...starts, ...incl].slice(0, 8);
    setSuggestions(sug);
    setShowSug(sug.length > 0);
  };

  const titleByNorm = useMemo(() => {
    const m = new Map<string, string>();
    for (const t of titles) m.set(norm(t.title), t.title);
    for (const t of titles)
      for (const a of t.aliases) {
        const k = norm(a);
        if (!m.has(k)) m.set(k, t.title);
      }
    return m;
  }, [titles]);
  const guessValid = titleByNorm.has(norm(guess.trim())) || suggestions.length > 0;

  const submit = async (value?: string) => {
    const raw = (value ?? guess).trim();
    if (!raw || isGuessing || over) return;
    const canonical = titleByNorm.get(norm(raw)) ?? suggestions[0]?.title;
    if (!canonical) return;
    setShowSug(false);
    setGuess('');
    setSuggestions([]);
    try {
      await handleGuess({ guess: canonical });
    } catch {
      /* toast already shown */
    }
  };

  const finishRound = async () => {
    const outcome = recordRound({ score: roundScore, won, secret: gameState?.secret_title });
    if (outcome === 'next') await nextCover();
  };

  const advance = async () => {
    if (advancing) return;
    setAdvancing(true);
    try {
      await (mode === 'session' ? finishRound() : nextCover());
    } finally {
      setAdvancing(false);
    }
  };

  return {
    // State / derived state
    gameState,
    loading,
    isGuessing,
    initializing,
    mode,
    isSession: mode === 'session',
    sessionLength,
    maxAttempts,
    round,
    totalScore,
    results,
    sessionOver,
    lastRound,
    guess,
    suggestions,
    showSug,
    setShowSug,
    guessValid,
    guesses,
    attemptsUsed,
    won,
    over,
    winningIdx,
    baseScore,
    roundScore,
    coverLoaded,
    setLoadedUrl,
    coverFilter,
    volumeOn,
    authorOn,
    bonusActive,
    bonusPending,
    bonusDone,
    volumeCorrect,
    authorCorrect,
    volumeGuess,
    setVolumeGuess,
    authorGuess,
    setAuthorGuess,
    advancing,
    // Actions
    onChange,
    submit,
    validateBonus,
    advance,
    navigate,
  };
};
