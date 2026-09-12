import { describe, it, expect, vi, beforeEach } from 'vitest';
import { apiClient } from '../../../../utils/apiClient';
import { paradoxService } from '../paradoxService';

vi.mock('../../../../utils/apiClient', () => ({ apiClient: vi.fn() }));

const mocked = vi.mocked(apiClient);

// Forme exacte renvoyée par `ParadoxGameStateView` / `ParadoxGameGuessView`
// (backend/api/animetix/api/games/paradox.py) : snake_case, jamais camelCase.
const rawState = {
  media_type: 'Manga',
  scenario: 'Deux de ces œuvres partagent une chronologie.',
  items: [
    { id: 1, title: 'A', image: 'a.jpg' },
    { id: 2, title: 'B', image: 'b.jpg' },
  ],
  game_over: false,
  is_daily: true,
};

describe('paradoxService', () => {
  beforeEach(() => vi.clearAllMocks());

  it('getState calls the state endpoint and normalizes snake_case to the ParadoxState shape', async () => {
    mocked.mockResolvedValue(rawState);

    const result = await paradoxService.getState();

    expect(mocked).toHaveBeenCalledWith('/api/v1/game/paradox/state/', { skipToast: true });
    expect(result).toEqual({
      gameOver: false,
      isDaily: true,
      mediaType: 'Manga',
      scenario: 'Deux de ces œuvres partagent une chronologie.',
      items: rawState.items,
      isCorrect: undefined,
      answer: undefined,
      reasoning: undefined,
    });
  });

  it('start posts to the start endpoint without a toast and normalizes the reply', async () => {
    mocked.mockResolvedValue({ ...rawState, status: 'started' });

    const result = await paradoxService.start();

    expect(mocked).toHaveBeenCalledWith('/api/v1/game/paradox/start/', {
      method: 'POST',
      skipToast: true,
    });
    expect(result.gameOver).toBe(false);
    expect(result.items).toHaveLength(2);
  });

  it('submit posts the intruder id to the move endpoint and surfaces the verdict', async () => {
    mocked.mockResolvedValue({
      ...rawState,
      game_over: true,
      is_correct: false,
      answer: 'B',
      reasoning: 'B est un manga, les deux autres sont des anime.',
    });

    const result = await paradoxService.submit({ intruder_id: 7 });

    expect(mocked).toHaveBeenCalledWith('/api/v1/game/paradox/move/', {
      method: 'POST',
      body: JSON.stringify({ intruder_id: 7 }),
    });
    expect(result.gameOver).toBe(true);
    expect(result.isCorrect).toBe(false);
    expect(result.answer).toBe('B');
    expect(result.reasoning).toBe('B est un manga, les deux autres sont des anime.');
  });

  it('never yields undefined items even when the server body is empty', async () => {
    mocked.mockResolvedValue({});

    const result = await paradoxService.getState();

    expect(result.items).toEqual([]);
    expect(result.gameOver).toBe(false);
  });
});
