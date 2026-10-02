import { create } from 'zustand';
import { AkinetixResult, AkinetixState } from '../../../types';
import { akinetixService } from '../services/akinetixService';

interface AkinetixStore {
  gameState: AkinetixState | null;
  /** L'écran de fin : posé par la confirmation, effacé par `playAgain`. */
  result: AkinetixResult | null;
  isLoading: boolean;
  error: string | null;
  loadGame: (mediaType?: string, difficulty?: string) => Promise<void>;
  restartGame: (mediaType?: string, difficulty?: string) => Promise<void>;
  submitAnswer: (answer: string) => Promise<void>;
  submitConfirmation: (isCorrect: boolean, actualTarget?: string) => Promise<void>;
  /** Quitte l'écran de fin pour une nouvelle partie dans le même univers. */
  playAgain: () => Promise<void>;
  /** Refuse la proposition. Rend `true` si la partie a repris, `false` si le
   *  moteur a épuisé ses propositions et qu'il faut nommer la cible. */
  rejectGuess: () => Promise<boolean>;
}

export const useAkinetixStore = create<AkinetixStore>((set, get) => ({
  gameState: null,
  result: null,
  isLoading: true,
  error: null,

  loadGame: async (mediaType?: string, difficulty?: string) => {
    // Une partie qui (re)commence efface l'écran de fin de la précédente.
    set({ isLoading: true, error: null, result: null });
    try {
      const state = await akinetixService.getState();
      set({ gameState: state, isLoading: false });
    } catch {
      try {
        const state = await akinetixService.startGame(mediaType, difficulty);
        set({ gameState: state, isLoading: false });
      } catch (err) {
        const message = err instanceof Error ? err.message : 'Failed to start game';
        set({ error: message, isLoading: false });
      }
    }
  },

  restartGame: async (mediaType?: string, difficulty?: string) => {
    // Une partie qui (re)commence efface l'écran de fin de la précédente.
    set({ isLoading: true, error: null, result: null });
    try {
      const state = await akinetixService.startGame(mediaType, difficulty);
      set({ gameState: state, isLoading: false });
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Failed to restart game';
      set({ error: message, isLoading: false });
    }
  },

  submitAnswer: async (answer: string) => {
    // Keep the question card mounted (no global loading skeleton) so the board
    // doesn't flash a completely different layout between questions.
    set({ error: null });
    try {
      const state = await akinetixService.submitAnswer(answer);
      set({ gameState: state });
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Failed to submit answer';
      set({ error: message });
    }
  },

  submitConfirmation: async (isCorrect: boolean, actualTarget?: string) => {
    set({ isLoading: true, error: null });
    try {
      const confirmation = await akinetixService.submitConfirmation(isCorrect, actualTarget);
      // Le backend remet l'état à zéro à la confirmation : on garde ici ce
      // qu'il faut à l'écran de fin. La relance attend « Rejouer » — avant le
      // 2026-10-02 elle partait aussitôt et aucun écran ne disait le résultat.
      set({
        result: { ...confirmation, history: get().gameState?.history ?? [] },
        isLoading: false,
      });
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Failed to confirm';
      // Don't reload on error (e.g. cheat detected) so user sees the message
      set({ error: message, isLoading: false });
    }
  },

  playAgain: async () => {
    const mediaType = get().gameState?.mediaType;
    set({ result: null });
    await get().restartGame(mediaType);
  },

  rejectGuess: async () => {
    // Pas de skeleton global : la partie reprend sur la même carte, comme
    // entre deux questions.
    set({ error: null });
    try {
      const state = await akinetixService.rejectGuess();
      if (!state) return false;
      set({ gameState: state });
      return true;
    } catch {
      // 400 « must specify the character » : le moteur a épuisé ses
      // propositions, c'est au joueur de nommer sa cible. Ce n'est pas une
      // erreur à afficher, c'est la suite normale du jeu.
      return false;
    }
  },
}));
