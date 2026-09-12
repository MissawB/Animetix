import React, { useEffect, useRef } from 'react';
import { useParams } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { Radio, KeyRound } from 'lucide-react';
import useSocket from '../../hooks/useSocket';
import { useAuthStore } from '../../store/authStore';
import { SketchCanvas, type SketchCanvasHandle } from './components/sketchix/SketchCanvas';
import { SketchixLobbySetup } from './components/sketchix/SketchixLobbySetup';
import { SketchixReference } from './components/sketchix/SketchixReference';
import { SketchixResults } from './components/sketchix/SketchixResults';
import { SketchixTimer } from './components/sketchix/SketchixTimer';
import type { SketchixRoomState, SketchixSettings } from './components/sketchix/sketchixTypes';
import { useSketchixRound } from './hooks/useSketchixRound';

const SCORING_TICK_MS = 3000;

const SketchixRoom: React.FC = () => {
  const { t } = useTranslation();
  const { roomCode } = useParams<{ roomCode: string }>();
  const code = (roomCode || '').toUpperCase();
  const { gameState, connected, sendAction } = useSocket(roomCode, 'sketchix');
  const isAuthenticated = useAuthStore((s) => s.isAuthenticated);
  const canvasRef = useRef<SketchCanvasHandle>(null);

  const gs = (gameState || {}) as Partial<SketchixRoomState>;
  const state = gs.state ?? 'lobby';
  const players = gs.players ?? [];
  const settings: SketchixSettings = gs.settings ?? {
    difficulty: 'Normal',
    round_seconds: 60,
    rounds: 3,
    mode: 'ai',
    style: 'character',
    hardcore: false,
  };
  const round = gs.round ?? null;
  const history = gs.history ?? [];
  const myId = gs.my_id ?? '';
  const me = players.find((p) => p.id === myId);
  const isHost = !!me?.is_host;
  // Pas de Date.now() ici (react-hooks/purity interdit un appel impur pendant
  // le rendu). Repli sur `round.ends_at` plutôt que 0 : un chrono serveur
  // manquant affiche alors 0 s restante plutôt qu'un compte à rebours de
  // plusieurs décennies (endsAt - 0).
  const serverNow = gs.server_now ?? round?.ends_at ?? 0;

  const { locked, submitting, onTimerExpire } = useSketchixRound({
    roomCode: code,
    myId,
    state,
    roundIndex: round?.index ?? null,
    myStatus: round?.submissions?.[myId]?.status,
    canvas: canvasRef,
    sendAction,
    mode: settings.mode,
  });

  // Pendant `scoring`, le filet serveur peut être mort (consumer qui l'avait
  // armé parti) : un `tick` toutes les 3 s garantit que la manche se clôt
  // même si aucune note ne revient.
  useEffect(() => {
    if (state !== 'scoring') return undefined;
    const id = window.setInterval(() => sendAction('tick', {}), SCORING_TICK_MS);
    return () => window.clearInterval(id);
  }, [state, sendAction]);

  if (!connected) {
    return (
      <div className="min-h-[60vh] grid place-items-center">
        <div className="flex flex-col items-center gap-4 text-surface-muted">
          <Radio className="w-12 h-12 animate-pulse" />
          <p className="font-black uppercase tracking-[0.4em] animate-pulse">
            {t('games.sketchix.room.connecting', 'Connexion au salon…')}
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="max-w-6xl mx-auto px-4 sm:px-6 py-8 space-y-8">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <span className="flex items-center gap-2 text-[10px] font-black uppercase tracking-[0.3em] text-accent-ink">
            <KeyRound className="w-4 h-4" /> Sketchix
          </span>
          <h1 className="font-manga text-4xl font-black italic uppercase tracking-tighter text-surface-text">
            {code}
          </h1>
        </div>
        <p className="text-[11px] uppercase tracking-widest text-surface-muted">
          {players.length} {t('games.sketchix.room.players', 'joueur(s)')}
        </p>
      </header>

      {state === 'lobby' && (
        <SketchixLobbySetup
          isHost={isHost}
          me={me}
          players={players}
          settings={settings}
          isAuthenticated={isAuthenticated}
          onName={(name) => sendAction('set_player', { name })}
          onSettings={(s) => sendAction('set_settings', { ...settings, ...s })}
          onStart={() => sendAction('start_round')}
        />
      )}

      {(state === 'drawing' || state === 'scoring') && round && (
        <div className="grid lg:grid-cols-2 gap-6">
          <div className="space-y-4">
            <SketchixReference
              subject={round.subject}
              roundIndex={round.index}
              rounds={settings.rounds}
            />
            {state === 'drawing' ? (
              <SketchixTimer
                endsAt={round.ends_at}
                serverNow={serverNow}
                onExpire={onTimerExpire}
              />
            ) : (
              <p className="font-manga text-2xl font-black italic uppercase text-surface-text animate-pulse">
                {submitting
                  ? t('games.sketchix.room.sending', 'Envoi du dessin…')
                  : t('games.sketchix.room.judging', 'L’IA regarde les dessins…')}
              </p>
            )}
          </div>
          <SketchCanvas ref={canvasRef} locked={locked} />
        </div>
      )}

      {(state === 'results' || state === 'final') && round && (
        <SketchixResults
          state={state}
          round={round}
          players={players}
          history={history}
          isHost={isHost}
          onNext={() => sendAction('start_round')}
          onLobby={() => sendAction('back_to_lobby')}
        />
      )}
    </div>
  );
};

export default SketchixRoom;
