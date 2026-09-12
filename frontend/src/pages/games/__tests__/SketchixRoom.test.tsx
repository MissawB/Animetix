import '@testing-library/jest-dom';
import React from 'react';
import { render, screen, fireEvent, act, cleanup } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { describe, it, expect, vi, beforeEach } from 'vitest';

const socket = {
  gameState: {} as Record<string, unknown>,
  connected: true,
  sendAction: vi.fn(),
  messages: [],
  reconnecting: false,
};
vi.mock('../../../hooks/useSocket', () => ({ default: () => socket }));
const roundHook = vi.fn((_args: unknown) => ({
  locked: false,
  submitting: false,
  onTimerExpire: vi.fn(),
}));
vi.mock('../hooks/useSketchixRound', () => ({
  useSketchixRound: (args: unknown) => roundHook(args),
}));
vi.mock('../../../store/authStore', () => ({
  useAuthStore: (sel: (s: { isAuthenticated: boolean }) => unknown) =>
    sel({ isAuthenticated: true }),
}));
vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(null);

import SketchixRoom from '../SketchixRoom';

const base = {
  my_id: 'h',
  players: [{ id: 'h', name: 'Host', total_score: 0, is_host: true, is_guest: false }],
  settings: { difficulty: 'Normal', round_seconds: 60, rounds: 3 },
  history: [],
  messages: [],
  server_now: 1000,
  round: {
    index: 1,
    subject: { kind: 'character', title: 'Chara', image: 'x.png', external_id: '1' },
    started_at: 1000,
    ends_at: 1060,
    scoring_since: null,
    submissions: { h: { status: 'pending', score: null, recognized_rank: null } },
  },
};

function show(state: string, extra: Record<string, unknown> = {}) {
  socket.gameState = { ...base, state, ...extra };
  render(
    <MemoryRouter initialEntries={['/sketchix/room/ABCDE/']}>
      <Routes>
        <Route path="/sketchix/room/:roomCode/" element={<SketchixRoom />} />
      </Routes>
    </MemoryRouter>,
  );
}

describe('SketchixRoom', () => {
  beforeEach(() => {
    socket.sendAction.mockReset();
    roundHook.mockClear();
  });

  it('lobby : réglages et code du salon', () => {
    show('lobby', { round: null });
    expect(screen.getByText('ABCDE')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /lancer la manche/i })).toBeInTheDocument();
  });

  it('lobby : lancer la manche et changer un réglage envoient les bonnes actions', () => {
    show('lobby', { round: null });
    fireEvent.click(screen.getByRole('button', { name: /lancer la manche/i }));
    expect(socket.sendAction).toHaveBeenCalledWith('start_round');

    fireEvent.click(screen.getByRole('button', { name: /^Hard$/i }));
    expect(socket.sendAction).toHaveBeenCalledWith('set_settings', {
      difficulty: 'Hard',
      round_seconds: 60,
      rounds: 3,
    });
  });

  it("lobby : pas d'hôte, pas de bouton pour lancer la manche", () => {
    show('lobby', {
      round: null,
      players: [{ id: 'h', name: 'Host', total_score: 0, is_host: false, is_guest: false }],
    });
    expect(screen.queryByRole('button', { name: /lancer la manche/i })).toBeNull();
  });

  it('drawing : référence, chrono et canvas', () => {
    show('drawing');
    expect(screen.getByAltText('Chara')).toBeInTheDocument();
    expect(screen.getByRole('timer')).toBeInTheDocument();
    expect(screen.getByRole('img', { name: /zone de dessin/i })).toBeInTheDocument();
  });

  it('scoring : le canvas reste visible et un état d’attente s’affiche', () => {
    show('scoring', { round: { ...base.round, scoring_since: 1060 } });
    expect(screen.getByText(/l’ia regarde/i)).toBeInTheDocument();
  });

  it('scoring : un tick part toutes les 3 s tant que l’état dure, puis s’arrête', () => {
    vi.useFakeTimers();
    try {
      show('scoring', { round: { ...base.round, scoring_since: 1060 } });
      expect(socket.sendAction).not.toHaveBeenCalledWith('tick', expect.anything());
      act(() => {
        vi.advanceTimersByTime(3000);
      });
      expect(socket.sendAction).toHaveBeenCalledWith('tick', {});
      act(() => {
        vi.advanceTimersByTime(3000);
      });
      expect(socket.sendAction.mock.calls.filter(([a]) => a === 'tick')).toHaveLength(2);
      cleanup();
      act(() => {
        vi.advanceTimersByTime(9000);
      });
      expect(socket.sendAction.mock.calls.filter(([a]) => a === 'tick')).toHaveLength(2);
    } finally {
      vi.useRealTimers();
    }
  });

  it('drawing : aucun tick périodique', () => {
    vi.useFakeTimers();
    try {
      show('drawing');
      act(() => {
        vi.advanceTimersByTime(9000);
      });
      expect(socket.sendAction).not.toHaveBeenCalledWith('tick', expect.anything());
    } finally {
      vi.useRealTimers();
    }
  });

  it('transmet au hook le statut serveur de mon slot', () => {
    show('scoring', {
      round: {
        ...base.round,
        scoring_since: 1060,
        submissions: { h: { status: 'scored', score: 40, recognized_rank: null } },
      },
    });
    expect(roundHook).toHaveBeenLastCalledWith(
      expect.objectContaining({ myId: 'h', state: 'scoring', roundIndex: 1, myStatus: 'scored' }),
    );
    cleanup();
    show('lobby', { round: null });
    expect(roundHook).toHaveBeenLastCalledWith(
      expect.objectContaining({ state: 'lobby', roundIndex: null, myStatus: undefined }),
    );
  });

  it('results : galerie', () => {
    show('results', {
      history: [
        {
          subject: base.round.subject,
          ranking: [{ cid: 'h', name: 'Host', score: 55, status: 'scored' }],
        },
      ],
      round: {
        ...base.round,
        submissions: {
          h: {
            status: 'scored',
            score: 55,
            recognized_rank: null,
            thumbnail: 'data:image/jpeg;base64,A',
          },
        },
      },
    });
    expect(screen.getByText('55 %')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /manche suivante/i })).toBeInTheDocument();
  });

  it('results : manche suivante et retour au salon envoient les bonnes actions', () => {
    show('results', {
      history: [
        {
          subject: base.round.subject,
          ranking: [{ cid: 'h', name: 'Host', score: 55, status: 'scored' }],
        },
      ],
      round: {
        ...base.round,
        submissions: {
          h: {
            status: 'scored',
            score: 55,
            recognized_rank: null,
            thumbnail: 'data:image/jpeg;base64,A',
          },
        },
      },
    });
    fireEvent.click(screen.getByRole('button', { name: /manche suivante/i }));
    expect(socket.sendAction).toHaveBeenCalledWith('start_round');

    fireEvent.click(screen.getByRole('button', { name: /retour au salon/i }));
    expect(socket.sendAction).toHaveBeenCalledWith('back_to_lobby');
  });

  it('final : pas de manche suivante', () => {
    show('final', { history: [{ subject: base.round.subject, ranking: [] }] });
    expect(screen.queryByRole('button', { name: /manche suivante/i })).toBeNull();
    expect(screen.getByRole('button', { name: /retour au salon/i })).toBeInTheDocument();
  });
});
