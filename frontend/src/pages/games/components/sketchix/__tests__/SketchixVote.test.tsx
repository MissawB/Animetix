import '@testing-library/jest-dom';
import React from 'react';
import { render, screen, fireEvent } from '@testing-library/react';
import { describe, it, expect, vi } from 'vitest';
import { SketchixVote } from '../SketchixVote';
import type { SketchixPlayer, SketchixRound } from '../sketchixTypes';

const round: SketchixRound = {
  index: 1,
  started_at: 0,
  ends_at: 60,
  scoring_since: 60,
  voting_until: 100,
  subject: { kind: 'poster', title: 'Affiche', image: 'ref.png', external_id: '1' },
  submissions: {
    a: {
      status: 'guest',
      score: null,
      recognized_rank: null,
      thumbnail: 'data:image/jpeg;base64,A',
    },
    b: {
      status: 'guest',
      score: null,
      recognized_rank: null,
      thumbnail: 'data:image/jpeg;base64,B',
    },
    c: { status: 'failed', score: null, recognized_rank: null, thumbnail: null },
  },
  votes: {},
};
const players: SketchixPlayer[] = [
  { id: 'a', name: 'Ann', total_score: 0, is_host: true, is_guest: false },
  { id: 'b', name: 'Bob', total_score: 0, is_host: false, is_guest: true },
  { id: 'c', name: 'Cid', total_score: 0, is_host: false, is_guest: false },
];

function show(over: Partial<React.ComponentProps<typeof SketchixVote>> = {}) {
  const onVote = vi.fn();
  render(
    <SketchixVote
      round={round}
      players={players}
      myId="a"
      myVote={null}
      serverNow={70}
      onVote={onVote}
      {...over}
    />,
  );
  return onVote;
}

describe('SketchixVote', () => {
  it('titre, chrono et une vignette par joueur', () => {
    show();
    expect(screen.getByText(/vote pour le meilleur dessin/i)).toBeInTheDocument();
    expect(screen.getByRole('timer')).toBeInTheDocument();
    expect(screen.getAllByRole('img', { name: /dessin de/i })).toHaveLength(2);
    expect(screen.getByText(/pas de dessin/i)).toBeInTheDocument();
  });

  it('un clic sur le dessin d’un autre vote pour lui', () => {
    const onVote = show();
    fireEvent.click(screen.getByRole('button', { name: /dessin de Bob/i }));
    expect(onVote).toHaveBeenCalledWith('b');
  });

  it('mon propre dessin n’est pas cliquable', () => {
    const onVote = show();
    const mine = screen.getByRole('button', { name: /dessin de Ann/i });
    expect(mine).toBeDisabled();
    expect(mine).toHaveAttribute('aria-disabled', 'true');
    fireEvent.click(mine);
    expect(onVote).not.toHaveBeenCalled();
  });

  it('un joueur sans dessin n’a pas de tuile cliquable', () => {
    const onVote = show();
    expect(screen.queryByRole('button', { name: /dessin de Cid/i })).toBeNull();
    fireEvent.click(screen.getByText(/pas de dessin/i));
    expect(onVote).not.toHaveBeenCalled();
  });

  it('une fois voté, tout est désactivé et le vote est marqué', () => {
    const onVote = show({ myVote: 'b' });
    screen.getAllByRole('button').forEach((b) => expect(b).toBeDisabled());
    expect(screen.getByText(/ton vote/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /dessin de Bob/i }));
    expect(onVote).not.toHaveBeenCalled();
  });

  it('le compteur somme les votes reçus sur le nombre de joueurs', () => {
    show({ round: { ...round, votes: { b: 1 } } });
    expect(screen.getByText('1/3 ont voté')).toBeInTheDocument();
  });

  it('sans votes, le compteur part de zéro', () => {
    show({ round: { ...round, votes: undefined } });
    expect(screen.getByText('0/3 ont voté')).toBeInTheDocument();
  });

  it('une vignette qui n’est pas une data-URL image devient « pas de dessin »', () => {
    show({
      round: {
        ...round,
        submissions: {
          ...round.submissions,
          b: { ...round.submissions.b, thumbnail: 'https://evil.example/x.jpg' },
        },
      },
    });
    expect(screen.queryByRole('button', { name: /dessin de Bob/i })).toBeNull();
    expect(document.querySelector('img[src^="https://"]')).toBeNull();
  });
});
