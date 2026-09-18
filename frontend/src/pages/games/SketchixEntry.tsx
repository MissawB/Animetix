import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import {
  KeyRound,
  Plus,
  LogIn,
  ArrowRight,
  Users,
  Eye,
  Shield,
  Sparkles,
  Vote,
  UserRound,
  BookOpen,
  Image as ImageIcon,
  Flame,
  type LucideIcon,
} from 'lucide-react';
import type { SketchixMode, SketchixStyle } from './components/sketchix/sketchixTypes';
import { useSketchixConfig } from './hooks/useSketchixConfig';

const CHARS = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789';
const newCode = () =>
  Array.from({ length: 5 }, () => CHARS[Math.floor(Math.random() * CHARS.length)]).join('');
const panel = 'rounded-2xl border border-surface-text/10 bg-surface-card';

const ACTIVE_SEL = 'border-warning-ink bg-warning-ink/10';
const IDLE_SEL = 'border-surface-text/10 enabled:hover:border-warning-ink/50';

interface Option<K> {
  key: K;
  icon: LucideIcon;
  title: string;
  sub: string;
  disabled?: boolean;
}

/**
 * Trois choix, une carte par valeur, même langage que Cover Quest : la carte
 * active porte la bordure d'accent, les autres restent neutres. `aria-pressed`
 * dit l'état, `disabled` le cas « IA » non calibré.
 */
function ChoiceGroup<K>({
  label,
  options,
  value,
  onChange,
}: {
  label: string;
  options: Option<K>[];
  value: K;
  onChange(k: K): void;
}) {
  return (
    <div role="group" aria-label={label}>
      <p className="text-[10px] font-black uppercase tracking-[0.2em] text-surface-muted mb-3">
        {label}
      </p>
      <div className={`grid gap-3 ${options.length === 3 ? 'sm:grid-cols-3' : 'grid-cols-2'}`}>
        {options.map(({ key, icon: Icon, title, sub, disabled }) => {
          const active = value === key;
          return (
            <button
              key={String(key)}
              type="button"
              disabled={disabled}
              aria-pressed={active}
              onClick={() => onChange(key)}
              className={`flex flex-col items-center gap-2 p-4 rounded-2xl border-2 bg-transparent cursor-pointer transition-colors disabled:opacity-40 disabled:cursor-not-allowed focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-warning-ink ${
                active ? ACTIVE_SEL : IDLE_SEL
              }`}
            >
              <Icon className={`w-7 h-7 ${active ? 'text-warning-ink' : 'text-surface-muted'}`} />
              <span className="font-manga font-black italic uppercase text-base text-surface-text">
                {title}
              </span>
              <span className="text-[11px] leading-snug text-surface-muted text-center">{sub}</span>
            </button>
          );
        })}
      </div>
    </div>
  );
}

