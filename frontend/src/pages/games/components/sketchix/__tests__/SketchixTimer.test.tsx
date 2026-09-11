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

  it('re-dérive le décalage sur un rafraîchissement de serverNow sans redémarrer le compte', () => {
    const onExpire = vi.fn();
    const { rerender } = render(
      <SketchixTimer endsAt={5010} serverNow={5000} onExpire={onExpire} />,
    );
    expect(screen.getByText('10')).toBeInTheDocument();
    act(() => {
      vi.advanceTimersByTime(2000);
    });
    expect(screen.getByText('8')).toBeInTheDocument();
    // Le serveur renvoie un `serverNow` plus avancé pour la MÊME manche
    // (`endsAt` inchangé) : le décalage doit être recalculé, sans réarmer
    // `fired` ni relancer l'intervalle depuis zéro. À 1002 s locales, le
    // nouveau décalage vaut 5003 - 1002 = 4001 (contre 4000 avant) ; 1000 ms
    // plus tard (1003 s locales), il reste 5010 - (1003 + 4001) = 6 s — une de
    // moins que si le décalage n'avait pas bougé, preuve qu'il a bien été
    // re-dérivé plutôt qu'ignoré.
    rerender(<SketchixTimer endsAt={5010} serverNow={5003} onExpire={onExpire} />);
    act(() => {
      vi.advanceTimersByTime(1000);
    });
    expect(screen.getByText('6')).toBeInTheDocument();
    expect(onExpire).not.toHaveBeenCalled();
    act(() => {
      vi.advanceTimersByTime(6000);
    });
    expect(screen.getByText('0')).toBeInTheDocument();
    expect(onExpire).toHaveBeenCalledTimes(1);
  });

  it('ignore un changement d’identité de onExpire après expiration (reconnexion socket)', () => {
    const onExpireA = vi.fn();
    const { rerender } = render(
      <SketchixTimer endsAt={5010} serverNow={5000} onExpire={onExpireA} />,
    );
    act(() => {
      vi.advanceTimersByTime(10500);
    });
    expect(screen.getByText('0')).toBeInTheDocument();
    expect(onExpireA).toHaveBeenCalledTimes(1);
    // Même `endsAt`, mais une NOUVELLE identité de callback (le socket s'est
    // reconnecté et la Room a recréé la fonction) : ni l'ancien ni le nouveau
    // callback ne doivent être rappelés.
    const onExpireB = vi.fn();
    rerender(<SketchixTimer endsAt={5010} serverNow={5000} onExpire={onExpireB} />);
    act(() => {
      vi.advanceTimersByTime(1000);
    });
    expect(onExpireA).toHaveBeenCalledTimes(1);
    expect(onExpireB).not.toHaveBeenCalled();
  });
});
