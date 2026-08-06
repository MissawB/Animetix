import React from 'react';
import { useTranslation } from 'react-i18next';
import { Check, KeyRound, Play } from 'lucide-react';
import type { SendAction } from './codeMangaTypes';

/**
 * Écran de préparation de Code Manga : rappel des rôles, et — pour l'hôte —
 * choix des catégories, de la difficulté, et lancement.
 *
 * Extrait de `CodeMangaRoom` (audit dette 2026-08-06) : la page faisait 670
 * lignes une fois formatée, au-dessus du plafond de 500. `CATEGORIES` et
 * `DIFFS` descendent ici avec le bloc, ils ne servaient qu'à lui.
 */

export interface CodeMangaLobbySetupProps {
  /** Classes du panneau vitré, partagées avec le reste de la salle. */
  panel: string;
  isHost: boolean;
  categories: string[];
  difficulty: string;
  /** Vrai quand chaque équipe a 1 espion et 1 agent. */
  canStart: boolean;
  onToggleCategory: (key: string) => void;
  sendAction: SendAction;
}

export const CodeMangaLobbySetup: React.FC<CodeMangaLobbySetupProps> = ({
  panel,
  isHost,
  categories,
  difficulty,
  canStart,
  onToggleCategory,
  sendAction,
}) => {
  const { t } = useTranslation();

  // Reprises telles quelles de la page : les `key` partent au serveur
  // (`set_categories`, `set_difficulty`), les réécrire changerait le protocole.
  const CATEGORIES = [
    { key: 'Anime', label: t('games.codemanga.categories.anime', 'Anime') },
    { key: 'Manga', label: t('games.codemanga.categories.manga', 'Manga') },
    { key: 'Character', label: t('games.codemanga.categories.anime_characters', 'Persos anime') },
    { key: 'Movie', label: t('games.codemanga.categories.movies', 'Films') },
    { key: 'Game', label: t('games.codemanga.categories.video_games', 'Jeux vidéo') },
    { key: 'Actor', label: t('games.codemanga.categories.actors', 'Acteurs') },
    { key: 'VGChar', label: t('games.codemanga.categories.game_characters', 'Persos de jeux') },
  ];

  const DIFFS = [
    {
      key: 'Easy',
      label: t('games.codemanga.difficulty.easy', 'Grand public'),
      hint: t('games.codemanga.difficulty.hint_easy', 'œuvres très connues'),
    },
    {
      key: 'Normal',
      label: t('games.codemanga.difficulty.normal', 'Amateur'),
      hint: t('games.codemanga.difficulty.hint_normal', 'œuvres connues'),
    },
    {
      key: 'Hard',
      label: t('games.codemanga.difficulty.hard', 'Otaku'),
      hint: t('games.codemanga.difficulty.hint_hard', 'œuvres pointues'),
    },
  ];

  return (
    <div className={`${panel} p-6 space-y-5`}>
      <div className="text-center py-4">
        <KeyRound className="w-10 h-10 text-indigo-400/50 mx-auto mb-3" />
        <p className="text-surface-text/70 font-bold">
          {t('games.codemanga.room.lobby_prompt', 'Choisis ton équipe et ton rôle à gauche.')}
        </p>
        <p className="text-[11px] text-surface-muted mt-1">
          {t('games.codemanga.room.lobby_help_1', 'Un')}{' '}
          <b className="text-surface-text/70">
            {t('games.codemanga.room.role_spymaster', 'Espion')}
          </b>{' '}
          {t(
            'games.codemanga.room.lobby_help_2',
            'par équipe voit les couleurs et donne des indices ; les',
          )}{' '}
          <b className="text-surface-text/70">
            {t('games.codemanga.room.role_operatives', 'Agents')}
          </b>{' '}
          {t('games.codemanga.room.lobby_help_3', 'devinent les cartes.')}
        </p>
      </div>
      {isHost ? (
        <>
          <div>
            <p className="text-[11px] font-black uppercase tracking-[0.25em] text-surface-muted mb-2">
              {t('games.codemanga.room.categories_label', 'Catégories des cartes')}
            </p>
            <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
              {CATEGORIES.map((m) => {
                const on = categories.includes(m.key);
                return (
                  <button
                    key={m.key}
                    onClick={() => onToggleCategory(m.key)}
                    className={`flex items-center gap-2 py-2.5 px-3 rounded-xl border-2 text-xs font-black uppercase transition-all ${on ? 'border-indigo-500 bg-indigo-500/15 text-indigo-300' : 'border-surface-text/10 text-surface-muted hover:border-indigo-500/40'}`}
                  >
                    <span
                      className={`w-4 h-4 rounded grid place-items-center border-2 shrink-0 ${on ? 'bg-indigo-500 border-indigo-500' : 'border-surface-text/25'}`}
                    >
                      {on && <Check className="w-3 h-3 text-white" />}
                    </span>
                    <span className="truncate">{m.label}</span>
                  </button>
                );
              })}
            </div>
            <p className="mt-2 text-[11px] text-surface-muted italic">
              {t(
                'games.codemanga.room.categories_hint',
                'Les 25 cartes sont tirées des catégories cochées (mélange possible).',
              )}
            </p>
          </div>
          <div>
            <p className="text-[11px] font-black uppercase tracking-[0.25em] text-surface-muted mb-2">
              {t('games.codemanga.room.difficulty_label', 'Difficulté · connaissances requises')}
            </p>
            <div className="grid grid-cols-3 gap-2">
              {DIFFS.map((d) => (
                <button
                  key={d.key}
                  onClick={() => sendAction('set_difficulty', { difficulty: d.key })}
                  className={`py-2.5 rounded-xl border-2 text-xs font-black uppercase transition-all ${difficulty === d.key ? 'border-indigo-500 bg-indigo-500/15 text-indigo-300' : 'border-surface-text/10 text-surface-muted hover:border-indigo-500/40'}`}
                >
                  {d.label}
                </button>
              ))}
            </div>
            <p className="mt-2 text-[11px] text-surface-muted italic">
              {DIFFS.find((d) => d.key === difficulty)?.hint}{' '}
              {t(
                'games.codemanga.room.difficulty_hint_suffix',
                "— plus c'est dur, plus il faut s'y connaître en anime/manga.",
              )}
            </p>
          </div>
          <button
            onClick={() => sendAction('start_game')}
            disabled={!canStart}
            className="w-full py-4 rounded-2xl bg-indigo-600 enabled:hover:bg-indigo-500 text-white font-black italic uppercase tracking-widest text-lg shadow-[0_10px_30px_-10px_rgba(99,102,241,0.7)] transition-all enabled:hover:scale-[1.01] active:scale-95 disabled:opacity-40 disabled:cursor-not-allowed flex items-center justify-center gap-2"
          >
            <Play className="w-5 h-5 fill-current" />{' '}
            {t('games.codemanga.room.start_button', 'Lancer la partie')}
          </button>
          {!canStart && (
            <p className="text-center text-[11px] font-bold uppercase tracking-widest text-surface-muted">
              {t(
                'games.codemanga.room.start_requirement',
                'Il faut 1 espion + 1 agent dans chaque équipe',
              )}
            </p>
          )}
        </>
      ) : (
        <p className="text-center opacity-40 italic py-4">
          {t('games.codemanga.room.waiting_host', "En attente du lancement par l'hôte…")}
        </p>
      )}
    </div>
  );
};
