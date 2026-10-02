import { describe, it, expect, vi, beforeEach } from 'vitest';
import type { AkinetixState } from '../../../../types';
import { akinetixService } from '../../services/akinetixService';
import { useAkinetixStore } from '../akinetixStore';

vi.mock('../../services/akinetixService', () => ({
  akinetixService: {
    getState: vi.fn(),
    startGame: vi.fn(),
    submitAnswer: vi.fn(),
    submitConfirmation: vi.fn(),
    rejectGuess: vi.fn(),
  },
}));

const mockedService = vi.mocked(akinetixService);

const makeState = (overrides: Partial<AkinetixState> = {}): AkinetixState =>
  ({
    currentQuestion: 'Is your character a male?',
    history: [],
    aiGuess: null,
    ...overrides,
  }) as AkinetixState;

describe('useAkinetixStore', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    useAkinetixStore.setState({ gameState: null, isLoading: true, error: null, result: null });
  });

  it('initializes with null game state, loading true, no error', () => {
    const state = useAkinetixStore.getState();
    expect(state.gameState).toBeNull();
    expect(state.isLoading).toBe(true);
    expect(state.error).toBeNull();
  });

  it('loadGame populates gameState from getState and clears loading', async () => {
    const game = makeState({ currentQuestion: 'Loaded?' });
    mockedService.getState.mockResolvedValue(game);

    await useAkinetixStore.getState().loadGame();

    const state = useAkinetixStore.getState();
    expect(state.gameState).toEqual(game);
    expect(state.isLoading).toBe(false);
    expect(state.error).toBeNull();
    expect(mockedService.startGame).not.toHaveBeenCalled();
  });

  it('loadGame falls back to startGame when getState rejects', async () => {
    mockedService.getState.mockRejectedValue(new Error('no active game'));
    const fresh = makeState({ currentQuestion: 'Started?' });
    mockedService.startGame.mockResolvedValue(fresh);

    await useAkinetixStore.getState().loadGame();

    const state = useAkinetixStore.getState();
    expect(state.gameState).toEqual(fresh);
    expect(state.isLoading).toBe(false);
    expect(state.error).toBeNull();
  });

  it('loadGame sets error when both getState and startGame reject', async () => {
    mockedService.getState.mockRejectedValue(new Error('boom'));
    mockedService.startGame.mockRejectedValue(new Error('start failed'));

    await useAkinetixStore.getState().loadGame();

    const state = useAkinetixStore.getState();
    expect(state.gameState).toBeNull();
    expect(state.isLoading).toBe(false);
    expect(state.error).toBe('start failed');
  });

  it('restartGame replaces gameState with a fresh game', async () => {
    useAkinetixStore.setState({ gameState: makeState({ currentQuestion: 'old' }) });
    const fresh = makeState({ currentQuestion: 'new' });
    mockedService.startGame.mockResolvedValue(fresh);

    await useAkinetixStore.getState().restartGame();

    const state = useAkinetixStore.getState();
    expect(state.gameState).toEqual(fresh);
    expect(state.isLoading).toBe(false);
    expect(state.error).toBeNull();
  });

  it('restartGame sets error on failure', async () => {
    mockedService.startGame.mockRejectedValue(new Error('restart boom'));

    await useAkinetixStore.getState().restartGame();

    expect(useAkinetixStore.getState().error).toBe('restart boom');
    expect(useAkinetixStore.getState().isLoading).toBe(false);
  });

  it('submitAnswer updates gameState with the response', async () => {
    const next = makeState({ currentQuestion: 'next question', history: [{ q: 'q', a: 'yes' }] });
    mockedService.submitAnswer.mockResolvedValue(next);

    await useAkinetixStore.getState().submitAnswer('yes');

    expect(mockedService.submitAnswer).toHaveBeenCalledWith('yes');
    expect(useAkinetixStore.getState().gameState).toEqual(next);
    // submitAnswer intentionally does not toggle the global loading skeleton
    // (so the question card stays mounted between questions).
  });

  it('submitAnswer sets error on failure', async () => {
    mockedService.submitAnswer.mockRejectedValue(new Error('answer boom'));

    await useAkinetixStore.getState().submitAnswer('no');

    expect(useAkinetixStore.getState().error).toBe('answer boom');
  });

  it("submitConfirmation garde le résultat pour l'écran de fin, sans relancer", async () => {
    // Avant le 2026-10-02, « C'est ça » relançait aussitôt une partie : aucun
    // écran ne disait que l'IA avait trouvé.
    const history = [{ q: 'Q1', a: 'OUI' }];
    useAkinetixStore.setState({ gameState: makeState({ history, gameOver: true }) });
    const result = {
      winner: 'ai' as const,
      found: {
        id: 20,
        title: 'Naruto',
        image: null,
        year: 2002,
        format: 'TV',
        studios: [],
        mediaType: 'Anime',
        detailPath: null,
      },
      target: 'Naruto',
      questions: 1,
      rejected: 0,
    };
    mockedService.submitConfirmation.mockResolvedValue(result);

    await useAkinetixStore.getState().submitConfirmation(true, 'Naruto');

    expect(mockedService.submitConfirmation).toHaveBeenCalledWith(true, 'Naruto');
    expect(mockedService.startGame).not.toHaveBeenCalled();
    expect(useAkinetixStore.getState().result).toEqual({ ...result, history });
    expect(useAkinetixStore.getState().isLoading).toBe(false);
  });

  it('playAgain efface le résultat et relance une partie', async () => {
    useAkinetixStore.setState({
      result: { winner: 'ai', found: null, target: 'X', questions: 3, rejected: 0, history: [] },
    });
    const fresh = makeState({ currentQuestion: 'after confirm' });
    mockedService.startGame.mockResolvedValue(fresh);

    await useAkinetixStore.getState().playAgain();

    expect(useAkinetixStore.getState().result).toBeNull();
    expect(mockedService.startGame).toHaveBeenCalledTimes(1);
    expect(useAkinetixStore.getState().gameState).toEqual(fresh);
  });

  it('submitConfirmation sets error and does not restart on failure', async () => {
    mockedService.submitConfirmation.mockRejectedValue(new Error('cheat detected'));

    await useAkinetixStore.getState().submitConfirmation(false);

    expect(mockedService.startGame).not.toHaveBeenCalled();
    expect(useAkinetixStore.getState().error).toBe('cheat detected');
    expect(useAkinetixStore.getState().isLoading).toBe(false);
  });
  it('rejectGuess resumes the game without restarting it', async () => {
    // Une devinette fausse n'est plus une fin de partie : le nouvel etat
    // remplace l'ancien SANS passer par startGame, sinon on perdrait tout
    // l'historique de questions deja posees.
    const resumed = makeState({
      currentQuestion: 'Une autre question ?',
      rejectedGuesses: ['Naruto'],
      guessesLeft: 2,
    });
    mockedService.rejectGuess.mockResolvedValue(resumed);

    const didResume = await useAkinetixStore.getState().rejectGuess();

    expect(didResume).toBe(true);
    expect(useAkinetixStore.getState().gameState).toEqual(resumed);
    expect(mockedService.startGame).not.toHaveBeenCalled();
    expect(useAkinetixStore.getState().error).toBeNull();
  });

  it('rejectGuess reports exhaustion without touching the state', async () => {
    const before = makeState({ currentQuestion: 'avant' });
    useAkinetixStore.setState({ gameState: before });
    mockedService.rejectGuess.mockResolvedValue(null);

    expect(await useAkinetixStore.getState().rejectGuess()).toBe(false);
    expect(useAkinetixStore.getState().gameState).toEqual(before);
  });

  it('rejectGuess treats a rejected request as exhaustion, not as an error', async () => {
    // Le 400 « must specify the character » est la suite NORMALE du jeu : le
    // moteur n'a plus de proposition. L'afficher comme une erreur ferait
    // croire a une panne.
    mockedService.rejectGuess.mockRejectedValue(new Error('must specify the character'));

    expect(await useAkinetixStore.getState().rejectGuess()).toBe(false);
    expect(useAkinetixStore.getState().error).toBeNull();
  });
});
