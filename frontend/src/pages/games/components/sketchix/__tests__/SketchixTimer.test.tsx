import '@testing-library/jest-dom';
import React from 'react';
import { render, screen, act } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { SketchixTimer } from '../SketchixTimer';

describe('SketchixTimer', () => {
  beforeEach(() => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date(1_000_000));
  });
  afterEach(() => vi.useRealTimers());

  it('compte depuis l’horloge serveur, pas l’horloge locale', () => {
    // serveur : now=5000 s, fin=5010 s ; local : 1000 s → décalage de 4000 s absorbé
    const onExpire = vi.fn();
    render(<SketchixTimer endsAt={5010} serverNow={5000} onExpire={onExpire} />);
    expect(screen.getByText('10')).toBeInTheDocument();
    act(() => {
      vi.advanceTimersByTime(4000);
    });
    expect(screen.getByText('6')).toBeInTheDocument();
    expect(onExpire).not.toHaveBeenCalled();
    act(() => {
      vi.advanceTimersByTime(6500);
    });
    expect(screen.getByText('0')).toBeInTheDocument();
    expect(onExpire).toHaveBeenCalledTimes(1);
  });
});
