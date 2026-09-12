import '@testing-library/jest-dom';
import React from 'react';
import { render, screen, fireEvent, act, cleanup, waitFor } from '@testing-library/react';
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
const navigate = vi.fn();
vi.mock('react-router-dom', async (importOriginal) => ({
  ...(await importOriginal<typeof import('react-router-dom')>()),
  useNavigate: () => navigate,
}));
const roundHook = vi.fn((_args: unknown) => ({
  locked: false,
  submitting: false,
  onTimerExpire: vi.fn(),
}));
vi.mock('../hooks/useSketchixRound', () => ({
  useSketchixRound: (args: unknown) => roundHook(args),
}));
let authed = true;
vi.mock('../../../store/authStore', () => ({
  useAuthStore: (sel: (s: { isAuthenticated: boolean }) => unknown) =>
    sel({ isAuthenticated: authed }),
}));
// Le jeton Firebase que la Room envoie au salon (`claim`) pour lier son cid
// à son compte : l'app n'a pas de session Django, le WebSocket ne connaît
// l'utilisateur que par ce jeton.
const getIdToken = vi.fn(() => Promise.resolve('firebase-token'));
vi.mock('../../../utils/firebase', () => ({
  auth: {
    get currentUser() {
      return authed ? { getIdToken } : null;
    },
  },
}));
vi.mock('../../../features/games/services/sketchixService', () => ({
  sketchixService: {
    config: () =>
      Promise.resolve({
        styles: ['character', 'manga', 'poster'],
        ai_styles: ['character'],
        modes: ['ai', 'free'],
      }),
  },
}));
vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(null);

import SketchixRoom from '../SketchixRoom';

