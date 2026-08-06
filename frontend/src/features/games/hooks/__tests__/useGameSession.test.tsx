import { renderHook, act } from '@testing-library/react';
import { describe, it, expect } from 'vitest';
import { useGameSession } from '../useGameSession';

describe('useGameSession', () => {
  it('starts at round 1 with no score, results, and session running', () => {
    const { result } = renderHook(() => useGameSession(5));
    expect(result.current.round).toBe(1);
    expect(result.current.totalScore).toBe(0);
    expect(result.current.results).toEqual([]);
    expect(result.current.sessionOver).toBe(false);
    expect(result.current.lastRound).toBe(false);
  });

  it('flags lastRound from the start of a single-round session', () => {
    const { result } = renderHook(() => useGameSession(1));
    expect(result.current.lastRound).toBe(true);
  });

  it('recordRound mid-session appends the result, adds the score and advances the round', () => {
    const { result } = renderHook(() => useGameSession(3));
    let outcome: 'next' | 'finished' | undefined;
    act(() => {
      outcome = result.current.recordRound({ score: 50, won: true, secret: 'One Piece' });
    });
    expect(outcome).toBe('next');
    expect(result.current.results).toEqual([{ score: 50, won: true, secret: 'One Piece' }]);
    expect(result.current.totalScore).toBe(50);
    expect(result.current.round).toBe(2);
    expect(result.current.sessionOver).toBe(false);
  });

  it('recordRound on the last round ends the session instead of advancing', () => {
    const { result } = renderHook(() => useGameSession(2));
    act(() => {
      result.current.recordRound({ score: 100, won: true });
    });
    let outcome: 'next' | 'finished' | undefined;
    act(() => {
      outcome = result.current.recordRound({ score: 0, won: false, secret: 'Bleach' });
    });
    expect(outcome).toBe('finished');
    expect(result.current.sessionOver).toBe(true);
    expect(result.current.round).toBe(2);
    expect(result.current.totalScore).toBe(100);
    expect(result.current.results).toEqual([
      { score: 100, won: true },
      { score: 0, won: false, secret: 'Bleach' },
    ]);
  });
});
