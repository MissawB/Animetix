import '@testing-library/jest-dom';
import React from 'react';
import { render, screen, fireEvent } from '@testing-library/react';
import { describe, it, expect, vi } from 'vitest';
import { SketchixResults } from '../SketchixResults';
import type { SketchixRound } from '../sketchixTypes';

const round: SketchixRound = {
  index: 1,
  started_at: 0,
  ends_at: 60,
  scoring_since: 60,
  voting_until: null,
  subject: { kind: 'character', title: 'Chara', image: 'ref.png', external_id: '1' },
  submissions: {
    a: { status: 'scored', score: 82, recognized_rank: 3, thumbnail: 'data:image/jpeg;base64,A' },
    b: {
      status: 'guest',
      score: null,
      recognized_rank: null,
      thumbnail: 'data:image/jpeg;base64,B',
    },
    c: { status: 'failed', score: null, recognized_rank: null, thumbnail: null },
  },
};
const players = [
  { id: 'a', name: 'Ann', total_score: 82, is_host: true, is_guest: false },
  { id: 'b', name: 'Bob', total_score: 0, is_host: false, is_guest: true },
  { id: 'c', name: 'Cid', total_score: 0, is_host: false, is_guest: false },
];
const history = [
  {
    subject: round.subject,
    ranking: [
      { cid: 'a', name: 'Ann', score: 82, status: 'scored' as const },
      { cid: 'b', name: 'Bob', score: null, status: 'guest' as const },
      { cid: 'c', name: 'Cid', score: null, status: 'failed' as const },
    ],
  },
];

describe('SketchixResults', () => {
  it('affiche la galerie avec note, badge de reconnaissance, invité et échec', () => {
    render(
      <SketchixResults
        state="results"
        mode="ai"
        round={round}
        players={players}
        history={history}
        isHost
        onNext={vi.fn()}
        onLobby={vi.fn()}
      />,
    );
    expect(screen.getByText('82 %')).toBeInTheDocument();
    expect(screen.getByText(/rang 3/i)).toBeInTheDocument();
    expect(screen.getByText(/invité/i)).toBeInTheDocument();
    expect(screen.getByText(/non noté/i)).toBeInTheDocument();
    expect(screen.getAllByRole('img', { name: /dessin de/i })).toHaveLength(2);
  });

  it('une vignette qui n’est pas une data-URL image n’est pas rendue en <img>', () => {
    const tainted: SketchixRound = {
      ...round,
      submissions: {
        ...round.submissions,
        a: { ...round.submissions.a, thumbnail: 'https://evil.example/track.jpg' },
      },
    };
    render(
      <SketchixResults
        state="results"
        mode="ai"
        round={tainted}
        players={players}
        history={history}
        isHost={false}
        onNext={vi.fn()}
        onLobby={vi.fn()}
      />,
    );
    expect(screen.getAllByRole('img', { name: /dessin de/i })).toHaveLength(1); // Bob seul
    expect(screen.queryByRole('img', { name: /dessin de Ann/i })).toBeNull();
    expect(screen.getAllByText(/pas de dessin/i)).toHaveLength(2); // Ann et Cid
    expect(document.querySelector('img[src^="https://"]')).toBeNull();
  });

  it('l’hôte voit « manche suivante » en results et « retour au salon » en final', () => {
    const onNext = vi.fn();
    const onLobby = vi.fn();
    const { rerender } = render(
      <SketchixResults
        state="results"
        mode="ai"
        round={round}
        players={players}
        history={history}
        isHost
        onNext={onNext}
        onLobby={onLobby}
      />,
    );
    fireEvent.click(screen.getByRole('button', { name: /manche suivante/i }));
    expect(onNext).toHaveBeenCalled();
    rerender(
      <SketchixResults
        state="final"
        mode="ai"
        round={round}
        players={players}
        history={history}
        isHost
        onNext={onNext}
        onLobby={onLobby}
      />,
    );
    expect(screen.queryByRole('button', { name: /manche suivante/i })).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: /retour au salon/i }));
    expect(onLobby).toHaveBeenCalled();
  });

  it('un non-hôte ne voit aucun bouton', () => {
    render(
      <SketchixResults
        state="results"
        mode="ai"
        round={round}
        players={players}
        history={history}
        isHost={false}
        onNext={vi.fn()}
        onLobby={vi.fn()}
      />,
    );
    expect(screen.queryByRole('button')).toBeNull();
  });

  it('en mode gratuit, chaque tuile compte ses votes et aucun badge de rang n’apparaît', () => {
    const voted: SketchixRound = {
      ...round,
      submissions: {
        a: { status: 'guest', score: 2, recognized_rank: 3, thumbnail: 'data:image/jpeg;base64,A' },
        b: {
          status: 'guest',
          score: 0,
          recognized_rank: null,
          thumbnail: 'data:image/jpeg;base64,B',
        },
      },
    };
    render(
      <SketchixResults
        state="results"
        mode="free"
        round={voted}
        players={players.slice(0, 2)}
        history={[
          {
            subject: round.subject,
            ranking: [
              { cid: 'a', name: 'Ann', score: 2, status: 'guest' },
              { cid: 'b', name: 'Bob', score: 0, status: 'guest' },
            ],
          },
        ]}
        isHost={false}
        onNext={vi.fn()}
        onLobby={vi.fn()}
      />,
    );
    expect(screen.getByText('2 vote(s)')).toBeInTheDocument();
    expect(screen.getByText('0 vote(s)')).toBeInTheDocument();
    expect(screen.queryByText(/%/)).toBeNull();
    expect(screen.queryByText(/rang/i)).toBeNull();
    expect(screen.queryByText(/invité/i)).toBeNull();
  });

  it('en hardcore, l’original est révélé à côté de l’image filtrée avec les filtres nommés', () => {
    const hardcore: SketchixRound = {
      ...round,
      subject: {
        ...round.subject,
        image: 'filtered.jpg',
        original_image: 'original.jpg',
        filters: ['pixelate', 'invert'],
      },
    };
    render(
      <SketchixResults
        state="results"
        mode="ai"
        round={hardcore}
        players={players}
        history={history}
        isHost={false}
        onNext={vi.fn()}
        onLobby={vi.fn()}
      />,
    );
    const original = screen.getByRole('img', { name: "Image d'origine" });
    expect(original).toHaveAttribute('src', 'original.jpg');
    expect(screen.getByRole('img', { name: /image filtrée/i })).toHaveAttribute(
      'src',
      'filtered.jpg',
    );
    expect(screen.getByText('Pixelisé + Négatif')).toBeInTheDocument();
  });

  it('sans original, aucun panneau de révélation', () => {
    render(
      <SketchixResults
        state="results"
        mode="ai"
        round={round}
        players={players}
        history={history}
        isHost={false}
        onNext={vi.fn()}
        onLobby={vi.fn()}
      />,
    );
    expect(screen.queryByRole('img', { name: "Image d'origine" })).toBeNull();
  });
});
