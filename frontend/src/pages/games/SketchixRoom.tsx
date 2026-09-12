import React, { useEffect, useMemo, useRef } from 'react';
import { useLocation, useNavigate, useParams } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { Radio, KeyRound, Flame } from 'lucide-react';
import useSocket from '../../hooks/useSocket';
import { useAuthStore } from '../../store/authStore';
import { auth } from '../../utils/firebase';
import { SketchCanvas, type SketchCanvasHandle } from './components/sketchix/SketchCanvas';
import { SketchixLobbySetup } from './components/sketchix/SketchixLobbySetup';
import { SketchixReference } from './components/sketchix/SketchixReference';
import { SketchixResults } from './components/sketchix/SketchixResults';
import { SketchixTimer } from './components/sketchix/SketchixTimer';
import { SketchixVote } from './components/sketchix/SketchixVote';
import type { SketchixRoomState, SketchixSettings } from './components/sketchix/sketchixTypes';
import { useSketchixConfig } from './hooks/useSketchixConfig';
import { useSketchixRound } from './hooks/useSketchixRound';

const SCORING_TICK_MS = 3000;
const DEFAULT_SETTINGS: SketchixSettings = {
  difficulty: 'Normal',
  round_seconds: 60,
  rounds: 3,
  mode: 'ai',
  style: 'character',
  hardcore: false,
};

const SketchixRoom: React.FC = () => {
  const { t } = useTranslation();
  const { roomCode } = useParams<{ roomCode: string }>();
  const code = (roomCode || '').toUpperCase();
  const { gameState, connected, sendAction } = useSocket(roomCode, 'sketchix');
  const isAuthenticated = useAuthStore((s) => s.isAuthenticated);
  const canvasRef = useRef<SketchCanvasHandle>(null);
  const config = useSketchixConfig();
  const navigate = useNavigate();
  const location = useLocation();
  // Réglages choisis sur la page d'avant-partie (« Créer le salon ») ;
  // absents quand on rejoint par code : le salon a déjà les siens.
  const initialSettings = (location.state as { settings?: Partial<SketchixSettings> } | null)
    ?.settings;
  const sentRef = useRef(false);

  const gs = (gameState || {}) as Partial<SketchixRoomState>;
  const state = gs.state ?? 'lobby';
  const players = gs.players ?? [];
  const settings = useMemo(() => gs.settings ?? DEFAULT_SETTINGS, [gs.settings]);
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

  // L'hôte pousse une seule fois les réglages de la page d'avant-partie,
  // dès qu'il se sait hôte. Le ref survit aux rerenders (settings qui change
  // parce que le serveur les renvoie) ; l'état de navigation est ensuite
  // effacé, sinon un F5 dans le lobby le renverrait et écraserait ce que
  // l'hôte a changé entre-temps.
  useEffect(() => {
    if (!connected || !isHost || !initialSettings || sentRef.current) return;
    sentRef.current = true;
    sendAction('set_settings', { ...settings, ...initialSettings });
    navigate(location.pathname, { replace: true, state: null });
  }, [connected, isHost, initialSettings, settings, sendAction, navigate, location.pathname]);

  // Lien cid ↔ compte. L'app s'authentifie par jeton Firebase sur chaque
  // requête et n'ouvre jamais de session Django : le WebSocket ne sait pas qui
  // nous sommes. On lui envoie le jeton dans une trame `claim` (pas dans
  // l'URL) à chaque connexion — donc aussi après une reconnexion, où le
  // serveur peut avoir recréé notre slot anonyme. `auth` est null quand
  // Firebase n'est pas configuré (CI/e2e) : rien ne part, on reste invité.
  useEffect(() => {
    if (!connected || !isAuthenticated) return;
    const firebaseUser = auth?.currentUser;
    if (!firebaseUser) return;
    let cancelled = false;
    firebaseUser
      .getIdToken()
      .then((token) => {
        if (!cancelled && token) sendAction('claim', { token });
      })
      .catch(() => {
        /* sans jeton on reste invité : le serveur ne notera pas ce slot */
      });
    return () => {
      cancelled = true;
    };
  }, [connected, isAuthenticated, sendAction]);

  // Pendant `scoring` et `voting`, le filet serveur peut être mort (consumer
  // qui l'avait armé parti) : un `tick` toutes les 3 s garantit que la manche
  // se clôt même si aucune note ne revient, et que le vote se ferme à
  // `voting_until` même si personne ne vote plus.
  useEffect(() => {
    if (state !== 'scoring' && state !== 'voting') return undefined;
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
          styles={config.styles}
          aiStyles={config.ai_styles}
          onName={(name) => sendAction('set_player', { name })}
          onSettings={(s) => sendAction('set_settings', { ...settings, ...s })}
          onStart={() => sendAction('start_round')}
        />
      )}

      {(state === 'drawing' || state === 'scoring') && round && (
        <div className="grid lg:grid-cols-2 gap-6">
          <div className="space-y-4">
            {settings.hardcore && (
              <p className="flex items-center gap-2 rounded-xl border border-warning-ink/40 bg-warning-ink/10 px-4 py-2 text-[11px] font-bold uppercase tracking-widest text-warning-ink">
                <Flame className="w-4 h-4 shrink-0" aria-hidden />
                {t(
                  'games.sketchix.room.hardcore_hint',
                  "Hardcore : l'image est déformée, devine ce qu'elle cache.",
                )}
              </p>
            )}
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
                  : settings.mode === 'free'
                    ? // Pas d'IA en gratuit : on attend les dessins des autres.
                      t('games.sketchix.room.collecting', 'Les dessins arrivent…')
                    : t('games.sketchix.room.judging', 'L’IA regarde les dessins…')}
              </p>
            )}
          </div>
          <SketchCanvas ref={canvasRef} locked={locked} />
        </div>
      )}

      {/* Galerie de vote (mode gratuit) : le canvas est démonté ici, le dessin
          est déjà parti pendant `scoring`. */}
      {state === 'voting' && round && (
        <SketchixVote
          round={round}
          players={players}
          myId={myId}
          myVote={gs.my_vote ?? null}
          serverNow={serverNow}
          onVote={(cid) => sendAction('vote', { cid })}
        />
      )}

      {(state === 'results' || state === 'final') && round && (
        <SketchixResults
          state={state}
          mode={settings.mode}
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
