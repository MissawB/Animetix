import React from 'react';
import { useTranslation } from 'react-i18next';
import { Crown, Hourglass, Play } from 'lucide-react';

/**
 * Écran de préparation du duel « Qui est-ce ? » : pseudo, les deux places de
 * joueur, et — pour l'hôte — univers, difficulté et lancement.
 *
 * Extrait de `QuizWhoDuelArenaPage` (audit dette 2026-08-06) : la page faisait
 * 667 lignes une fois formatée, au-dessus du plafond de 500. `UNIVERSES` et
 * `DIFFS` descendent ici avec le bloc, ils ne servaient qu'à lui.
 */

export interface QuizWhoLobbyPlayer {
  num: number;
  name: string;
  is_host?: boolean;
}

export interface QuizWhoLobbyPanelProps {
  /** Classes du panneau vitré, partagées avec le reste de l'arène. */
  panel: string;
  name: string;
  onNameChange: (value: string) => void;
  onSubmitName: () => void;
  players: QuizWhoLobbyPlayer[];
  /** Numéro de siège du joueur local, 0 s'il est spectateur. */
  myNum: number;
  isHost: boolean;
  isSpectator: boolean;
  mediaType: string;
  difficulty: string;
  onApplySettings: (patch: Record<string, unknown>) => void;
  opponentJoined: boolean;
  /** Code de salle, montré tant qu'il manque un adversaire. */
  code: string;
  onStart: () => void;
}

