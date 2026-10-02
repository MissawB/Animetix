import { describe, it, expect, vi } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import AkinetixResultScreen from '../AkinetixResultScreen';
import type { AkinetixResult } from '../../../../types';

// jsdom n'a pas WebGL : la scène three.js est remplacée par un témoin.
vi.mock('../ResultScene', () => ({
  default: (props: { image: string | null; seal: string }) => (
    <div data-testid="scene" data-image={props.image ?? ''} data-seal={props.seal} />
  ),
}));

const NARUTO = {
  id: 20,
  title: 'Naruto',
  image: 'https://s4.anilist.co/file/anilistcdn/media/anime/cover/medium/bx20.jpg',
  year: 2002,
  format: 'TV',
  studios: ['Pierrot'],
  mediaType: 'Anime',
  detailPath: '/media/Anime/20/',
};

const renderScreen = (result: AkinetixResult, onPlayAgain = vi.fn()) => {
  render(
    <MemoryRouter>
      <AkinetixResultScreen
        result={result}
        onPlayAgain={onPlayAgain}
        answerLabel={(a) => (a === 'OUI' ? 'Oui' : 'Non')}
      />
    </MemoryRouter>,
  );
  return onPlayAgain;
};

describe("l'écran de fin d'Akinetix", () => {
  it("l'IA a trouvé : le titre, le compte, la fiche, et Rejouer", async () => {
    const onPlayAgain = renderScreen({
      winner: 'ai',
      found: NARUTO,
      target: 'Naruto',
      questions: 7,
      rejected: 1,
      history: [{ q: 'Le personnage principal est un garçon ?', a: 'OUI' }],
    });

    expect(screen.getByText('L’IA a trouvé')).toBeInTheDocument();
    expect(screen.getByRole('heading', { level: 1, name: 'Naruto' })).toBeInTheDocument();
    expect(screen.getByText(/Trouvé en 7 questions\./)).toBeInTheDocument();
    expect(screen.getByText(/1 proposition\(s\) refusée\(s\)/)).toBeInTheDocument();
    expect(screen.getByText('2002 · TV · Pierrot')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Voir la fiche' })).toHaveAttribute(
      'href',
      '/media/Anime/20/',
    );
    expect(await screen.findByTestId('scene')).toHaveAttribute('data-seal', '見');

    fireEvent.click(screen.getByRole('button', { name: 'Rejouer' }));
    expect(onPlayAgain).toHaveBeenCalledTimes(1);
  });

  it('le joueur a gagné : le miroir, sans fiche si l’œuvre est hors catalogue', async () => {
    renderScreen({
      winner: 'player',
      found: null,
      target: 'Une œuvre inconnue',
      questions: 20,
      rejected: 3,
      history: [],
    });

    expect(screen.getByText('Tu as battu l’IA')).toBeInTheDocument();
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent(
      'L’IA donne sa langue au chat.',
    );
    expect(screen.getByText('Tu pensais à Une œuvre inconnue.')).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'Voir la fiche' })).not.toBeInTheDocument();
    expect(await screen.findByTestId('scene')).toHaveAttribute('data-seal', '勝');
  });

  it('le chemin des réponses reprend les libellés de la partie', () => {
    renderScreen({
      winner: 'ai',
      found: NARUTO,
      target: 'Naruto',
      questions: 1,
      rejected: 0,
      history: [{ q: 'Le personnage principal est un garçon ?', a: 'OUI' }],
    });
    expect(screen.getByText('Le chemin des réponses')).toBeInTheDocument();
    expect(screen.getByText('Oui')).toBeInTheDocument();
  });
});
