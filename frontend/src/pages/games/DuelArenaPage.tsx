import React from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { useAuthStore } from '../../store/authStore';
import { AnimatedPage } from '../../components/ui/AnimatedPage';
import { motion, AnimatePresence } from 'framer-motion';
import { useTranslation } from 'react-i18next';
import { Sword, User, Zap, Trophy, Timer, XCircle, Users, Radio } from 'lucide-react';
import { wsSubprotocols } from '../../utils/wsAuth';
// Shapes pushed over the duel WebSocket (snake_case, distinct from the generic
// turn-based DuelGameState in src/types).
interface DuelGameState {
  player1: string;
  player2?: string;
  secret_title: string;
  media_type: string;
}

interface DuelLog {
  type: string;
  player: string;
  winner: string;
  score: number;
}

const DuelArenaPage: React.FC = () => {
  const { t } = useTranslation();
  const { roomCode } = useParams<{ roomCode: string }>();
  const navigate = useNavigate();
  const { user } = useAuthStore();
  const [socket, setSocket] = React.useState<WebSocket | null>(null);
  const [gameState, setGameState] = React.useState<DuelGameState | null>(null);
  const [guess, setGuess] = React.useState('');
  const [logs, setLogs] = React.useState<DuelLog[]>([]);
  const [winner, setWinner] = React.useState<string | null>(null);

  React.useEffect(() => {
    if (!roomCode) return;
    let isMounted = true;
    const initSocket = async () => {
      const protocol = window.location.protocol === 'https:' ? 'wss' : 'ws';
      const wsUrl = `${protocol}://${window.location.host}/ws/duel/${roomCode}/`;
      // Le serveur ferme un duel anonyme : le jeton Firebase part en
      // sous-protocole (jamais dans l'URL).
      const protocols = await wsSubprotocols();
      if (!isMounted) return;
      const ws = protocols ? new WebSocket(wsUrl, protocols) : new WebSocket(wsUrl);

      ws.onmessage = (event) => {
        const data = JSON.parse(event.data);
        if (data.type === 'duel_state') {
          setGameState(data);
        } else if (data.type === 'opponent_guess') {
          setLogs((prev) => [{ type: 'guess', ...data }, ...prev.slice(0, 4)]);
        } else if (data.type === 'duel_finished') {
          setWinner(data.winner);
          setLogs((prev) => [{ type: 'win', ...data }, ...prev]);
        }
      };

      ws.onclose = () => {
        // Optionnel : gérer la déconnexion
      };

      if (isMounted) {
        setSocket(ws);
      }
    };

    initSocket();
    return () => {
      isMounted = false;
      // socket?.close() est géré par la fermeture de ws dans le cleanup
    };
  }, [roomCode]);

  const handleGuess = (e: React.FormEvent) => {
    e.preventDefault();
    if (!guess.trim() || !socket || winner) return;
    socket.send(JSON.stringify({ type: 'guess', guess }));
    setGuess('');
  };

  if (!gameState)
    return (
      <div className="min-h-screen bg-surface-bg flex items-center justify-center">
        <motion.div
          animate={{ rotate: 360 }}
          transition={{ duration: 2, repeat: Infinity, ease: 'linear' }}
          className="w-12 h-12 border-4 border-shu border-t-transparent rounded-full"
        />
      </div>
    );

  const isWaiting = !gameState.player2;

  return (
    <AnimatedPage>
      <div className="min-h-screen bg-surface-bg text-surface-text">
        <div className="max-w-6xl mx-auto px-4 sm:px-6 py-12">
          <header className="flex justify-between items-center mb-12">
            <div className="flex items-center gap-4">
              <div className="p-3 rounded-2xl border border-warning-ink/30 bg-[#FDB913]/10">
                <Timer size={24} className="text-warning-ink" />
              </div>
              <div>
                <div className="text-surface-muted text-[10px] font-black uppercase tracking-widest">
                  {t('games.duel.room_code', 'Salon Code')}
                </div>
                <div className="text-2xl font-mono font-black tracking-widest text-warning-ink">
                  {roomCode}
                </div>
              </div>
            </div>

            <button
              onClick={() => navigate('/game/duel/lobby/')}
              className="text-surface-muted hover:text-surface-text transition-colors flex items-center gap-2 font-bold uppercase text-xs tracking-widest bg-transparent border-none cursor-pointer"
            >
              <XCircle size={18} /> {t('games.duel.quit', 'Quitter')}
            </button>
          </header>

          <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
            {/* Players Header */}
            <div className="lg:col-span-2 space-y-8">
              <div className="flex items-center justify-center gap-8 md:gap-16">
                {/* Player 1 — camp A (shu) */}
                <div className="text-center">
                  <div
                    className={`w-24 h-24 md:w-32 md:h-32 rounded-full border-4 ${user?.username === gameState.player1 ? 'border-shu' : 'border-surface-text/15'} p-2 mb-4 relative`}
                  >
                    <div className="w-full h-full bg-surface-card rounded-full flex items-center justify-center">
                      <User size={48} className="text-surface-muted/50" />
                    </div>
                    <div className="absolute -bottom-2 left-1/2 -translate-x-1/2 bg-shu text-on-accent px-3 py-1 rounded-full text-[10px] font-black uppercase italic">
                      P1
                    </div>
                  </div>
                  <div className="font-black italic uppercase text-lg">{gameState.player1}</div>
                </div>

                <div className="text-4xl font-black italic text-accent-ink animate-pulse mt-[-40px]">
                  VS
                </div>

                {/* Player 2 — camp B (papier) */}
                <div className="text-center">
                  <div
                    className={`w-24 h-24 md:w-32 md:h-32 rounded-full border-4 ${user?.username === gameState.player2 ? 'border-surface-text' : gameState.player2 ? 'border-surface-text/15' : 'border-dashed border-surface-text/20'} p-2 mb-4 relative`}
                  >
                    <div className="w-full h-full bg-surface-card rounded-full flex items-center justify-center">
                      {gameState.player2 ? (
                        <User size={48} className="text-surface-muted/50" />
                      ) : (
                        <Zap size={32} className="text-surface-muted/30 animate-pulse" />
                      )}
                    </div>
                    <div className="absolute -bottom-2 left-1/2 -translate-x-1/2 bg-surface-text text-surface-bg px-3 py-1 rounded-full text-[10px] font-black uppercase italic">
                      P2
                    </div>
                  </div>
                  <div className="font-black italic uppercase text-lg">
                    {gameState.player2 || t('games.duel.waiting_short', 'Attente...')}
                  </div>
                </div>
              </div>

              {isWaiting ? (
                <div className="rounded-2xl border-2 border-dashed border-warning-ink/30 bg-[#FDB913]/[0.05] p-12 text-center">
                  <motion.div
                    animate={{ scale: [1, 1.1, 1] }}
                    transition={{ duration: 2, repeat: Infinity }}
                    className="text-warning-ink mb-4 flex justify-center"
                  >
                    <Users size={64} />
                  </motion.div>
                  <h3 className="font-manga text-2xl font-black italic uppercase mb-2">
                    {t('games.duel.waiting_opponent', "En attente d'un adversaire")}
                  </h3>
                  <p className="text-surface-muted font-bold uppercase tracking-widest text-xs">
                    {t('games.duel.share_code_1', 'Partagez le code')}{' '}
                    <span className="text-warning-ink">{roomCode}</span>{' '}
                    {t('games.duel.share_code_2', 'pour inviter un ami')}
                  </p>
                </div>
              ) : (
                <div className="space-y-8">
                  {/* Duel Feedback Visualizer */}
                  <div className="aspect-video rounded-2xl border border-surface-text/10 bg-surface-card relative overflow-hidden flex items-center justify-center p-12 text-center">
                    <div
                      className="explore-halftone absolute inset-0 pointer-events-none"
                      aria-hidden
                    />

                    <AnimatePresence mode="wait">
                      {winner ? (
                        <motion.div
                          initial={{ scale: 0.5, opacity: 0 }}
                          animate={{ scale: 1, opacity: 1 }}
                          className="relative z-10"
                        >
                          <Trophy size={80} className="text-warning-ink mx-auto mb-6" />
                          <h2 className="font-manga text-5xl font-black italic uppercase mb-2">
                            {winner === user?.username
                              ? t('games.duel.victory', 'VICTOIRE !')
                              : t('games.duel.defeat', 'DÉFAITE')}
                          </h2>
                          <p className="text-surface-muted font-bold uppercase tracking-widest">
                            {t('games.duel.title_was', 'Le titre était :')}{' '}
                            <span className="text-warning-ink">
                              {gameState.secret_title || 'REDACTED'}
                            </span>
                          </p>
                          <button
                            onClick={() => navigate('/game/duel/lobby/')}
                            className="mt-8 bg-surface-text text-surface-bg px-8 py-3 rounded-xl font-manga font-black italic uppercase tracking-widest hover:bg-shu hover:text-on-accent transition-colors border-none cursor-pointer"
                          >
                            {t('games.duel.back_to_lobby', 'Retour au Lobby')}
                          </button>
                        </motion.div>
                      ) : (
                        <motion.div
                          initial={{ opacity: 0 }}
                          animate={{ opacity: 1 }}
                          className="relative z-10"
                        >
                          <Sword
                            size={64}
                            className="text-accent-ink mx-auto mb-6 animate-bounce"
                          />
                          <h3 className="font-manga text-3xl font-black italic uppercase mb-4">
                            {t('games.duel.in_progress', 'Duel en cours !')}
                          </h3>
                          <p className="text-surface-muted uppercase font-bold tracking-widest text-sm">
                            {t('games.duel.guess_before', {
                              defaultValue: "Devinez l'œuvre {{mediaType}} avant l'adversaire",
                              mediaType: gameState.media_type,
                            })}
                          </p>
                        </motion.div>
                      )}
                    </AnimatePresence>
                  </div>

                  {/* Input Form */}
                  {!winner && (
                    <form onSubmit={handleGuess} className="relative group">
                      <input
                        type="text"
                        value={guess}
                        onChange={(e) => setGuess(e.target.value)}
                        placeholder={t('games.duel.answer_placeholder', 'VOTRE RÉPONSE...')}
                        aria-label={t('games.duel.answer_aria', 'Votre réponse')}
                        className="w-full bg-surface-card border border-surface-text/15 rounded-xl px-6 py-5 focus:border-warning-ink outline-none transition-colors font-bold tracking-widest uppercase text-surface-text placeholder:text-surface-muted"
                      />
                      <button
                        type="submit"
                        className="absolute right-4 top-1/2 -translate-y-1/2 bg-shu hover:bg-shu-bright text-on-accent px-8 py-3 rounded-lg font-manga font-black italic uppercase tracking-widest transition-colors flex items-center gap-2 border-none cursor-pointer focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-warning-ink"
                      >
                        {t('games.duel.send', 'ENVOYER')} <Zap size={16} fill="currentColor" />
                      </button>
                    </form>
                  )}
                </div>
              )}
            </div>

            {/* Duel Logs / Sidebar */}
            <div className="rounded-2xl border border-surface-text/10 bg-surface-card p-8 h-fit">
              <h3 className="font-manga text-xl font-black italic uppercase mb-8 flex items-center gap-3">
                <Radio size={20} className="text-accent-ink" />
                {t('games.duel.combat_feed', 'Flux de combat')}
              </h3>

              <div className="space-y-4">
                {logs.length > 0 ? (
                  logs.map((log, i) => (
                    <motion.div
                      initial={{ opacity: 0, x: 20 }}
                      animate={{ opacity: 1, x: 0 }}
                      key={i}
                      className={`p-4 rounded-xl border-l-4 ${log.type === 'win' ? 'bg-[#FDB913]/10 border-warning-ink' : 'bg-surface-bg border-surface-text/20'} text-xs font-bold uppercase tracking-widest`}
                    >
                      {log.type === 'win' ? (
                        <div className="flex items-center gap-2 text-warning-ink">
                          <Trophy size={14} />{' '}
                          {t('games.duel.won_duel', {
                            defaultValue: '{{name}} a remporté le duel !',
                            name: log.winner,
                          })}
                        </div>
                      ) : (
                        <div className="text-surface-muted">
                          <span className="text-warning-ink">@{log.player}</span>{' '}
                          {t('games.duel.attempted_attack', 'a tenté une attaque :')}{' '}
                          <span className="text-surface-text">{log.score}%</span>
                        </div>
                      )}
                    </motion.div>
                  ))
                ) : (
                  <div className="text-center py-12 text-surface-muted uppercase font-black italic tracking-widest text-xs">
                    {t('games.duel.waiting_actions', "En attente d'actions...")}
                  </div>
                )}
              </div>
            </div>
          </div>
        </div>
      </div>
    </AnimatedPage>
  );
};

export default DuelArenaPage;
