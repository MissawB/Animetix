import { renderHook, act } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { useSuwayomiWakeRetry } from '../useSuwayomiWakeRetry';

// Ces tests affirment un appel EFFECTIF après avancée des minuteries, pas un
// `waitFor(mock appelé)` — lequel réussit au premier essai synchrone et ne
// prouve rien. Ils sont vérifiés par mutation (neutraliser l'appel doit les
// faire rougir).
const startingError = (retryAfter = 15) => {
  const err = new Error('démarrage') as Error & {
    status?: number;
    state?: string;
    retryAfter?: number;
  };
  err.status = 503;
  err.state = 'starting';
  err.retryAfter = retryAfter;
  return err;
};

beforeEach(() => vi.useFakeTimers());
afterEach(() => vi.useRealTimers());

describe('useSuwayomiWakeRetry', () => {
  it('ne relance rien tant qu il n y a pas d erreur', () => {
    const reload = vi.fn();
    renderHook(() => useSuwayomiWakeRetry(null, reload));

    act(() => {
      vi.advanceTimersByTime(60_000);
    });

    expect(reload).not.toHaveBeenCalled();
  });

  it('relance après le délai annoncé', () => {
    const reload = vi.fn();
    renderHook(() => useSuwayomiWakeRetry(startingError(15), reload));

    // Avant l'échéance, rien : une reprise immédiate martèlerait un serveur
    // qui met une minute à démarrer.
    act(() => {
      vi.advanceTimersByTime(14_000);
    });
    expect(reload).not.toHaveBeenCalled();

    act(() => {
      vi.advanceTimersByTime(1_500);
    });
    expect(reload).toHaveBeenCalledTimes(1);
  });

  it('ne relance pas sur un état qui n est pas starting', () => {
    const reload = vi.fn();
    const asleep = startingError();
    (asleep as unknown as { state: string }).state = 'asleep';

    renderHook(() => useSuwayomiWakeRetry(asleep, reload));
    act(() => {
      vi.advanceTimersByTime(120_000);
    });

    // `asleep` signifie « personne ne l'a démarrée ». Repasser en boucle
    // n'allumerait rien et masquerait l'invitation à se connecter.
    expect(reload).not.toHaveBeenCalled();
  });

  it('abandonne après le plafond de tentatives', () => {
    const reload = vi.fn();
    const { result, rerender } = renderHook(({ err }) => useSuwayomiWakeRetry(err, reload), {
      initialProps: { err: startingError(15) as unknown },
    });

    // L'erreur persiste : on simule neuf échéances, une de plus que le plafond.
    for (let i = 0; i < 9; i += 1) {
      act(() => {
        vi.advanceTimersByTime(15_500);
      });
      rerender({ err: startingError(15) });
    }

    expect(reload).toHaveBeenCalledTimes(8);
    expect(result.current.givenUp).toBe(true);
  });

  it('remet le compteur à zéro quand l erreur disparaît', () => {
    const reload = vi.fn();
    const { result, rerender } = renderHook(({ err }) => useSuwayomiWakeRetry(err, reload), {
      initialProps: { err: startingError(15) as unknown },
    });

    act(() => {
      vi.advanceTimersByTime(15_500);
    });
    expect(result.current.attempts).toBe(1);

    rerender({ err: null });
    expect(result.current.attempts).toBe(0);
    expect(result.current.givenUp).toBe(false);
  });
});
