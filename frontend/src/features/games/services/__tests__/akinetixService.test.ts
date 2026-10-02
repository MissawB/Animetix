import { describe, it, expect, vi, beforeEach } from 'vitest';
import { apiClient } from '../../../../utils/apiClient';
import { akinetixService } from '../akinetixService';

vi.mock('../../../../utils/apiClient', () => ({ apiClient: vi.fn() }));
const mocked = vi.mocked(apiClient);

describe('akinetixService', () => {
  beforeEach(() => vi.clearAllMocks());

  it('getState reads the state endpoint and normalizes the response', async () => {
    mocked.mockResolvedValue({
      current_question: 'Est-ce une Romance ?',
      game_over: false,
      ai_guess: null,
      history: [{ q: 'x', a: 'OUI' }],
    });
    const result = await akinetixService.getState();
    expect(mocked).toHaveBeenCalledWith('/api/v1/game/akinetix/state/');
    expect(result.currentQuestion).toBe('Est-ce une Romance ?');
    expect(result.gameOver).toBe(false);
    expect(result.history).toEqual([{ q: 'x', a: 'OUI' }]);
  });

  it('startGame POSTs to start', async () => {
    mocked.mockResolvedValue({});
    await akinetixService.startGame();
    expect(mocked).toHaveBeenCalledWith('/api/v1/game/akinetix/start/', {
      method: 'POST',
      body: JSON.stringify({}),
    });
  });

  it('startGame forwards the chosen media_type', async () => {
    mocked.mockResolvedValue({});
    await akinetixService.startGame('Manga');
    expect(mocked).toHaveBeenCalledWith('/api/v1/game/akinetix/start/', {
      method: 'POST',
      body: JSON.stringify({ media_type: 'Manga' }),
    });
  });

  it('submitAnswer POSTs the answer', async () => {
    mocked.mockResolvedValue({});
    await akinetixService.submitAnswer('Naruto');
    expect(mocked).toHaveBeenCalledWith('/api/v1/game/akinetix/answer/', {
      method: 'POST',
      body: JSON.stringify({ answer: 'Naruto' }),
    });
  });

  it('submitConfirmation POSTs correctness and target, and gives up', async () => {
    // `give_up` distingue « je revendique ma victoire » de « ce n'est pas ça,
    // continue » : sans lui le backend relancerait le questionnement.
    mocked.mockResolvedValue(undefined);
    await akinetixService.submitConfirmation(true, 'Naruto');
    expect(mocked).toHaveBeenCalledWith('/api/v1/game/akinetix/confirm/', {
      method: 'POST',
      body: JSON.stringify({ correct: true, actual_target: 'Naruto', give_up: true }),
    });
  });

  it('submitConfirmation rend la fiche du résultat, en camelCase', async () => {
    mocked.mockResolvedValue({
      status: 'confirmed',
      was_won: true,
      user_won: false,
      found: {
        id: 20,
        title: 'Naruto',
        image: 'https://i/n.jpg',
        year: 2002,
        format: 'TV',
        studios: ['Pierrot'],
        media_type: 'Anime',
        detail_path: '/media/Anime/20/',
      },
      target: 'Naruto',
      questions: 7,
      rejected: 1,
    });
    const result = await akinetixService.submitConfirmation(true);
    expect(result).toEqual({
      winner: 'ai',
      found: {
        id: 20,
        title: 'Naruto',
        image: 'https://i/n.jpg',
        year: 2002,
        format: 'TV',
        studios: ['Pierrot'],
        mediaType: 'Anime',
        detailPath: '/media/Anime/20/',
      },
      target: 'Naruto',
      questions: 7,
      rejected: 1,
    });
  });

  it('rejectGuess normalises the resumed state', async () => {
    mocked.mockResolvedValue({
      status: 'resumed',
      current_question: 'Une autre question ?',
      game_over: false,
      ai_guess: null,
      confidence: 0.4,
      rejected_guesses: ['Naruto'],
      guesses_left: 2,
    });
    const state = await akinetixService.rejectGuess();
    expect(mocked).toHaveBeenCalledWith('/api/v1/game/akinetix/confirm/', {
      method: 'POST',
      body: JSON.stringify({ correct: false }),
    });
    expect(state).not.toBeNull();
    expect(state?.currentQuestion).toBe('Une autre question ?');
    expect(state?.gameOver).toBe(false);
    expect(state?.rejectedGuesses).toEqual(['Naruto']);
    expect(state?.guessesLeft).toBe(2);
  });

  it('rejectGuess returns null when the engine did not resume', async () => {
    // Reponse terminale : le moteur a epuise ses propositions, c'est au joueur
    // de nommer sa cible. Rendre un etat ici relancerait une partie fantome.
    mocked.mockResolvedValue({ status: 'confirmed', was_won: false });
    expect(await akinetixService.rejectGuess()).toBeNull();
  });
});
