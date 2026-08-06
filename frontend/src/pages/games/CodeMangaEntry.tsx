import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { KeyRound, Plus, LogIn, ArrowRight, Users, Eye, Shield } from 'lucide-react';

const CHARS = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789';
const newCode = () =>
  Array.from({ length: 5 }, () => CHARS[Math.floor(Math.random() * CHARS.length)]).join('');
const panel = 'rounded-2xl border border-surface-text/10 bg-surface-card';

const CodeMangaEntry: React.FC = () => {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const [joinCode, setJoinCode] = useState('');
  const enter = (code: string) => {
    const c = code.trim().toUpperCase();
    if (c) navigate(`/codemanga/room/${c}/`);
  };

  return (
    <div className="max-w-4xl mx-auto px-4 sm:px-6 py-10">
      <header className="relative mb-8">
        <div
          className="explore-halftone pointer-events-none absolute -inset-x-6 -top-8 h-40"
          aria-hidden
        />
        <div className="relative flex items-center gap-3">
          <span className="explore-stamp -rotate-2" aria-hidden>
            暗
          </span>
          <span className="flex items-center gap-2 text-[10px] font-black uppercase tracking-[0.3em] text-accent-ink">
            <KeyRound className="w-4 h-4" />{' '}
            {t('games.codemanga.entry.badge', 'Code Manga · Décryptage en équipe')}
          </span>
        </div>
        <h1 className="font-manga relative mt-4 text-5xl sm:text-6xl font-black italic uppercase tracking-tighter text-surface-text leading-none">
          Code Manga
        </h1>
        <p className="relative mt-3 max-w-2xl text-sm font-bold uppercase tracking-widest text-surface-muted">
          {t(
            'games.codemanga.entry.subtitle',
            "Deux équipes, deux espions, une grille d'œuvres à décrypter",
          )}
        </p>
        <span className="relative mt-8 block h-px bg-surface-text/10" aria-hidden />
      </header>

      <div className="grid md:grid-cols-2 gap-6">
        <div className={`${panel} p-6 space-y-5`}>
          <h3 className="text-[11px] font-black uppercase tracking-[0.25em] text-surface-muted flex items-center gap-2">
            <Plus className="w-4 h-4" />{' '}
            {t('games.codemanga.entry.create_title', 'Créer une partie')}
          </h3>
          <p className="text-[11px] text-surface-muted/80 italic">
            {t(
              'games.codemanga.entry.create_hint',
              'Génère un salon et partage le code avec tes amis (2 équipes recommandées).',
            )}
          </p>
          <button
            onClick={() => enter(newCode())}
            className="w-full py-4 rounded-xl bg-shu hover:bg-shu-bright text-on-accent font-manga font-black italic uppercase tracking-widest text-lg transition-colors flex items-center justify-center gap-2 border-none cursor-pointer focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-warning-ink"
          >
            <Plus className="w-5 h-5" />{' '}
            {t('games.codemanga.entry.create_button', 'Créer le salon')}
          </button>
        </div>

        <div className={`${panel} p-6 space-y-5`}>
          <h3 className="text-[11px] font-black uppercase tracking-[0.25em] text-surface-muted flex items-center gap-2">
            <LogIn className="w-4 h-4" />{' '}
            {t('games.codemanga.entry.join_title', 'Rejoindre une partie')}
          </h3>
          <p className="text-[11px] text-surface-muted/80 italic">
            {t('games.codemanga.entry.join_hint', 'Saisis le code du salon partagé.')}
          </p>
          <input
            value={joinCode}
            onChange={(e) => setJoinCode(e.target.value.toUpperCase().slice(0, 8))}
            onKeyDown={(e) => {
              if (e.key === 'Enter') enter(joinCode);
            }}
            placeholder={t('games.codemanga.entry.code_placeholder', 'CODE…')}
            aria-label={t('games.codemanga.entry.code_aria', 'Code du salon')}
            className="w-full p-3.5 rounded-xl bg-surface-bg border border-surface-text/15 focus:border-warning-ink outline-none transition-colors font-black tracking-[0.3em] text-2xl text-center text-surface-text placeholder:text-surface-muted/40 font-mono uppercase"
          />
          <button
            onClick={() => enter(joinCode)}
            disabled={!joinCode.trim()}
            className="w-full py-4 rounded-xl border border-surface-text/15 enabled:hover:border-warning-ink enabled:hover:text-surface-text text-surface-muted font-manga font-black italic uppercase tracking-widest text-lg transition-colors disabled:opacity-40 disabled:cursor-not-allowed flex items-center justify-center gap-2 bg-transparent cursor-pointer focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-warning-ink"
          >
            <ArrowRight className="w-5 h-5" /> {t('games.codemanga.entry.join_button', 'Rejoindre')}
          </button>
        </div>
      </div>

      {/* How to play */}
      <div className={`${panel} p-6 mt-6`}>
        <h3 className="text-[11px] font-black uppercase tracking-[0.25em] text-surface-muted mb-4 flex items-center gap-2">
          <Users className="w-4 h-4" /> {t('games.codemanga.entry.how_to_title', 'Comment jouer')}
        </h3>
        <div className="grid sm:grid-cols-3 gap-4 text-sm">
          <div className="flex items-start gap-3">
            <Eye className="w-5 h-5 text-accent-ink shrink-0 mt-0.5" />
            <p className="text-surface-text/80">
              <b className="text-surface-text">
                {t('games.codemanga.entry.how_spy_bold', "L'espion")}
              </b>{' '}
              {t(
                'games.codemanga.entry.how_spy',
                'voit la couleur de chaque œuvre et donne un mot-indice + un chiffre.',
              )}
            </p>
          </div>
          <div className="flex items-start gap-3">
            <Shield className="w-5 h-5 text-accent-ink shrink-0 mt-0.5" />
            <p className="text-surface-text/80">
              <b className="text-surface-text">
                {t('games.codemanga.entry.how_agents_bold', 'Les agents')}
              </b>{' '}
              {t(
                'games.codemanga.entry.how_agents',
                "devinent les œuvres de leur équipe d'après l'indice.",
              )}
            </p>
          </div>
          <div className="flex items-start gap-3">
            <KeyRound className="w-5 h-5 text-accent-ink shrink-0 mt-0.5" />
            <p className="text-surface-text/80">
              {t(
                'games.codemanga.entry.how_win',
                "Trouvez toutes vos cartes avant l'adversaire — évitez",
              )}{' '}
              <b className="text-surface-text">
                {t('games.codemanga.entry.how_assassin_bold', "l'assassin")}
              </b>{' '}
              !
            </p>
          </div>
        </div>
      </div>
    </div>
  );
};

export default CodeMangaEntry;