export const QuizWhoLobbyPanel: React.FC<QuizWhoLobbyPanelProps> = ({
  panel,
  name,
  onNameChange,
  onSubmitName,
  players,
  myNum,
  isHost,
  isSpectator,
  mediaType,
  difficulty,
  onApplySettings,
  opponentJoined,
  code,
  onStart,
}) => {
  const { t } = useTranslation();

  const UNIVERSES = [
    { key: 'Character', label: t('games.quiz_who.universe_characters', 'Personnages') },
    { key: 'Anime', label: 'Anime' },
    { key: 'Manga', label: 'Manga' },
  ];
  const DIFFS = [
    {
      key: 'Easy',
      label: t('games.quiz_who.diff_easy', 'Facile'),
      hint: t('games.quiz_who.diff_easy_hint', 'persos très connus'),
    },
    {
      key: 'Normal',
      label: t('games.quiz_who.diff_normal', 'Normal'),
      hint: t('games.quiz_who.diff_normal_hint', 'persos connus'),
    },
    {
      key: 'Hard',
      label: t('games.quiz_who.diff_hard', 'Difficile'),
      hint: t('games.quiz_who.diff_hard_hint', 'persos pointus'),
    },
    {
      key: 'Impossible',
      label: t('games.quiz_who.diff_extreme', 'Extrême'),
      hint: t('games.quiz_who.diff_extreme_hint', 'persos obscurs'),
    },
  ];

  return (
    <div className={`${panel} p-6 space-y-6`}>
      <div>
        <p className="text-[11px] font-black uppercase tracking-[0.25em] text-teal-300/70 mb-2">
          {t('games.quiz_who.your_nickname', 'Ton pseudo')}
        </p>
        <div className="flex gap-2">
          <input
            value={name}
            onChange={(e) => onNameChange(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter') onSubmitName();
            }}
            placeholder={t('games.quiz_who.nickname_placeholder', 'Pseudo…')}
            maxLength={20}
            aria-label={t('games.quiz_who.nickname_aria', 'Pseudo')}
            className="flex-grow p-3 rounded-xl bg-surface-text/[0.04] border-2 border-surface-text/10 focus:border-teal-400 outline-none font-bold text-surface-text placeholder:text-surface-muted"
          />
          <button
            onClick={onSubmitName}
            className="px-5 rounded-xl bg-teal-500 hover:bg-teal-400 text-white font-black uppercase text-sm"
          >
            OK
          </button>
        </div>
      </div>

      {/* Players */}
      <div className="grid grid-cols-2 gap-3">
        {[1, 2].map((n) => {
          const p = players.find((pl) => pl.num === n);
          return (
            <div
              key={n}
              className={`rounded-2xl border-2 p-4 ${p ? 'border-teal-500/40 bg-teal-500/5' : 'border-surface-text/10 border-dashed'}`}
            >
              <p className="text-[10px] font-black uppercase tracking-widest text-surface-muted mb-1">
                {t('games.quiz_who.player_n', { defaultValue: 'Joueur {{num}}', num: n })}
              </p>
              {p ? (
                <p className="font-black text-surface-text flex items-center gap-1.5">
                  {p.name}
                  {p.is_host && <Crown className="w-4 h-4 text-yellow-400" />}
                  {p.num === myNum && (
                    <span className="text-teal-300 text-xs">
                      {t('games.quiz_who.you_tag', '· toi')}
                    </span>
                  )}
                </p>
              ) : (
                <p className="text-surface-muted italic flex items-center gap-2">
                  <Hourglass className="w-4 h-4 animate-pulse" />{' '}
                  {t('games.quiz_who.waiting', 'en attente…')}
                </p>
              )}
            </div>
          );
        })}
      </div>

      {isHost ? (
        <>
          <div>
            <p className="text-[11px] font-black uppercase tracking-[0.25em] text-surface-muted mb-2">
              {t('games.quiz_who.universe', 'Univers')}
            </p>
            <div className="grid grid-cols-3 gap-2">
              {UNIVERSES.map((u) => (
                <button
                  key={u.key}
                  onClick={() => onApplySettings({ media_type: u.key })}
                  className={`py-2.5 rounded-xl border-2 text-xs font-black uppercase transition-all ${mediaType === u.key ? 'border-teal-500 bg-teal-500/15 text-teal-300' : 'border-surface-text/10 text-surface-muted hover:border-teal-500/40'}`}
                >
                  {u.label}
                </button>
              ))}
            </div>
          </div>
          <div>
            <p className="text-[11px] font-black uppercase tracking-[0.25em] text-surface-muted mb-2">
              {t('games.quiz_who.difficulty_knowledge', 'Difficulté · connaissances')}
            </p>
            <div className="grid grid-cols-4 gap-2">
              {DIFFS.map((d) => (
                <button
                  key={d.key}
                  onClick={() => onApplySettings({ difficulty: d.key })}
                  className={`py-2.5 rounded-xl border-2 text-[11px] font-black uppercase transition-all ${difficulty === d.key ? 'border-teal-500 bg-teal-500/15 text-teal-300' : 'border-surface-text/10 text-surface-muted hover:border-teal-500/40'}`}
                >
                  {d.label}
                </button>
              ))}
            </div>
            <p className="mt-2 text-[11px] text-surface-muted italic">
              {DIFFS.find((d) => d.key === difficulty)?.hint}{' '}
              {t(
                'games.quiz_who.diff_hint_suffix',
                "— plus c'est dur, plus les persos sont obscurs.",
              )}
            </p>
          </div>
          <button
            onClick={onStart}
            disabled={!opponentJoined}
            className="w-full py-4 rounded-2xl bg-teal-600 enabled:hover:bg-teal-500 text-white font-black italic uppercase tracking-widest text-lg shadow-[0_10px_30px_-10px_rgba(20,184,166,0.7)] transition-all enabled:hover:scale-[1.01] active:scale-95 disabled:opacity-40 disabled:cursor-not-allowed flex items-center justify-center gap-2"
          >
            <Play className="w-5 h-5 fill-current" />{' '}
            {t('games.quiz_who.start_duel', 'Lancer le duel')}
          </button>
          {!opponentJoined && (
            <p className="text-center text-[11px] font-bold uppercase tracking-widest text-surface-muted">
              {t('games.quiz_who.waiting_second_player', {
                defaultValue: 'En attente du 2ᵉ joueur — partage le code {{code}}',
                code,
              })}
            </p>
          )}
        </>
      ) : (
        <p className="text-center opacity-40 italic py-2">
          {isSpectator
            ? t('games.quiz_who.duel_full_spectator', 'Duel complet — tu es spectateur.')
            : t('games.quiz_who.waiting_host', "En attente du lancement par l'hôte…")}
        </p>
      )}
    </div>
  );
};
