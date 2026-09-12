import { create } from 'zustand';
import { ParadoxState } from '../../../types';
import { paradoxService } from '../services/paradoxService';

export type ParadoxErrorKind = 'auth' | 'payment' | 'generic';

interface ParadoxStore {
  gameState: ParadoxState | null;
  isLoading: boolean;
  error: string | null;
  errorKind: ParadoxErrorKind | null;
  loadGame: () => Promise<void>;
  submitGuess: (itemId: number) => Promise<void>;
}

const classifyError = (err: unknown): { kind: ParadoxErrorKind; message: string } => {
  const status = (err as { status?: number } | undefined)?.status;
  if (status === 401 || status === 403) {
    return {
      kind: 'auth',
      message:
        "Ce mode utilise l'IA (GPU) et coûte des Berrix. Connecte-toi pour générer un paradoxe.",
    };
  }
  if (status === 402) {
    return {
      kind: 'payment',
      message:
        'Solde de Berrix insuffisant. Recharge tes Berrix (ou mine-en) pour lancer un paradoxe.',
    };
  }
  const message = err instanceof Error ? err.message : 'Failed to start game';
  return { kind: 'generic', message };
};

export const useParadoxStore = create<ParadoxStore>((set) => ({
  gameState: null,
  isLoading: true,
  error: null,
  errorKind: null,

  loadGame: async () => {
    set({ isLoading: true, error: null, errorKind: null });
    // /state/ répond 400 s'il n'y a aucune partie, mais 200 quand la partie
    // est FINIE (l'état reste en session). Dans les deux cas il faut démarrer :
    // ne relancer que sur l'échec resservait la grille close à « Rejouer ».
    let resumed: ParadoxState | null = null;
    try {
      const state = await paradoxService.getState();
      if (!state.gameOver) resumed = state;
    } catch {
      resumed = null;
    }
    if (resumed) {
      set({ gameState: resumed, isLoading: false });
      return;
    }
    try {
      const state = await paradoxService.start();
      set({ gameState: state, isLoading: false });
    } catch (err) {
      const { kind, message } = classifyError(err);
      set({ error: message, errorKind: kind, isLoading: false });
    }
  },

  submitGuess: async (itemId: number) => {
    set({ isLoading: true, error: null, errorKind: null });
    try {
      const state = await paradoxService.submit({ intruder_id: itemId });
      set({ gameState: state, isLoading: false });
    } catch (err) {
      const { kind, message } = classifyError(err);
      set({ error: message, errorKind: kind, isLoading: false });
    }
  },
}));
