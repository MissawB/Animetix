import { create } from 'zustand';
import { companionService } from './services/companionService';
import { DEFAULT_MENTOR, isMentorId, type MentorId } from './mentors';

export const MENTOR_STORAGE_KEY = 'animetix.companion.mentor';

/** Le mentor de la visite précédente, ou Sensei (stockage absent ou bloqué,
 *  ou identifiant que le backend ne sert plus). */
export const readStoredMentor = (): MentorId => {
  try {
    const stored = localStorage.getItem(MENTOR_STORAGE_KEY);
    return isMentorId(stored) ? stored : DEFAULT_MENTOR;
  } catch {
    return DEFAULT_MENTOR;
  }
};

interface Message {
  role: 'user' | 'assistant';
  content: string;
}

interface CompanionState {
  activeMentor: MentorId;
  customPersona: string;
  isOpen: boolean;
  history: Message[];
  isLoading: boolean;
  error: string | null;
  toggleOpen: () => void;
  setMentor: (mentorId: string) => void;
  setCustomPersona: (persona: string) => void;
  sendMessage: (message: string, contextUrl?: string) => Promise<void>;
  clearHistory: () => void;
}

export const useCompanionStore = create<CompanionState>((set, get) => ({
  activeMentor: readStoredMentor(),
  customPersona: '',
  isOpen: false,
  history: [],
  isLoading: false,
  error: null,

  toggleOpen: () => set((state) => ({ isOpen: !state.isOpen })),

  setMentor: (mentorId) => {
    if (!isMentorId(mentorId)) return;
    try {
      localStorage.setItem(MENTOR_STORAGE_KEY, mentorId);
    } catch {
      // Stockage bloqué : le choix vaut pour la visite en cours.
    }
    set({ activeMentor: mentorId });
  },

  setCustomPersona: (persona) => set({ customPersona: persona }),

  sendMessage: async (message, contextUrl) => {
    const { activeMentor, customPersona } = get();

    // Automatically capture current URL and Title if not provided
    const effectiveContextUrl = contextUrl || `${window.location.href} (Page: ${document.title})`;

    // Add user message to history immediately
    const newUserMessage: Message = { role: 'user', content: message };
    set((state) => ({
      history: [...state.history, newUserMessage],
      isLoading: true,
      error: null,
    }));

    try {
      const response = await companionService.interact(
        activeMentor,
        message,
        effectiveContextUrl,
        activeMentor === 'custom' ? customPersona : undefined,
      );

      // Update history with the full history returned by the API
      // (or just append the response if the API only returns the new history)
      // The API we saw returns the full history (last 5 entries)
      set({
        history: response.history as Message[],
        isLoading: false,
      });
    } catch (err) {
      const error = err as Error;
      set({
        isLoading: false,
        error: error.message || 'Failed to get response from companion',
      });
    }
  },

  clearHistory: () => set({ history: [] }),
}));
