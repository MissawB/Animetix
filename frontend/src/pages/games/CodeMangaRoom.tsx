import React, { useState } from 'react';
import { useParams } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import useSocket from '../../hooks/useSocket';
import { Users, Send, Crown, Copy, Check, Eye, KeyRound, Radio, Shield } from 'lucide-react';
import { CodeMangaBoard } from './components/CodeMangaBoard';
import { CodeMangaLobbySetup } from './components/CodeMangaLobbySetup';

import type { CCard, CClue, CMsg, CPlayer } from './components/codeMangaTypes';

const CodeMangaRoom: React.FC = () => {
  const { t } = useTranslation();
  const { roomCode } = useParams<{ roomCode: string }>();
  const { gameState, connected, sendAction } = useSocket(roomCode, 'codemanga');
  const [name, setName] = useState('');
  const [chat, setChat] = useState('');
  const [clueWord, setClueWord] = useState('');
  const [clueNum, setClueNum] = useState(2);
  const [copied, setCopied] = useState(false);

  // Partagé par le panneau d'équipes et par le plateau : d'où sa place ici,
  // alors que les catégories et les difficultés sont parties avec l'écran de
  // préparation, seul endroit qui s'en servait.
  const TEAM_LABEL: Record<string, string> = {
    blue: t('games.codemanga.room.team_blue', 'Bleue'),
    red: t('games.codemanga.room.team_red', 'Rouge'),
  };

  const gs = (gameState || {}) as Record<string, unknown>;
  const state = (gs.state as string) || 'lobby';
  const grid = (gs.grid as CCard[]) || [];
  const players = (gs.players as CPlayer[]) || [];
  const turn = (gs.turn as string) || 'blue';
  const blueScore = (gs.blue_score as number) || 0;
  const redScore = (gs.red_score as number) || 0;
  const winner = gs.winner as string | null;
  const clue = (gs.clue as CClue) || null;
  const messages = (gs.messages as CMsg[]) || [];
  const categories = (gs.categories as string[]) || ['Anime'];
  const difficulty = (gs.difficulty as string) || 'Normal';
  const myId = (gs.my_id as string) || (gs.myId as string) || '';
  const myTeam = (gs.my_team as string) || null;
  const myRole = (gs.my_role as string) || null;
  const me = players.find((p) => p.id === myId);
  const isHost = !!me?.is_host;
  const code = (roomCode || '').toUpperCase();

  if (!connected) {
    return (
      <div className="min-h-[60vh] grid place-items-center">
        <div className="flex flex-col items-center gap-4 text-indigo-400">
          <Radio className="w-12 h-12 animate-pulse" />
          <p className="font-black uppercase tracking-[0.4em] animate-pulse">
            {t('games.codemanga.room.connecting', 'Connexion au réseau…')}
          </p>
        </div>
      </div>
    );
  }

  const setPlayer = (patch: Record<string, unknown>) =>
    sendAction('set_player', {
      name: name.trim() || me?.name || '',
      team: myTeam,
      role: myRole,
      ...patch,
    });
  const submitName = () => {
    if (name.trim()) setPlayer({});
  };
  const copyCode = () => {
    navigator.clipboard?.writeText(code);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  };
  const sendChat = (e: React.FormEvent) => {
    e.preventDefault();
    if (chat.trim()) {
      sendAction('chat', { message: chat.trim() });
      setChat('');
    }
  };
  const giveClue = (e: React.FormEvent) => {
    e.preventDefault();
    if (clueWord.trim()) {
      sendAction('give_clue', { word: clueWord.trim(), number: clueNum });
      setClueWord('');
    }
  };
  const toggleCategory = (key: string) => {
    const next = categories.includes(key)
      ? categories.filter((c) => c !== key)
      : [...categories, key];
    if (next.length) sendAction('set_categories', { categories: next });
  };

  // Team composition helpers.
  const byTeamRole = (team: string, role: string) =>
    players.filter((p) => p.team === team && p.role === role);
  const teamReady = (team: string) =>
    byTeamRole(team, 'spymaster').length >= 1 && byTeamRole(team, 'operative').length >= 1;
  const canStart = teamReady('blue') && teamReady('red');

  const isMyTurn = myTeam === turn && !winner;
  const iAmClueGiver = state === 'playing' && myRole === 'spymaster' && isMyTurn && !clue;
  const iCanGuess = state === 'playing' && myRole === 'operative' && isMyTurn && !!clue;

  const clickCard = (i: number) => {
    if (iCanGuess && !grid[i].revealed) sendAction('click_card', { index: i });
  };

  const panel =
    'rounded-[1.75rem] border-2 border-surface-text/5 bg-surface-card/80 backdrop-blur-xl shadow-2xl';

  return (
    <div className="max-w-[1600px] mx-auto px-4 sm:px-6 py-8">
      {/* Banner */}
      <div className="relative overflow-hidden rounded-[2.25rem] border-2 border-indigo-500/30 bg-gradient-to-br from-indigo-950/50 via-[#0d0f17] to-[#0d0f17] p-6 sm:p-8 mb-6 shadow-[0_0_60px_-15px_rgba(99,102,241,0.4)]">
        <div className="absolute -right-10 -top-10 w-48 h-48 bg-indigo-600/20 blur-[80px] rounded-full pointer-events-none" />
        <div className="relative flex flex-wrap items-center justify-between gap-4">
          <div>
            <div className="flex items-center gap-2 text-[10px] font-black uppercase tracking-[0.4em] text-indigo-400 mb-2">
              <KeyRound className="w-4 h-4" />{' '}
              {t('games.codemanga.room.badge', 'Code Manga · Décryptage')}
            </div>
            <div className="flex items-center gap-4">
              <h1 className="text-4xl sm:text-6xl font-black italic manga-font uppercase tracking-tighter text-surface-text leading-none">
                Code Manga
              </h1>
              <button
                onClick={copyCode}
                title={t('games.codemanga.room.copy_code_title', 'Copier le code')}
                className="group inline-flex items-center gap-2 rounded-xl border-2 border-indigo-500/40 bg-indigo-500/10 hover:bg-indigo-500/20 px-4 py-2 transition-all"
              >
                <span className="text-2xl sm:text-3xl font-black tracking-[0.25em] text-indigo-300 font-mono">
                  {code}
                </span>
                {copied ? (
                  <Check className="w-5 h-5 text-green-400" />
                ) : (
                  <Copy className="w-4 h-4 text-indigo-300 opacity-60 group-hover:opacity-100" />
                )}
              </button>
            </div>
          </div>
          {/* Scoreboard */}
          <div className="flex items-center gap-3">
            <div
              className={`px-4 py-2 rounded-2xl border-2 ${turn === 'blue' && !winner && state === 'playing' ? 'border-blue-400 bg-blue-500/20' : 'border-blue-500/20 bg-blue-500/5'}`}
            >
              <p className="text-[9px] font-black uppercase tracking-widest text-blue-300/70">
                {t('games.codemanga.room.team_blue', 'Bleue')}
              </p>
              <p className="text-2xl font-black text-blue-300 tabular-nums leading-none">
                {blueScore}
                <span className="text-sm text-blue-300/40">/9</span>
              </p>
            </div>
            <div
              className={`px-4 py-2 rounded-2xl border-2 ${turn === 'red' && !winner && state === 'playing' ? 'border-red-400 bg-red-500/20' : 'border-red-500/20 bg-red-500/5'}`}
            >
              <p className="text-[9px] font-black uppercase tracking-widest text-red-300/70">
                {t('games.codemanga.room.team_red', 'Rouge')}
              </p>
              <p className="text-2xl font-black text-red-300 tabular-nums leading-none">
                {redScore}
                <span className="text-sm text-red-300/40">/8</span>
              </p>
            </div>
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-5 gap-5">
        {/* Left: teams / players */}
        <div className={`${panel} p-5 lg:col-span-1 h-fit space-y-5`}>
          <div>
            <p className="text-[10px] font-black uppercase tracking-[0.25em] text-indigo-300/70 mb-2">
              {t('games.codemanga.room.nickname_label', 'Ton pseudo')}{' '}
              {me?.name ? `· ${me.name}` : ''}
            </p>
            <div className="flex gap-2">
              <input
                value={name}
                onChange={(e) => setName(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter') submitName();
                }}
                placeholder={t('games.codemanga.room.nickname_placeholder', 'Pseudo…')}
                maxLength={20}
                aria-label={t('games.codemanga.room.nickname_aria', 'Pseudo')}
                className="flex-grow min-w-0 p-2.5 rounded-xl bg-surface-text/[0.04] border-2 border-surface-text/10 focus:border-indigo-400 outline-none font-bold text-surface-text placeholder:text-surface-muted text-sm"
              />
              <button
                onClick={submitName}
                className="px-3 rounded-xl bg-indigo-500 hover:bg-indigo-400 text-white font-black text-xs uppercase"
              >
                {t('games.codemanga.room.ok_button', 'OK')}
              </button>
            </div>
          </div>

          {(['blue', 'red'] as const).map((team) => (
            <div
              key={team}
              className={`rounded-2xl border-2 p-3 ${team === 'blue' ? 'border-blue-500/30 bg-blue-500/5' : 'border-red-500/30 bg-red-500/5'}`}
            >
              <p
                className={`text-xs font-black uppercase tracking-widest mb-2.5 ${team === 'blue' ? 'text-blue-300' : 'text-red-300'}`}
              >
                {t('games.codemanga.room.team_title', {
                  defaultValue: 'Équipe {{name}}',
                  name: TEAM_LABEL[team],
                })}
              </p>
              {state === 'lobby' && (
                <div className="grid grid-cols-2 gap-2 mb-3">
                  {(
                    [
                      {
                        role: 'spymaster',
                        label: t('games.codemanga.room.role_spymaster', 'Espion'),
                        Icon: Eye,
                        sub: t('games.codemanga.room.role_spymaster_sub', 'voit les couleurs'),
                      },
                      {
                        role: 'operative',
                        label: t('games.codemanga.room.role_operative', 'Agent'),
                        Icon: Shield,
                        sub: t('games.codemanga.room.role_operative_sub', 'devine'),
                      },
                    ] as const
                  ).map(({ role, label, Icon, sub }) => {
                    const active = myTeam === team && myRole === role;
                    const activeCls =
                      team === 'blue'
                        ? 'bg-blue-500 border-blue-400 text-white'
                        : 'bg-red-500 border-red-400 text-white';
                    return (
                      <button
                        key={role}
                        onClick={() => setPlayer({ team, role })}
                        className={`flex flex-col items-center justify-center gap-1 py-3 rounded-xl border-2 transition-all ${active ? `${activeCls} shadow-lg` : 'border-surface-text/15 text-surface-muted hover:border-surface-text/40 hover:text-surface-text/90'}`}
                      >
                        <Icon className="w-5 h-5" />
                        <span className="text-xs font-black uppercase leading-none">{label}</span>
                        <span className="text-[9px] font-medium opacity-70 leading-none">
                          {sub}
                        </span>
                      </button>
                    );
                  })}
                </div>
              )}
              {(['spymaster', 'operative'] as const).map((role) => (
                <div key={role} className="mb-1.5 last:mb-0">
                  <p className="text-[9px] font-bold uppercase tracking-wider text-surface-muted flex items-center gap-1">
                    {role === 'spymaster' ? (
                      <Eye className="w-2.5 h-2.5" />
                    ) : (
                      <Shield className="w-2.5 h-2.5" />
                    )}
                    {role === 'spymaster'
                      ? t('games.codemanga.room.role_spymaster', 'Espion')
                      : t('games.codemanga.room.role_operatives', 'Agents')}
                  </p>
                  {byTeamRole(team, role).map((p) => (
                    <span
                      key={p.id}
                      className="inline-flex items-center gap-1 text-xs font-bold text-surface-text/80 mr-2"
                    >
                      {p.id === myId ? (
                        <span className={team === 'blue' ? 'text-blue-300' : 'text-red-300'}>
                          {p.name} ·{t('games.codemanga.room.you', 'toi')}
                        </span>
                      ) : (
                        p.name
                      )}
                      {p.is_host && <Crown className="w-3 h-3 text-yellow-400" />}
                    </span>
                  ))}
                  {byTeamRole(team, role).length === 0 && (
                    <span className="text-[10px] italic text-surface-muted">—</span>
                  )}
                </div>
              ))}
            </div>
          ))}
        </div>

        {/* Center: board / lobby */}
        <div className="lg:col-span-3 space-y-4">
          {state === 'lobby' ? (
            <CodeMangaLobbySetup
              panel={panel}
              isHost={isHost}
              categories={categories}
              difficulty={difficulty}
              canStart={canStart}
              onToggleCategory={toggleCategory}
              sendAction={sendAction}
            />
          ) : (
            <CodeMangaBoard
              panel={panel}
              grid={grid}
              turn={turn}
              winner={winner}
              clue={clue}
              teamLabel={TEAM_LABEL}
              myRole={myRole}
              isHost={isHost}
              iAmClueGiver={iAmClueGiver}
              iCanGuess={iCanGuess}
              clueWord={clueWord}
              onClueWordChange={setClueWord}
              clueNum={clueNum}
              onClueNumChange={setClueNum}
              onGiveClue={giveClue}
              onClickCard={clickCard}
              sendAction={sendAction}
            />
          )}
        </div>

        {/* Right: chat */}
        <div className={`${panel} p-5 lg:col-span-1 flex flex-col h-fit`}>
          <h3 className="text-[10px] font-black uppercase opacity-40 mb-3 tracking-[0.25em] flex items-center gap-2">
            <Users className="w-4 h-4" /> {t('games.codemanga.room.chat_title', 'Discussion')}
          </h3>
          <div className="flex-grow bg-black/40 rounded-2xl p-3 mb-3 overflow-y-auto max-h-72 min-h-[160px] border border-surface-text/5 custom-scrollbar">
            {messages.length === 0 && (
              <p className="text-center py-10 opacity-20 italic text-xs">
                {t('games.codemanga.room.chat_empty', 'Aucun message…')}
              </p>
            )}
            {messages.map((m, i) => (
              <p key={i} className="text-xs mb-1.5">
                <span className="text-indigo-300/70 font-bold">{m.user}&gt; </span>
                <span className="text-surface-text/85">{m.text}</span>
              </p>
            ))}
          </div>
          <form onSubmit={sendChat} className="flex gap-2">
            <input
              value={chat}
              onChange={(e) => setChat(e.target.value)}
              placeholder={t('games.codemanga.room.chat_placeholder', 'Message…')}
              maxLength={120}
              aria-label={t('games.codemanga.room.chat_aria', 'Message')}
              className="flex-grow min-w-0 p-2.5 rounded-xl bg-surface-text/[0.04] border-2 border-surface-text/10 focus:border-indigo-400 outline-none text-surface-text placeholder:text-surface-muted text-sm"
            />
            <button
              type="submit"
              className="px-3 rounded-xl bg-indigo-500 hover:bg-indigo-400 text-white"
            >
              <Send className="w-4 h-4" />
            </button>
          </form>
        </div>
      </div>
    </div>
  );
};

export default CodeMangaRoom;
