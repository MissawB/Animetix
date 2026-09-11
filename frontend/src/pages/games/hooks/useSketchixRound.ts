import { useCallback, useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { sketchixService } from '../../../features/games/services/sketchixService';
import { useAuthStore } from '../../../store/authStore';
import { useToastStore } from '../../../store/toastStore';
import type { SketchCanvasHandle } from '../components/sketchix/SketchCanvas';
import type { SketchixState } from '../components/sketchix/sketchixTypes';

interface Args {
  roomCode: string;
  myId: string;
  state: SketchixState;
  roundIndex: number | null;
  canvas: React.RefObject<SketchCanvasHandle | null>;
  sendAction: (action: string, payload?: Record<string, unknown>) => void;
}

/**
 * Soumet le dessin UNE fois par manche, au premier des deux signaux : le
 * serveur passe en `scoring`, ou le chrono local tombe à zéro (auquel cas on
 * prévient le serveur par `tick`). Le PNG plein ne part qu'au service de
 * notation ; le salon ne reçoit qu'une vignette.
 */
export function useSketchixRound({ roomCode, myId, state, roundIndex, canvas, sendAction }: Args) {
  const { t } = useTranslation();
  const isAuthenticated = useAuthStore((s) => s.isAuthenticated);
  const addToast = useToastStore((s) => s.addToast);
  const [expired, setExpired] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const submittedRound = useRef<number | null>(null);

  // Nouvelle manche : réarmer `expired` en ajustant l'état PENDANT le rendu,
  // pas dans un effet — l'idiome React « Adjusting some state when a prop
  // changes » (https://react.dev/learn/you-might-not-need-an-effect#adjusting-some-state-when-a-prop-changes) :
  // comparer la prop à un état miroir pendant le rendu et corriger
  // immédiatement si elle a changé. Un `setState` synchrone dans le corps
  // d'un effet, lui, déclencherait un rendu en cascade (règle
  // `react-hooks/set-state-in-effect`).
  const [trackedRound, setTrackedRound] = useState(roundIndex);
  if (roundIndex !== trackedRound) {
    setTrackedRound(roundIndex);
    setExpired(false);
  }

  const locked = state !== 'drawing' || expired;

  const submit = useCallback(async () => {
    if (roundIndex === null || submittedRound.current === roundIndex || !canvas.current) return;
    submittedRound.current = roundIndex;
    const thumbnail = canvas.current.toThumbnailDataUrl(128);
    if (!isAuthenticated) {
      sendAction('submit_guest', { thumbnail });
      return;
    }
    sendAction('thumbnail', { thumbnail });
    setSubmitting(true);
    try {
      await sketchixService.score(roomCode, myId, canvas.current.toPngDataUrl());
    } catch (err) {
      const status = (err as { status?: number }).status;
      const msg =
        status === 402
          ? t('games.sketchix.errors.balance', 'Solde Bx insuffisant : dessin non noté.')
          : status === 403
            ? t('games.sketchix.errors.quota', 'Quota IA atteint : dessin non noté.')
            : t('games.sketchix.errors.unavailable', "L'IA est indisponible, dessin non noté.");
      addToast(msg, 'error');
    } finally {
      setSubmitting(false);
    }
  }, [roundIndex, canvas, isAuthenticated, sendAction, roomCode, myId, addToast, t]);

  useEffect(() => {
    // Le passage serveur à `scoring` doit déclencher IMMÉDIATEMENT la
    // soumission (verrou anti-triche : la manche note ce qui existe au
    // moment du signal). `submit` pose `setSubmitting(true)` avant son
    // premier `await` ; même pattern que `start()` dans QuiEstCePage.tsx.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    if (state === 'scoring') void submit();
  }, [state, submit]);

  const onTimerExpire = useCallback(() => {
    setExpired(true);
    sendAction('tick', {});
    void submit();
  }, [sendAction, submit]);

  return { locked, submitting, onTimerExpire };
}
