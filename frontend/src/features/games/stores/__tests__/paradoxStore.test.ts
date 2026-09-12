import { describe, it, expect, vi, beforeEach } from 'vitest';
import type { ParadoxState } from '../../../../types';
import { paradoxService } from '../../services/paradoxService';
import { useParadoxStore } from '../paradoxStore';

vi.mock('../../services/paradoxService', () => ({
  paradoxService: {
    getState: vi.fn(),
    start: vi.fn(),
    submit: vi.fn(),
  },
}));

const mockedService = vi.mocked(paradoxService);

const makeState = (overrides: Partial<ParadoxState> = {}): ParadoxState => ({
  gameOver: false,
  isDaily: false,
  mediaType: 'Anime',
  scenario: 'Un scénario.',
  items: [
    { id: 1, title: 'A', image: 'a.jpg' },
    { id: 2, title: 'B', image: 'b.jpg' },
  ],
  ...overrides,
});

describe('useParadoxStore', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    useParadoxStore.setState({ gameState: null, isLoading: true, error: null, errorKind: null });
  });

  it('initializes with null state and loading true', () => {
    const state = useParadoxStore.getState();
    expect(state.gameState).toBeNull();
    expect(state.isLoading).toBe(true);
    expect(state.error).toBeNull();
  });

  it('loadGame resumes a game in progress without starting a new one', async () => {
    const game = makeState();
    mockedService.getState.mockResolvedValue(game);

    await useParadoxStore.getState().loadGame();

    const state = useParadoxStore.getState();
    expect(state.gameState).toEqual(game);
    expect(state.isLoading).toBe(false);
    expect(mockedService.start).not.toHaveBeenCalled();
  });

  it('loadGame starts a fresh game when the stored one is already over', async () => {
    // Le backend renvoie 200 sur /state/ même quand la partie est finie :
    // sans ce branchement, « Rejouer » resservait éternellement la grille close.
    mockedService.getState.mockResolvedValue(makeState({ gameOver: true, isCorrect: true }));
    const fresh = makeState({ items: [{ id: 9, title: 'Z', image: 'z.jpg' }] });
    mockedService.start.mockResolvedValue(fresh);

    await useParadoxStore.getState().loadGame();

    expect(mockedService.start).toHaveBeenCalledTimes(1);
    expect(useParadoxStore.getState().gameState).toEqual(fresh);
    expect(useParadoxStore.getState().error).toBeNull();
  });

  it('loadGame falls back to start when getState rejects', async () => {
    mockedService.getState.mockRejectedValue(new Error('no game'));
    const fresh = makeState({ items: [{ id: 9, title: 'Z', image: 'z.jpg' }] });
    mockedService.start.mockResolvedValue(fresh);

    await useParadoxStore.getState().loadGame();

    expect(mockedService.start).toHaveBeenCalledTimes(1);
    expect(useParadoxStore.getState().gameState).toEqual(fresh);
    expect(useParadoxStore.getState().error).toBeNull();
  });

  it('loadGame sets error when both getState and fallback reject', async () => {
    mockedService.getState.mockRejectedValue(new Error('a'));
    mockedService.start.mockRejectedValue(new Error('start failed'));

    await useParadoxStore.getState().loadGame();

    const state = useParadoxStore.getState();
    expect(state.gameState).toBeNull();
    expect(state.isLoading).toBe(false);
    expect(state.error).toBe('start failed');
    expect(state.errorKind).toBe('generic');
  });

  it('loadGame classifies a 401/403 on start as an auth error', async () => {
    mockedService.getState.mockRejectedValue(new Error('no game'));
    mockedService.start.mockRejectedValue(Object.assign(new Error('forbidden'), { status: 403 }));

    await useParadoxStore.getState().loadGame();

    expect(useParadoxStore.getState().errorKind).toBe('auth');
  });

  it('submitGuess sends intruder_id and updates gameState', async () => {
    const next = makeState({ gameOver: true, isCorrect: false, answer: 'B' });
    mockedService.submit.mockResolvedValue(next);

    await useParadoxStore.getState().submitGuess(2);

    expect(mockedService.submit).toHaveBeenCalledWith({ intruder_id: 2 });
    expect(useParadoxStore.getState().gameState).toEqual(next);
    expect(useParadoxStore.getState().isLoading).toBe(false);
  });

  it('submitGuess sets error on failure', async () => {
    mockedService.submit.mockRejectedValue(new Error('guess boom'));

    await useParadoxStore.getState().submitGuess(1);

    expect(useParadoxStore.getState().error).toBe('guess boom');
    expect(useParadoxStore.getState().isLoading).toBe(false);
  });
});