const SketchixEntry: React.FC = () => {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const config = useSketchixConfig();
  const [joinCode, setJoinCode] = useState('');
  const [mode, setMode] = useState<SketchixMode>('ai');
  const [style, setStyle] = useState<SketchixStyle>('character');
  const [hardcore, setHardcore] = useState(false);

  // Le serveur peut répondre APRÈS un clic sur un style : le mode envoyé est
  // dérivé, pas seulement posé au clic, pour ne jamais créer un salon « IA »
  // sur un style que la note refuse (spec §5).
  // La config arrive après le premier rendu : un style choisi entre-temps
  // et que le serveur ne sert pas retombe sur « Personnage » (toujours
  // servi). Idiome « adjusting state when a prop changes », pas un effet.
  if (!config.styles.includes(style)) setStyle('character');
  const aiCalibrated = config.ai_styles.includes(style);
  const effectiveMode: SketchixMode = aiCalibrated ? mode : 'free';

  const chooseStyle = (s: SketchixStyle) => {
    setStyle(s);
    if (!config.ai_styles.includes(s)) setMode('free');
  };

  const join = (code: string) => {
    const c = code.trim().toUpperCase();
    if (c) navigate(`/sketchix/room/${c}/`);
  };
  const create = () =>
    navigate(`/sketchix/room/${newCode()}/`, {
      state: { settings: { mode: effectiveMode, style, hardcore } },
    });

  const modes: Option<SketchixMode>[] = [
    {
      key: 'ai',
      icon: Sparkles,
      title: t('games.sketchix.entry.mode_ai', 'IA'),
      sub: t(
        'games.sketchix.entry.mode_ai_sub',
        '6 Bx par dessin, connexion requise pour être noté',
      ),
      disabled: !aiCalibrated,
    },
    {
      key: 'free',
      icon: Vote,
      title: t('games.sketchix.entry.mode_free', 'Gratuit'),
      sub: t('games.sketchix.entry.mode_free_sub', '0 Bx, vote entre joueurs'),
    },
  ];
  // Seuls les styles qui ont du contenu côté serveur sont proposés : sans
  // case ingérée, « Mangaka » mènerait à un salon incapable de lancer une
  // manche (`config.styles`, voir SketchixConfigView).
  const allStyles: Option<SketchixStyle>[] = [
    {
      key: 'character',
      icon: UserRound,
      title: t('games.sketchix.entry.style_character', 'Personnage'),
      sub: t('games.sketchix.entry.style_character_sub', 'Un personnage du catalogue'),
    },
    {
      key: 'manga',
      icon: BookOpen,
      title: t('games.sketchix.entry.style_manga', 'Mangaka'),
      sub: t('games.sketchix.entry.style_manga_sub', 'Une case de manga, avec un indice'),
    },
    {
      key: 'poster',
      icon: ImageIcon,
      title: t('games.sketchix.entry.style_poster', 'Affiche'),
      sub: t('games.sketchix.entry.style_poster_sub', "Une jaquette d'anime"),
    },
  ];
  const styles = allStyles.filter((s) => config.styles.includes(s.key));
  const hardcores: Option<boolean>[] = [
    {
      key: false,
      icon: Eye,
      title: t('games.sketchix.entry.hardcore_off', 'Désactivé'),
      sub: t('games.sketchix.entry.hardcore_off_sub', "L'image est montrée telle quelle"),
    },
    {
      key: true,
      icon: Flame,
      title: t('games.sketchix.entry.hardcore_on', 'Activé'),
      sub: t(
        'games.sketchix.entry.hardcore_on_sub',
        "l'image est déformée, l'original est révélé aux résultats",
      ),
    },
  ];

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
            'Un sujet, un chrono, des encres : les joueurs votent pour le meilleur dessin',
          )}
        </p>
        {/* Depuis le 2026-09-18 aucun style n'a de note IA calibrée (Mesure 3,
            spec v2 §9) : le jeu se joue au vote, et on le dit plutôt que de
            promettre une note qui n'existe pas. */}
        <p className="relative mt-2 text-[11px] italic text-warning-ink">
          {t(
            'games.sketchix.entry.beta_note',
            'Bêta : on joue au vote entre amis ; la note IA arrivera une fois calibrée sur de vrais dessins.',
          )}
        </p>
        <span className="relative mt-8 block h-px bg-surface-text/10" aria-hidden />
      </header>

      <section className={`${panel} p-6 sm:p-8 space-y-8`}>
        <ChoiceGroup
          label={t('games.sketchix.entry.mode_label', 'Mode')}
          options={modes}
          value={effectiveMode}
          onChange={setMode}
        />
        {!aiCalibrated && (
          <p className="-mt-5 text-[11px] italic text-warning-ink" role="status">
            {t(
              'games.sketchix.entry.uncalibrated',
              "La note IA n'est pas encore calibrée pour ce style — mode gratuit disponible.",
            )}
          </p>
        )}
        <ChoiceGroup
          label={t('games.sketchix.entry.style_label', 'Style')}
          options={styles}
          value={style}
          onChange={chooseStyle}
        />
        <ChoiceGroup
          label={t('games.sketchix.entry.hardcore_label', 'Hardcore')}
          options={hardcores}
          value={hardcore}
          onChange={setHardcore}
        />
      </section>

      <div className="grid md:grid-cols-2 gap-6 mt-6">
        <div className={`${panel} p-6 space-y-5`}>
          <h3 className="text-[11px] font-black uppercase tracking-[0.25em] text-surface-muted flex items-center gap-2">
            <Plus className="w-4 h-4" />{' '}
            {t('games.sketchix.entry.create_title', 'Créer une partie')}
          </h3>
          <p className="text-[11px] text-surface-muted italic">
            {t(
              'games.sketchix.entry.create_hint',
              'Génère un salon avec ces réglages et partage le code : tout le monde dessine le même sujet.',
            )}
          </p>
          <button
            type="button"
            onClick={create}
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
            {t(
              'games.sketchix.entry.join_hint',
              'Saisis le code du salon partagé — ses réglages sont ceux de l’hôte.',
            )}
          </p>
          <input
            value={joinCode}
            onChange={(e) => setJoinCode(e.target.value.toUpperCase().slice(0, 8))}
            onKeyDown={(e) => {
              if (e.key === 'Enter') join(joinCode);
            }}
            placeholder={t('games.sketchix.entry.code_placeholder', 'CODE…')}
            aria-label={t('games.sketchix.entry.code_aria', 'Code du salon')}
            className="w-full p-3.5 rounded-xl bg-surface-bg border border-surface-text/15 focus:border-warning-ink outline-none transition-colors font-black tracking-[0.3em] text-2xl text-center text-surface-text placeholder:text-surface-muted font-mono uppercase"
          />
          <button
            type="button"
            onClick={() => join(joinCode)}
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
                {t('games.sketchix.entry.how_subject_bold', 'Le sujet')}
              </b>{' '}
              {t(
                'games.sketchix.entry.how_subject',
                '— personnage, case de manga ou affiche — apparaît pour tout le monde en même temps, avec le même chrono (30 à 120 s).',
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
              <b className="text-surface-text">
                {t('games.sketchix.entry.how_verdict_bold', 'Le verdict')}
              </b>{' '}
              {t(
                'games.sketchix.entry.how_verdict',
                ': en mode IA, l’IA compare chaque dessin à l’original et le note ; en mode gratuit, les joueurs votent pour le meilleur dessin. Classement de la manche, cumul sur plusieurs manches.',
              )}
            </p>
          </div>
        </div>
        <p className="mt-4 text-[11px] text-surface-muted italic">
          {t(
            'games.sketchix.entry.how_guest_hint',
            'En mode IA, connecte-toi pour être noté ; en mode gratuit, tout le monde est classé par les votes.',
          )}
        </p>
      </div>
    </div>
  );
};

export default SketchixEntry;
