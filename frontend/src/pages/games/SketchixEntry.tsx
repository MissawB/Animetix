import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { KeyRound, Plus, LogIn, ArrowRight, Users, Eye, Shield } from 'lucide-react';

const CHARS = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789';
const newCode = () =>
  Array.from({ length: 5 }, () => CHARS[Math.floor(Math.random() * CHARS.length)]).join('');
const panel = 'rounded-2xl border border-surface-text/10 bg-surface-card';

const SketchixEntry: React.FC = () => {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const [joinCode, setJoinCode] = useState('');
  const enter = (code: string) => {
    const c = code.trim().toUpperCase();
    if (c) navigate(`/sketchix/room/${c}/`);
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
            絵
          </span>
          <span className="flex items-center gap-2 text-[10px] font-black uppercase tracking-[0.3em] text-accent-ink">
            <KeyRound className="w-4 h-4" />{' '}
            {t('games.sketchix.entry.badge', 'Sketchix · Dessine, l’IA juge')}
          </span>
        </div>
        <h1 className="font-manga relative mt-4 text-5xl sm:text-6xl font-black italic uppercase tracking-tighter text-surface-text leading-none">
          Sketchix
        </h1>
        <p className="relative mt-3 max-w-2xl text-sm font-bold uppercase tracking-widest text-surface-muted">
          {t(
            'games.sketchix.entry.subtitle',
            'Un personnage, un chrono, un crayon : l’IA note la ressemblance',
          )}
        </p>
        {/* Bornes FLOOR/CEIL mesurées sur des proxies, pas sur de vrais
            croquis (spec §4.3) : on le dit plutôt que de le cacher. */}
        <p className="relative mt-2 text-[11px] italic text-warning-ink">
          {t(
            'games.sketchix.entry.beta_note',
            "Bêta : la note de l'IA est en cours de calibration, elle peut surprendre.",
          )}
        </p>
        <span className="relative mt-8 block h-px bg-surface-text/10" aria-hidden />
      </header>

      <div className="grid md:grid-cols-2 gap-6">
        <div className={`${panel} p-6 space-y-5`}>
          <h3 className="text-[11px] font-black uppercase tracking-[0.25em] text-surface-muted flex items-center gap-2">
            <Plus className="w-4 h-4" />{' '}
            {t('games.sketchix.entry.create_title', 'Créer une partie')}
          </h3>
          <p className="text-[11px] text-surface-muted italic">
            {t(
              'games.sketchix.entry.create_hint',
              'Génère un salon et partage le code : tout le monde dessine le même personnage.',
            )}
          </p>
          <button
            onClick={() => enter(newCode())}
            className="w-full py-4 rounded-xl bg-shu hover:bg-shu-bright text-on-accent font-manga font-black italic uppercase tracking-widest text-lg transition-colors flex items-center justify-center gap-2 border-none cursor-pointer focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-warning-ink"
          >
            <Plus className="w-5 h-5" /> {t('games.sketchix.entry.create_button', 'Créer le salon')}
          </button>
        </div>

        <div className={`${panel} p-6 space-y-5`}>
          <h3 className="text-[11px] font-black uppercase tracking-[0.25em] text-surface-muted flex items-center gap-2">
            <LogIn className="w-4 h-4" />{' '}
            {t('games.sketchix.entry.join_title', 'Rejoindre une partie')}
          </h3>
          <p className="text-[11px] text-surface-muted italic">
            {t('games.sketchix.entry.join_hint', 'Saisis le code du salon partagé.')}
          </p>
          <input
            value={joinCode}
            onChange={(e) => setJoinCode(e.target.value.toUpperCase().slice(0, 8))}
            onKeyDown={(e) => {
              if (e.key === 'Enter') enter(joinCode);
            }}
            placeholder={t('games.sketchix.entry.code_placeholder', 'CODE…')}
            aria-label={t('games.sketchix.entry.code_aria', 'Code du salon')}
            className="w-full p-3.5 rounded-xl bg-surface-bg border border-surface-text/15 focus:border-warning-ink outline-none transition-colors font-black tracking-[0.3em] text-2xl text-center text-surface-text placeholder:text-surface-muted font-mono uppercase"
          />
          <button
            onClick={() => enter(joinCode)}
            disabled={!joinCode.trim()}
            className="w-full py-4 rounded-xl border border-surface-text/15 enabled:hover:border-warning-ink enabled:hover:text-surface-text text-surface-muted font-manga font-black italic uppercase tracking-widest text-lg transition-colors disabled:opacity-40 disabled:cursor-not-allowed flex items-center justify-center gap-2 bg-transparent cursor-pointer focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-warning-ink"
          >
            <ArrowRight className="w-5 h-5" /> {t('games.sketchix.entry.join_button', 'Rejoindre')}
          </button>
        </div>
      </div>

      {/* How to play */}
      <div className={`${panel} p-6 mt-6`}>
        <h3 className="text-[11px] font-black uppercase tracking-[0.25em] text-surface-muted mb-4 flex items-center gap-2">
          <Users className="w-4 h-4" /> {t('games.sketchix.entry.how_to_title', 'Comment jouer')}
        </h3>
        <div className="grid sm:grid-cols-3 gap-4 text-sm">
          <div className="flex items-start gap-3">
            <Eye className="w-5 h-5 text-accent-ink shrink-0 mt-0.5" />
            <p className="text-surface-text/80">
              <b className="text-surface-text">
                {t('games.sketchix.entry.how_character_bold', 'Le personnage')}
              </b>{' '}
              {t(
                'games.sketchix.entry.how_character',
                'apparaît pour tout le monde en même temps, avec un chrono (30 à 120 s).',
              )}
            </p>
          </div>
          <div className="flex items-start gap-3">
            <Shield className="w-5 h-5 text-accent-ink shrink-0 mt-0.5" />
            <p className="text-surface-text/80">
              <b className="text-surface-text">
                {t('games.sketchix.entry.how_pencil_bold', 'Le crayon')}
              </b>{' '}
              {t(
                'games.sketchix.entry.how_pencil',
                'chacun le redessine le plus fidèlement possible sur son propre canvas.',
              )}
            </p>
          </div>
          <div className="flex items-start gap-3">
            <KeyRound className="w-5 h-5 text-accent-ink shrink-0 mt-0.5" />
            <p className="text-surface-text/80">
              <b className="text-surface-text">{t('games.sketchix.entry.how_ai_bold', "L'IA")}</b>{' '}
              {t(
                'games.sketchix.entry.how_ai',
                'compare chaque dessin à l’original et rend un pourcentage de ressemblance ; classement de la manche, cumul sur plusieurs manches.',
              )}
            </p>
          </div>
        </div>
        <p className="mt-4 text-[11px] text-surface-muted italic">
          {t(
            'games.sketchix.entry.how_guest_hint',
            'Connecte-toi pour être noté — un invité dessine et expose, mais n’est pas classé.',
          )}
        </p>
      </div>
    </div>
  );
};

export default SketchixEntry;
