import { renderHook, act, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';

const score = vi.fn();
const addToast = vi.fn();
let authed = true;
vi.mock('../../../../features/games/services/sketchixService', () => ({
  sketchixService: { score: (...a: unknown[]) => score(...a) },
}));
vi.mock('../../../../store/authStore', () => ({
  useAuthStore: (sel: (s: { isAuthenticated: boolean }) => unknown) =>
    sel({ isAuthenticated: authed }),
}));
vi.mock('../../../../store/toastStore', () => ({
  useToastStore: (sel: (s: { addToast: typeof addToast }) => unknown) => sel({ addToast }),
}));

import { useSketchixRound } from '../useSketchixRound';

const canvas = {
  current: {
    toPngDataUrl: () => 'data:image/png;base64,PNG',
    toThumbnailDataUrl: () => 'data:image/jpeg;base64,TH',
    clear: vi.fn(),
  },
};

function setup(over: Partial<Parameters<typeof useSketchixRound>[0]> = {}) {
  const sendAction = vi.fn();
  const initial = {
    roomCode: 'ABCDE',
    myId: 'cid-1',
    state: 'drawing' as const,
    roundIndex: 1,
    myStatus: 'pending' as const,
    canvas,
    sendAction,
    mode: 'ai' as const,
    ...over,
  };
  const hook = renderHook((p: typeof initial) => useSketchixRound(p), { initialProps: initial });
  return { ...hook, sendAction, initial };
}

describe('useSketchixRound', () => {
  beforeEach(() => {
    score.mockReset();
    addToast.mockReset();
    authed = true;
  });

  it('connecté : à scoring, envoie la vignette puis note le dessin, une seule fois', async () => {
    score.mockResolvedValue({ score: 50, raw: 0.5, recognized_rank: null });
    const { result, rerender, sendAction, initial } = setup();
    expect(result.current.locked).toBe(false);
    rerender({ ...initial, state: 'scoring' });
    expect(result.current.locked).toBe(true);
    await waitFor(() =>
      expect(score).toHaveBeenCalledWith('ABCDE', 'cid-1', 'data:image/png;base64,PNG'),
    );
    expect(sendAction).toHaveBeenCalledWith('thumbnail', {
      thumbnail: 'data:image/jpeg;base64,TH',
    });
    rerender({ ...initial, state: 'scoring' });
    rerender({ ...initial, state: 'results' });
    expect(score).toHaveBeenCalledTimes(1);
  });

  it('mode gratuit, connecté : submit_guest avec la vignette, jamais le service', async () => {
    const { rerender, sendAction, initial } = setup({ mode: 'free' as const });
    rerender({ ...initial, state: 'scoring' });
    await waitFor(() =>
      expect(sendAction).toHaveBeenCalledWith('submit_guest', {
        thumbnail: 'data:image/jpeg;base64,TH',
      }),
    );
    expect(score).not.toHaveBeenCalled();
  });

  it('invité : submit_guest avec la vignette, jamais le service', async () => {
    authed = false;
    const { rerender, sendAction, initial } = setup();
    rerender({ ...initial, state: 'scoring' });
    await waitFor(() =>
      expect(sendAction).toHaveBeenCalledWith('submit_guest', {
        thumbnail: 'data:image/jpeg;base64,TH',
      }),
    );
    expect(score).not.toHaveBeenCalled();
  });

  it('expiration locale : verrouille, envoie tick, soumet', async () => {
    score.mockResolvedValue({ score: 1, raw: 0.1, recognized_rank: null });
    const { result, sendAction } = setup();
    act(() => result.current.onTimerExpire());
    expect(result.current.locked).toBe(true);
    expect(sendAction).toHaveBeenCalledWith('tick', {});
    await waitFor(() => expect(score).toHaveBeenCalledTimes(1));
  });

  it('nouvelle manche : déverrouille et réarme', async () => {
    score.mockResolvedValue({ score: 1, raw: 0.1, recognized_rank: null });
    const { result, rerender, initial } = setup();
    rerender({ ...initial, state: 'scoring' });
    await waitFor(() => expect(score).toHaveBeenCalledTimes(1));
    rerender({ ...initial, state: 'drawing', roundIndex: 2 });
    expect(result.current.locked).toBe(false);
    rerender({ ...initial, state: 'scoring', roundIndex: 2 });
    await waitFor(() => expect(score).toHaveBeenCalledTimes(2));
  });

  it('montage directement en scoring (refresh, arrivée tardive) : rien n’est soumis, ni note ni submit_guest', async () => {
    // Le canvas est vide : noter coûterait des Bx pour un dessin blanc.
    score.mockResolvedValue({ score: 1, raw: 0.1, recognized_rank: null });
    const { result, rerender, sendAction, initial } = setup({
      state: 'scoring' as const,
      roundIndex: 1,
      myStatus: undefined,
    });
    expect(result.current.locked).toBe(true);
    rerender({ ...initial, state: 'scoring', roundIndex: 1, myStatus: 'pending' });
    await act(async () => {
      await Promise.resolve();
    });
    expect(score).not.toHaveBeenCalled();
    expect(sendAction).not.toHaveBeenCalledWith('submit_guest', expect.anything());
    expect(sendAction).not.toHaveBeenCalledWith('thumbnail', expect.anything());
    // Un saut de manche qui reste en scoring n'est pas non plus une
    // transition drawing → scoring observée : toujours rien.
    rerender({ ...initial, state: 'scoring', roundIndex: 2 });
    await act(async () => {
      await Promise.resolve();
    });
    expect(score).not.toHaveBeenCalled();
    // La manche suivante, vue de bout en bout, soumet normalement.
    rerender({ ...initial, state: 'drawing', roundIndex: 3 });
    rerender({ ...initial, state: 'scoring', roundIndex: 3 });
    await waitFor(() => expect(score).toHaveBeenCalledTimes(1));
  });

  it('montage en scoring puis invité : submit_guest n’est pas envoyé non plus', async () => {
    authed = false;
    const { sendAction, initial, rerender } = setup({
      state: 'scoring' as const,
      myStatus: undefined,
    });
    rerender({ ...initial, state: 'scoring' });
    await act(async () => {
      await Promise.resolve();
    });
    expect(sendAction).not.toHaveBeenCalled();
  });

  it('déjà noté côté serveur à la transition : aucun appel', async () => {
    score.mockResolvedValue({ score: 1, raw: 0.1, recognized_rank: null });
    const { rerender, sendAction, initial } = setup({ myStatus: 'scored' as const });
    rerender({ ...initial, state: 'scoring', myStatus: 'scored' });
    await act(async () => {
      await Promise.resolve();
    });
    expect(score).not.toHaveBeenCalled();
    expect(sendAction).not.toHaveBeenCalled();
  });

  it('409 (manche déjà close) → toast dédié', async () => {
    const { rerender, initial } = setup();
    score.mockRejectedValueOnce(
      Object.assign(new Error('Hors de la fenêtre de soumission.'), { status: 409 }),
    );
    rerender({ ...initial, state: 'scoring' });
    await waitFor(() =>
      expect(addToast).toHaveBeenCalledWith(expect.stringMatching(/déjà close/), 'error'),
    );
    expect(addToast).not.toHaveBeenCalledWith(expect.stringMatching(/indisponible/), 'error');
  });

  it('409 « Dessin déjà noté. » → toast « déjà noté », pas « manche close »', async () => {
    // `apiClient` pose le `error` du corps dans `message` : c'est lui qui
    // distingue les trois 409 de la vue.
    const { rerender, initial } = setup();
    score.mockRejectedValueOnce(Object.assign(new Error('Dessin déjà noté.'), { status: 409 }));
    rerender({ ...initial, state: 'scoring' });
    await waitFor(() => expect(addToast).toHaveBeenCalledWith('Dessin déjà noté.', 'error'));
    expect(addToast).not.toHaveBeenCalledWith(expect.stringMatching(/déjà close/), 'error');
  });

  it('409 mode gratuit / style non calibré → toast « pas de note IA »', async () => {
    const { rerender, initial } = setup();
    score.mockRejectedValueOnce(
      Object.assign(new Error('Mode gratuit : pas de note IA.'), { status: 409 }),
    );
    rerender({ ...initial, state: 'scoring' });
    await waitFor(() =>
      expect(addToast).toHaveBeenCalledWith('Pas de note IA pour ce salon.', 'error'),
    );
    score.mockRejectedValueOnce(
      Object.assign(new Error('Style non calibré pour la note IA.'), { status: 409 }),
    );
    rerender({ ...initial, state: 'drawing', roundIndex: 2 });
    rerender({ ...initial, state: 'scoring', roundIndex: 2 });
    await waitFor(() =>
      expect(
        addToast.mock.calls.filter(([m]) => m === 'Pas de note IA pour ce salon.'),
      ).toHaveLength(2),
    );
  });

  it('retour en drawing avec nouvelle manche déverrouille immédiatement, sans rendu intermédiaire', async () => {
    score.mockResolvedValue({ score: 1, raw: 0.1, recognized_rank: null });
    const { result, rerender, initial } = setup();
    act(() => result.current.onTimerExpire());
    expect(result.current.locked).toBe(true);
    await waitFor(() => expect(score).toHaveBeenCalledTimes(1));
    rerender({ ...initial, state: 'drawing', roundIndex: 2 });
    expect(result.current.locked).toBe(false);
    expect(score).toHaveBeenCalledTimes(1);
  });

  it('402 → toast solde, 403 → toast quota, autre → toast indisponible', async () => {
    const { rerender, initial } = setup();
    score.mockRejectedValueOnce(Object.assign(new Error('x'), { status: 402 }));
    rerender({ ...initial, state: 'scoring' });
    await waitFor(() =>
      expect(addToast).toHaveBeenCalledWith(expect.stringMatching(/Solde Bx/), 'error'),
    );
    score.mockRejectedValueOnce(Object.assign(new Error('x'), { status: 403 }));
    rerender({ ...initial, state: 'drawing', roundIndex: 2 });
    rerender({ ...initial, state: 'scoring', roundIndex: 2 });
    await waitFor(() =>
      expect(addToast).toHaveBeenCalledWith(expect.stringMatching(/Quota/), 'error'),
    );
    score.mockRejectedValueOnce(new Error('boom'));
    rerender({ ...initial, state: 'drawing', roundIndex: 3 });
    rerender({ ...initial, state: 'scoring', roundIndex: 3 });
    await waitFor(() =>
      expect(addToast).toHaveBeenCalledWith(expect.stringMatching(/indisponible/), 'error'),
    );
  });
});
