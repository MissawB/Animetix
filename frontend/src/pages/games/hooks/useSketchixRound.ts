import { useCallback, useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { sketchixService } from '../../../features/games/services/sketchixService';
import { useAuthStore } from '../../../store/authStore';
import { useToastStore } from '../../../store/toastStore';
import type { SketchCanvasHandle } from '../components/sketchix/SketchCanvas';
import type {
  SketchixMode,
  SketchixState,
  SubmissionStatus,
} from '../components/sketchix/sketchixTypes';

type Translate = (key: string, fallback: string) => string;

/**
 * Le toast d'un échec de notation. `apiClient` pose le `error` du corps dans
 * `message` : un 409 recouvre trois refus distincts côté vue (« Dessin déjà
 * noté. », « Mode gratuit : pas de note IA. » / « Style non calibré… »,
 * « Hors de la fenêtre… ») et le joueur doit savoir lequel.
 */
export function toastFor(status: number | undefined, message: string, t: Translate): string {
  if (status === 402) {
    return t('games.sketchix.errors.balance', 'Solde Bx insuffisant : dessin non noté.');
  }
  if (status === 403) {
    return t('games.sketchix.errors.quota', 'Quota IA atteint : dessin non noté.');
  }
  if (status === 409) {
    if (/déjà noté/i.test(message)) {
      return t('games.sketchix.errors.duplicate', 'Dessin déjà noté.');
    }
    if (/non calibré|gratuit/i.test(message)) {
      return t('games.sketchix.errors.no_ai', 'Pas de note IA pour ce salon.');
    }
    return t('games.sketchix.errors.closed', 'Manche déjà close : dessin non noté.');
  }
  return t('games.sketchix.errors.unavailable', "L'IA est indisponible, dessin non noté.");
}

interface Args {
  roomCode: string;
  myId: string;
  state: SketchixState;
  roundIndex: number | null;
  /** Statut serveur de MON slot cette manche (`round.submissions[myId]`).
   *  `undefined` tant que le salon n'a rien dit. */
  myStatus: SubmissionStatus | undefined;
  canvas: React.RefObject<SketchCanvasHandle | null>;
  sendAction: (action: string, payload?: Record<string, unknown>) => void;
  mode: SketchixMode;
}

/**
 * Soumet le dessin UNE fois par manche, au premier des deux signaux : le
 * serveur passe de `drawing` à `scoring` SOUS NOS YEUX, ou le chrono local
 * tombe à zéro (auquel cas on prévient le serveur par `tick`). Un montage qui
 * démarre directement en `scoring` (refresh, arrivée tardive) ne soumet
 * jamais : le canvas est vide, la note coûterait des Bx pour rien. Le PNG
 * plein ne part qu'au service de notation ; le salon ne reçoit qu'une
 * vignette.
 */
export function useSketchixRound({
  roomCode,
  myId,
  state,
  roundIndex,
  myStatus,
  canvas,
  sendAction,
  mode,
}: Args) {
  const { t } = useTranslation();
  const isAuthenticated = useAuthStore((s) => s.isAuthenticated);
  const addToast = useToastStore((s) => s.addToast);
  const [expired, setExpired] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const submittedRound = useRef<number | null>(null);
  // Dernier état OBSERVÉ par l'effet de transition : `null` au montage, pour
  // distinguer « je viens d'arriver en scoring » de « je viens d'y passer ».
  const observedState = useRef<SketchixState | null>(null);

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
    // Le serveur a déjà un verdict pour ce slot (refresh après notation,
    // invité déjà exposé, échec IA) : il n'y a plus rien à soumettre.
    if (myStatus !== undefined && myStatus !== 'pending') return;
    submittedRound.current = roundIndex;
    const thumbnail = canvas.current.toThumbnailDataUrl(128);
    if (!isAuthenticated || mode === 'free') {
      sendAction('submit_guest', { thumbnail });
      return;
    }
    sendAction('thumbnail', { thumbnail });
    setSubmitting(true);
    try {
      await sketchixService.score(roomCode, myId, canvas.current.toPngDataUrl());
    } catch (err) {
      const { status, message } = err as { status?: number; message?: string };
      addToast(toastFor(status, message ?? '', t), 'error');
    } finally {
      setSubmitting(false);
    }
  }, [
    roundIndex,
    myStatus,
    canvas,
    isAuthenticated,
    mode,
    sendAction,
    roomCode,
    myId,
    addToast,
    t,
  ]);

  useEffect(() => {
    // Le passage serveur `drawing → scoring` doit déclencher IMMÉDIATEMENT
    // la soumission (verrou anti-triche : la manche note ce qui existe au
    // moment du signal). Seule une transition OBSERVÉE compte : un montage
    // déjà en `scoring` n'a rien dessiné. `submit` pose `setSubmitting(true)`
    // avant son premier `await` ; même pattern que `start()` dans
    // QuiEstCePage.tsx.
    const previous = observedState.current;
    observedState.current = state;
    if (state === 'scoring' && previous === 'drawing') void submit();
  }, [state, submit]);

  const onTimerExpire = useCallback(() => {
    setExpired(true);
    sendAction('tick', {});
    void submit();
  }, [sendAction, submit]);

  return { locked, submitting, onTimerExpire };
}
