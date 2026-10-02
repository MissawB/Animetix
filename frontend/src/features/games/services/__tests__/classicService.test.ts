import { describe, it, expect, vi, beforeEach } from 'vitest';
import type { ClassicGameState } from '../../../../types';
import { apiClient } from '../../../../utils/apiClient';
import { classicGameService } from '../classicService';

vi.mock('../../../../utils/apiClient', () => ({ apiClient: vi.fn() }));

const mocked = vi.mocked(apiClient);

const makeState = (): ClassicGameState => ({}) as ClassicGameState;

describe('classicGameService', () => {
  beforeEach(() => vi.clearAllMocks());

  it('getState calls the state endpoint and returns the value', async () => {
    const state = makeState();
    mocked.mockResolvedValue(state);

    const result = await classicGameService.getState();

    expect(mocked).toHaveBeenCalledWith('/api/v1/game/classic/state/', { skipToast: true });
    expect(result).toBe(state);
  });

  it('start posts default media type and difficulty', async () => {
    const state = makeState();
    mocked.mockResolvedValue(state);

    const result = await classicGameService.start();

    expect(mocked).toHaveBeenCalledWith('/api/v1/game/classic/start/', {
      method: 'POST',
      body: JSON.stringify({ media_type: 'Anime', difficulty: 'Normal' }),
    });
    expect(result).toBe(state);
  });

  it('start posts provided media type and difficulty', async () => {
    mocked.mockResolvedValue(makeState());

    await classicGameService.start('Manga', 'Hard');

    expect(mocked).toHaveBeenCalledWith('/api/v1/game/classic/start/', {
      method: 'POST',
      body: JSON.stringify({ media_type: 'Manga', difficulty: 'Hard' }),
    });
  });

  it('submit posts the guess', async () => {
    const state = makeState();
    mocked.mockResolvedValue(state);

    const result = await classicGameService.submit({ guess: 'Naruto' });

    expect(mocked).toHaveBeenCalledWith('/api/v1/game/classic/guess/', {
      method: 'POST',
      body: JSON.stringify({ guess: 'Naruto' }),
    });
    expect(result).toBe(state);
  });

  it('getTitles rend les œuvres avec titre anglais et vignette', async () => {
    const items = [
      { title: 'Shingeki no Kyojin', title_english: 'Attack on Titan', image: 'a.jpg' },
    ];
    mocked.mockResolvedValue({ titles: ['Shingeki no Kyojin'], items });

    const result = await classicGameService.getTitles();

    expect(mocked).toHaveBeenCalledWith('/api/v1/game/classic/titles/', { skipToast: true });
    expect(result).toEqual(items);
  });

  it('getTitles se replie sur la liste de titres d’un serveur plus ancien', async () => {
    mocked.mockResolvedValue({ titles: ['Naruto', 'Bleach'] });
    expect(await classicGameService.getTitles()).toEqual([
      { title: 'Naruto', title_english: null, image: null },
      { title: 'Bleach', title_english: null, image: null },
    ]);
  });

  it('giveUp clôt la partie côté serveur', async () => {
    const state = { gameOver: true, gave_up: true, secret_title: 'Naruto', guesses: [] };
    mocked.mockResolvedValue(state);
    expect(await classicGameService.giveUp()).toBe(state);
    expect(mocked).toHaveBeenCalledWith('/api/v1/game/classic/give-up/', { method: 'POST' });
  });

  it('getTitles returns an empty array when none are provided', async () => {
    mocked.mockResolvedValue({});

    expect(await classicGameService.getTitles()).toEqual([]);
  });

  it('reveal posts the hint type', async () => {
    const payload = { revealed_hints: ['origin'], hints: {} };
    mocked.mockResolvedValue(payload);

    const result = await classicGameService.reveal('origin');

    expect(mocked).toHaveBeenCalledWith('/api/v1/game/classic/reveal/', {
      method: 'POST',
      body: JSON.stringify({ hint_type: 'origin' }),
    });
    expect(result).toBe(payload);
  });
});
