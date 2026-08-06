import React, { useState } from 'react';
import { useParams } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import useSocket from '../../hooks/useSocket';
import {
  X,
  Trophy,
  Frown,
  Check,
  Copy,
  Radio,
  Search,
  RotateCcw,
  Eye,
  Send,
  Crosshair,
} from 'lucide-react';
import { QuizWhoLobbyPanel } from './components/QuizWhoLobbyPanel';
import { QuizWhoTurnControls } from './components/QuizWhoTurnControls';

interface QCard {
  id: string;
  title: string;
  image?: string;
}
interface QQ {
  attr: string;
  label: string;
}
interface QPlayer {
  num: number;
  name: string;
  is_host?: boolean;
}
interface QAns {
  by: number;
  name?: string;
  label: string;
  answer: string;
}
interface QMsg {
  user: string;
  text: string;
  is_system?: boolean;
}
interface QPending {
  by: number;
  name: string;
  text: string;
}

const panel =
  'rounded-[1.75rem] border-2 border-surface-text/5 bg-surface-card/80 backdrop-blur-xl shadow-2xl';

const QuizWhoDuelArenaPage: React.FC = () => {
  const { t } = useTranslation();
  const { roomCode = '' } = useParams();
  const { gameState, connected, sendAction } = useSocket(roomCode, 'quizwho');
  const [name, setName] = useState('');
  const [chat, setChat] = useState('');
  const [customQ, setCustomQ] = useState('');
  const [copied, setCopied] = useState(false);

  const gs = (gameState || {}) as Record<string, unknown>;
  const state = (gs.state as string) || 'lobby';
  const board = (gs.board as QCard[]) || [];
  const questions = (gs.questions as QQ[]) || [];
  const players = (gs.players as QPlayer[]) || [];
  const lastAnswer = (gs.last_answer as QAns) || null;
  const winner = (gs.winner as number) || null;
  const messages = (gs.messages as QMsg[]) || [];
  const mediaType = (gs.media_type as string) || 'Character';
  const difficulty = (gs.difficulty as string) || 'Normal';
  const myNum = (gs.your_num as number) || 0;
  const isHost = !!gs.is_host;
  const mySecretId = gs.your_secret_id as string | undefined;
  const mySecretTitle = gs.your_secret_title as string | undefined;
  const eliminated = new Set((gs.your_eliminated as string[]) || []);
  const yourTurn = !!gs.your_turn;
  const youWon = !!gs.you_won;
  const opponentJoined = !!gs.opponent_joined;
  const pending = (gs.pending as QPending) || null;
  const awaitingMyAnswer = !!gs.awaiting_my_answer;
  const code = (roomCode || '').toUpperCase();

  if (!connected) {
    return (
      <div className="min-h-[60vh] grid place-items-center">
        <div className="flex flex-col items-center gap-4 text-teal-300">
          <Radio className="w-12 h-12 animate-pulse" />
          <p className="font-black uppercase tracking-[0.4em] animate-pulse">
            {t('games.quiz_who.connecting', 'Connexion au duel…')}
          </p>
        </div>
      </div>
    );
  }

  const copyCode = () => {
    navigator.clipboard?.writeText(code);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  };
  const submitName = () => {
    if (name.trim()) sendAction('set_name', { name: name.trim() });
  };
  const applySettings = (patch: Record<string, unknown>) =>
    sendAction('set_settings', { media_type: mediaType, difficulty, ...patch });
  const ask = (attr: string) => {
    if (yourTurn) sendAction('ask', { attribute: attr });
  };
  const askCustom = (e: React.FormEvent) => {
    e.preventDefault();
    if (yourTurn && customQ.trim()) {
      sendAction('ask_custom', { text: customQ.trim() });
      setCustomQ('');
    }
  };
  const answerCustom = (a: string) => sendAction('answer_custom', { answer: a });
  const guess = (id: string) => {
    if (yourTurn && !eliminated.has(id)) sendAction('guess', { guess_id: id });
  };
  const toggle = (id: string) => {
    if (myNum > 0) sendAction('toggle_card', { card_id: id });
  };
  const sendChat = (e: React.FormEvent) => {
    e.preventDefault();
    if (chat.trim()) {
      sendAction('chat', { message: chat.trim() });
      setChat('');
    }
  };

  const opponent = players.find((p) => p.num !== myNum && p.num > 0);
  const remaining = board.filter((b) => !eliminated.has(b.id)).length;
  const isSpectator = myNum === 0;

  // ── Banner ──────────────────────────────────────────────────────────────
  const banner = (
    <div className="relative overflow-hidden rounded-[2rem] border-2 border-teal-500/30 bg-gradient-to-br from-teal-950/50 via-[#0d0f17] to-[#0d0f17] p-5 sm:p-7 mb-6 shadow-[0_0_60px_-15px_rgba(20,184,166,0.4)]">
      <div className="absolute -right-10 -top-10 w-40 h-40 bg-teal-500/20 blur-[80px] rounded-full pointer-events-none" />
      <div className="relative flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2 text-[10px] font-black uppercase tracking-[0.4em] text-teal-300 mb-2">
            <Search className="w-4 h-4" /> {t('games.quiz_who.kicker', 'Qui est-ce ? · Duel')}
          </div>
          <div className="flex items-center gap-3">
            <h1 className="text-3xl sm:text-5xl font-black italic manga-font uppercase tracking-tighter text-surface-text leading-none">
              {t('games.quiz_who.duel', 'Duel')}
            </h1>
            <button
              onClick={copyCode}
              title={t('games.quiz_who.copy_code', 'Copier le code')}
              className="group inline-flex items-center gap-2 rounded-xl border-2 border-teal-500/40 bg-teal-500/10 hover:bg-teal-500/20 px-3.5 py-1.5 transition-all"
            >
              <span className="text-xl sm:text-2xl font-black tracking-[0.25em] text-teal-200 font-mono">
                {code}
              </span>
              {copied ? (
                <Check className="w-4 h-4 text-green-400" />
              ) : (
                <Copy className="w-4 h-4 text-teal-300 opacity-60 group-hover:opacity-100" />
              )}
            </button>
          </div>
        </div>
        {state === 'playing' && !winner && (
          <div
            className={`px-4 py-2 rounded-2xl font-black uppercase tracking-widest text-sm ${yourTurn ? 'bg-green-500/20 text-green-300' : 'bg-surface-text/10 text-surface-muted'}`}
          >
            {isSpectator
              ? t('games.quiz_who.status_spectator', 'Spectateur')
              : yourTurn
                ? t('games.quiz_who.status_your_turn', 'À toi de jouer')
                : t('games.quiz_who.status_opponent_turn', "Tour de l'adversaire…")}
          </div>
        )}
      </div>
    </div>
  );

  // ── LOBBY ───────────────────────────────────────────────────────────────
  if (state === 'lobby') {
    return (
      <div className="max-w-3xl mx-auto px-4 sm:px-6 py-8">
        {banner}
        <QuizWhoLobbyPanel
          panel={panel}
          name={name}
          onNameChange={setName}
          onSubmitName={submitName}
          players={players}
          myNum={myNum}
          isHost={isHost}
          isSpectator={isSpectator}
          mediaType={mediaType}
          difficulty={difficulty}
          onApplySettings={applySettings}
          opponentJoined={opponentJoined}
          code={code}
          onStart={() => sendAction('start_game')}
        />
      </div>
    );
  }

  // ── ENDED ───────────────────────────────────────────────────────────────
  if (state === 'ended') {
    const winnerName =
      players.find((p) => p.num === winner)?.name ||
      t('games.quiz_who.player_n', { defaultValue: 'Joueur {{num}}', num: winner });
    return (
      <div className="max-w-lg mx-auto px-6 py-16 text-center">
        {youWon ? (
          <>
            <Trophy className="w-20 h-20 text-yellow-400 mx-auto mb-6 animate-bounce" />
            <h1 className="text-4xl font-black italic uppercase mb-2 text-surface-text">
              {t('games.quiz_who.victory', 'Victoire !')}
            </h1>
            <p className="text-surface-muted">
              {t('games.quiz_who.victory_desc', 'Tu as démasqué le perso adverse en premier.')}
            </p>
          </>
        ) : isSpectator ? (
          <>
            <Search className="w-20 h-20 text-teal-300 mx-auto mb-6" />
            <h1 className="text-4xl font-black italic uppercase mb-2 text-surface-text">
              {t('games.quiz_who.x_wins', { defaultValue: '{{name}} gagne', name: winnerName })}
            </h1>
          </>
        ) : (
          <>
            <Frown className="w-20 h-20 text-surface-muted mx-auto mb-6" />
            <h1 className="text-4xl font-black italic uppercase mb-2 text-surface-text">
              {t('games.quiz_who.defeat', 'Perdu…')}
            </h1>
            <p className="text-surface-muted">
              {t('games.quiz_who.defeat_desc', "L'adversaire a trouvé ton perso avant toi.")}
            </p>
          </>
        )}
        {isHost && (
          <button
            onClick={() => sendAction('back_to_lobby')}
            className="mt-8 inline-flex items-center gap-2 bg-teal-500 hover:bg-teal-400 text-white font-black italic uppercase tracking-widest px-8 py-4 rounded-2xl transition-all"
          >
            <RotateCcw className="w-5 h-5" /> {t('games.quiz_who.replay', 'Rejouer')}
          </button>
        )}
      </div>
    );
  }

  // ── PLAYING ─────────────────────────────────────────────────────────────
  const answerCard = lastAnswer && (
    <div
      className={`rounded-2xl border-2 p-4 ${lastAnswer.answer === 'OUI' ? 'border-green-500/40 bg-green-500/10' : lastAnswer.answer === 'NON' ? 'border-red-500/40 bg-red-500/10' : 'border-surface-text/20 bg-surface-text/5'}`}
    >
      <p className="text-[10px] font-black uppercase tracking-widest opacity-50 mb-1">
        {lastAnswer.by === myNum
          ? t('games.quiz_who.you', 'Toi')
          : opponent?.name || t('games.quiz_who.opponent', 'Adversaire')}{' '}
        ·{' '}
        {lastAnswer.answer === 'RATÉ' || lastAnswer.answer === 'GAGNÉ'
          ? t('games.quiz_who.label_accusation', 'accusation')
          : t('games.quiz_who.label_question', 'question')}
      </p>
      <p className="text-[11px] font-bold opacity-70 mb-1">{lastAnswer.label}</p>
      <p className="flex items-center gap-2 font-black italic uppercase text-sm text-surface-text">
        {lastAnswer.answer === 'OUI' && <Check className="w-4 h-4 text-green-400" />}
        {lastAnswer.answer === 'NON' && <X className="w-4 h-4 text-red-400" />}
        {lastAnswer.answer}
      </p>
    </div>
  );

  return (
    <div className="max-w-[1500px] mx-auto px-4 sm:px-6 py-8">
      {banner}
      <div className="flex flex-wrap items-center gap-4 mb-5">
        {mySecretId && !isSpectator && (
          <div className="flex items-center gap-3 rounded-2xl border-2 border-teal-400/40 bg-teal-400/5 p-2.5 pr-5">
            {board.find((b) => b.id === mySecretId)?.image ? (
              <img
                src={board.find((b) => b.id === mySecretId)?.image}
                alt=""
                className="w-11 h-14 object-cover rounded-lg"
              />
            ) : (
              <div className="w-11 h-14 rounded-lg bg-surface-text/10 grid place-items-center">
                <Eye className="w-5 h-5 text-surface-muted" />
              </div>
            )}
            <div>
              <p className="text-[10px] font-black uppercase tracking-widest text-teal-300">
                {t('games.quiz_who.your_secret', 'Ton perso secret')}
              </p>
              <p className="font-black text-surface-text">{mySecretTitle}</p>
            </div>
          </div>
        )}
        <div className={`ml-auto flex items-center gap-2 px-4 py-2 rounded-2xl ${panel}`}>
          <span className="text-[11px] font-black uppercase tracking-widest text-surface-muted">
            {t('games.quiz_who.remaining', 'Restants')}
          </span>
          <span className="text-2xl font-black tabular-nums text-teal-300">{remaining}</span>
        </div>
      </div>

      {/* Full board — all 16 portraits visible at once */}
      <div className="grid grid-cols-4 sm:grid-cols-6 lg:grid-cols-8 gap-2 sm:gap-3">
        {board.map((c) => {
          const out = eliminated.has(c.id);
          const canAccuse = yourTurn && !out && !isSpectator && !pending;
          return (
            <div
              key={c.id}
              className={`relative group aspect-[3/4] rounded-xl overflow-hidden border-2 transition-all ${out ? 'border-red-500/30' : 'border-surface-text/10 hover:border-surface-text/25'}`}
            >
              <button
                onClick={() => toggle(c.id)}
                disabled={isSpectator}
                title={
                  isSpectator
                    ? c.title
                    : out
                      ? t('games.quiz_who.restore', 'Rétablir')
                      : t('games.quiz_who.cross_out', 'Barrer')
                }
                className="absolute inset-0 w-full h-full cursor-pointer disabled:cursor-default"
              >
                {c.image ? (
                  <img
                    src={c.image}
                    alt={c.title}
                    loading="lazy"
                    className={`w-full h-full object-cover transition-all ${out ? 'grayscale opacity-25' : ''}`}
                  />
                ) : (
                  <div className="w-full h-full grid place-items-center bg-black/40 text-surface-muted text-[10px] p-1 text-center">
                    {c.title}
                  </div>
                )}
                <span className="absolute bottom-0 inset-x-0 bg-gradient-to-t from-black/90 to-transparent p-1 pt-4">
                  <span className="block text-[9px] font-black uppercase text-surface-text truncate text-left leading-tight">
                    {c.title}
                  </span>
                </span>
              </button>
              {out && (
                <span className="absolute inset-0 grid place-items-center pointer-events-none">
                  <X className="w-8 h-8 text-red-500" strokeWidth={3} />
                </span>
              )}
              {canAccuse && (
                <button
                  onClick={() => guess(c.id)}
                  title={t('games.quiz_who.accuse_title', {
                    defaultValue: 'Accuser : {{name}}',
                    name: c.title,
                  })}
                  className="absolute top-1 right-1 w-7 h-7 rounded-lg bg-teal-500 hover:bg-teal-400 text-white grid place-items-center opacity-0 group-hover:opacity-100 focus:opacity-100 transition-opacity shadow-lg"
                >
                  <Crosshair className="w-4 h-4" />
                </button>
              )}
            </div>
          );
        })}
      </div>

      {/* Controls */}
      <div className="grid lg:grid-cols-3 gap-4 mt-5">
        <QuizWhoTurnControls
          panel={panel}
          awaitingMyAnswer={awaitingMyAnswer}
          pending={pending}
          isSpectator={isSpectator}
          yourTurn={yourTurn}
          questions={questions}
          customQ={customQ}
          onCustomQChange={setCustomQ}
          onAsk={ask}
          onAskCustom={askCustom}
          onAnswerCustom={answerCustom}
          opponentName={opponent?.name}
          answerCard={answerCard}
        />

        {/* Journal / chat */}
        <div className={`${panel} p-4 flex flex-col`}>
          <h3 className="text-[10px] font-black uppercase opacity-40 mb-2 tracking-[0.25em]">
            {t('games.quiz_who.journal', 'Journal')}
          </h3>
          <div className="flex-grow bg-black/40 rounded-xl p-3 mb-2 max-h-40 min-h-[100px] overflow-y-auto border border-surface-text/5 custom-scrollbar">
            {messages.length === 0 && (
              <p className="text-center py-4 opacity-20 italic text-[11px]">—</p>
            )}
            {messages.map((m, i) => (
              <p key={i} className="text-[11px] mb-1">
                {m.is_system ? (
                  <span className="text-teal-300/60 italic">{m.text}</span>
                ) : (
                  <>
                    <span className="text-teal-300/70 font-bold">{m.user}&gt; </span>
                    <span className="text-surface-text/80">{m.text}</span>
                  </>
                )}
              </p>
            ))}
          </div>
          {!isSpectator && (
            <form onSubmit={sendChat} className="flex gap-2">
              <input
                value={chat}
                onChange={(e) => setChat(e.target.value)}
                placeholder={t('games.quiz_who.message_placeholder', 'Message…')}
                maxLength={120}
                aria-label={t('games.quiz_who.message_aria', 'Message')}
                className="flex-grow min-w-0 p-2 rounded-lg bg-surface-text/[0.04] border-2 border-surface-text/10 focus:border-teal-400 outline-none text-surface-text placeholder:text-surface-muted text-xs"
              />
              <button
                type="submit"
                className="px-2.5 rounded-lg bg-teal-500 hover:bg-teal-400 text-white"
              >
                <Send className="w-4 h-4" />
              </button>
            </form>
          )}
        </div>
      </div>
    </div>
  );
};

export default QuizWhoDuelArenaPage;