const base = {
  my_id: 'h',
  players: [{ id: 'h', name: 'Host', total_score: 0, is_host: true, is_guest: false }],
  settings: {
    difficulty: 'Normal',
    round_seconds: 60,
    rounds: 3,
    mode: 'ai',
    style: 'character',
    hardcore: false,
  },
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

function show(
  state: string,
  extra: Record<string, unknown> = {},
  locationState?: Record<string, unknown>,
) {
  socket.gameState = { ...base, state, ...extra };
  // Un nouvel élément à chaque rendu : React saute le rendu d'un élément
  // strictement identique (même référence), et le hook `useSocket` mocké
  // ne serait pas relu.
  const tree = () => (
    <MemoryRouter initialEntries={[{ pathname: '/sketchix/room/ABCDE/', state: locationState }]}>
      <Routes>
        <Route path="/sketchix/room/:roomCode/" element={<SketchixRoom />} />
      </Routes>
    </MemoryRouter>
  );
  const { rerender } = render(tree());
  return () => rerender(tree());
}

const entrySettings = { mode: 'free', style: 'poster', hardcore: true };

describe('SketchixRoom', () => {
  beforeEach(() => {
    socket.sendAction.mockReset();
    roundHook.mockClear();
    navigate.mockReset();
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
      mode: 'ai',
      style: 'character',
      hardcore: false,
    });
  });

  it('lobby : l’hôte envoie les réglages de la page d’avant-partie une seule fois', () => {
    const rerender = show('lobby', { round: null }, { settings: entrySettings });
    const calls = () => socket.sendAction.mock.calls.filter(([a]) => a === 'set_settings');
    expect(calls()).toHaveLength(1);
    expect(calls()[0][1]).toEqual({ ...base.settings, ...entrySettings });
    rerender();
    socket.gameState = { ...socket.gameState, settings: { ...base.settings, ...entrySettings } };
    rerender();
    expect(calls()).toHaveLength(1);
  });

  it('lobby : après l’envoi, l’état de navigation est effacé (un F5 ne renvoie rien)', () => {
    show('lobby', { round: null }, { settings: entrySettings });
    expect(navigate).toHaveBeenCalledTimes(1);
    expect(navigate).toHaveBeenCalledWith('/sketchix/room/ABCDE/', { replace: true, state: null });
  });

  it('lobby : sans réglages dans la navigation, rien ne part et rien ne navigue', () => {
    show('lobby', { round: null });
    expect(socket.sendAction).not.toHaveBeenCalledWith('set_settings', expect.anything());
    expect(navigate).not.toHaveBeenCalled();
  });

  it('lobby : un non-hôte n’envoie jamais les réglages de la navigation', () => {
    show(
      'lobby',
      {
        round: null,
        players: [{ id: 'h', name: 'Host', total_score: 0, is_host: false, is_guest: false }],
      },
      { settings: entrySettings },
    );
    expect(socket.sendAction).not.toHaveBeenCalledWith('set_settings', expect.anything());
    expect(navigate).not.toHaveBeenCalled();
  });

  it('lobby : « IA » est grisé quand le style du salon n’est pas calibré', async () => {
    show('lobby', { round: null, settings: { ...base.settings, style: 'poster', mode: 'free' } });
    expect(screen.getByRole('button', { name: 'IA' })).toBeDisabled();
    await act(async () => {});
    expect(screen.getByRole('button', { name: 'IA' })).toBeDisabled();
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

  it('drawing : l’indice du sujet est affiché sous la référence', () => {
    show('drawing', {
      round: { ...base.round, subject: { ...base.round.subject, caption: 'Un chat qui dort' } },
    });
    expect(screen.getByText(/un chat qui dort/i)).toBeInTheDocument();
  });

  it('drawing : sans caption, aucun indice', () => {
    show('drawing');
    expect(screen.queryByText(/indice/i)).toBeNull();
  });

  it('drawing hardcore : un bandeau prévient que l’image est déformée', () => {
    show('drawing', { settings: { ...base.settings, hardcore: true } });
    expect(screen.getByText(/hardcore : l.image est déformée/i)).toBeInTheDocument();
  });

  it('drawing sans hardcore : pas de bandeau', () => {
    show('drawing');
    expect(screen.queryByText(/hardcore : l.image est déformée/i)).toBeNull();
  });

  const votingRound = {
    ...base.round,
    voting_until: 2000,
    submissions: {
      h: {
        status: 'guest',
        score: null,
        recognized_rank: null,
        thumbnail: 'data:image/jpeg;base64,H',
      },
      g: {
        status: 'guest',
        score: null,
        recognized_rank: null,
        thumbnail: 'data:image/jpeg;base64,G',
      },
    },
    votes: {},
  };
  const votingPlayers = [
    ...base.players,
    { id: 'g', name: 'Gus', total_score: 0, is_host: false, is_guest: true },
  ];

  it('voting : la galerie de vote remplace le canvas', () => {
    show('voting', { round: votingRound, players: votingPlayers, my_vote: null });
    expect(screen.getByText(/vote pour le meilleur dessin/i)).toBeInTheDocument();
    expect(screen.getByRole('timer')).toBeInTheDocument();
    expect(screen.queryByRole('img', { name: /zone de dessin/i })).toBeNull();
  });

  it('voting : un clic sur le dessin d’un autre envoie le vote', () => {
    show('voting', { round: votingRound, players: votingPlayers, my_vote: null });
    fireEvent.click(screen.getByRole('button', { name: /dessin de Gus/i }));
    expect(socket.sendAction).toHaveBeenCalledWith('vote', { cid: 'g' });
  });

  it('voting : mon vote déjà posé désactive la galerie', () => {
    show('voting', { round: votingRound, players: votingPlayers, my_vote: 'g' });
    expect(screen.getByRole('button', { name: /dessin de Gus/i })).toBeDisabled();
    expect(screen.getByText(/ton vote/i)).toBeInTheDocument();
  });

  it('scoring : le canvas reste visible et un état d’attente s’affiche', () => {
    show('scoring', { round: { ...base.round, scoring_since: 1060 } });
    expect(screen.getByText(/l’ia regarde/i)).toBeInTheDocument();
    expect(screen.getByRole('img', { name: /zone de dessin/i })).toBeInTheDocument();
  });

  it('scoring en gratuit : pas d’IA, on attend les dessins', () => {
    show('scoring', {
      settings: { ...base.settings, mode: 'free' },
      round: { ...base.round, scoring_since: 1060 },
    });
    expect(screen.getByText(/les dessins arrivent/i)).toBeInTheDocument();
    expect(screen.queryByText(/l’ia regarde/i)).toBeNull();
  });

  it('voting : un tick part toutes les 3 s (filet si le consumer armé est parti)', () => {
    vi.useFakeTimers();
    try {
      show('voting', { round: votingRound, players: votingPlayers, my_vote: null });
      expect(socket.sendAction).not.toHaveBeenCalledWith('tick', expect.anything());
      act(() => {
        vi.advanceTimersByTime(3000);
      });
      expect(socket.sendAction).toHaveBeenCalledWith('tick', {});
      act(() => {
        vi.advanceTimersByTime(3000);
      });
      expect(socket.sendAction.mock.calls.filter(([a]) => a === 'tick')).toHaveLength(2);
    } finally {
      vi.useRealTimers();
    }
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

  it('results en gratuit : le score est un nombre de votes', () => {
    show('results', {
      settings: { ...base.settings, mode: 'free' },
      history: [
        {
          subject: base.round.subject,
          ranking: [{ cid: 'h', name: 'Host', score: 3, status: 'guest' }],
        },
      ],
      round: {
        ...base.round,
        submissions: {
          h: {
            status: 'guest',
            score: 3,
            recognized_rank: null,
            thumbnail: 'data:image/jpeg;base64,A',
          },
        },
      },
    });
    expect(screen.getByText('3 vote(s)')).toBeInTheDocument();
    expect(screen.queryByText(/%/)).toBeNull();
  });

  it('final : pas de manche suivante', () => {
    show('final', { history: [{ subject: base.round.subject, ranking: [] }] });
    expect(screen.queryByRole('button', { name: /manche suivante/i })).toBeNull();
    expect(screen.getByRole('button', { name: /retour au salon/i })).toBeInTheDocument();
  });

  it('connecté : envoie `claim` avec le jeton Firebase dès la connexion, et à chaque reconnexion', async () => {
    authed = true;
    const rerender = show('lobby', { round: null });
    await waitFor(() =>
      expect(socket.sendAction).toHaveBeenCalledWith('claim', { token: 'firebase-token' }),
    );
    expect(getIdToken).toHaveBeenCalled();
    // Reconnexion : `connected` repasse par false puis true → nouveau claim.
    socket.connected = false;
    rerender();
    socket.connected = true;
    rerender();
    await waitFor(() =>
      expect(socket.sendAction.mock.calls.filter(([a]) => a === 'claim')).toHaveLength(2),
    );
  });

  it('invité : aucun `claim` ne part', async () => {
    authed = false;
    show('lobby', { round: null });
    await act(async () => {
      await Promise.resolve();
    });
    expect(socket.sendAction.mock.calls.some(([a]) => a === 'claim')).toBe(false);
    authed = true;
  });
});
