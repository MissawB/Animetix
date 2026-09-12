import React, { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Crown, Play, UserCheck, UserX } from 'lucide-react';
import type {
  SketchixMode,
  SketchixPlayer,
  SketchixSettings,
  SketchixStyle,
} from './sketchixTypes';

interface Props {
  isHost: boolean;
  me?: SketchixPlayer;
  players: SketchixPlayer[];
  settings: SketchixSettings;
  isAuthenticated: boolean;
  /** Styles qui ont du contenu (`GET /config/`) : « Mangaka » n'y est que
   *  si des cases ont été ingérées — sinon la manche ne partirait jamais. */
  styles: SketchixStyle[];
  /** Styles pour lesquels la note IA est calibrée (`GET /config/`). */
  aiStyles: SketchixStyle[];
  onName(name: string): void;
  onSettings(s: Partial<SketchixSettings>): void;
  onStart(): void;
}

const chip = (active: boolean) =>
  `px-3 py-2 rounded-lg border text-[11px] font-black uppercase tracking-widest ${active ? 'bg-surface-text text-surface-card border-surface-text' : 'border-surface-text/15 text-surface-muted'} disabled:opacity-50`;

export const SketchixLobbySetup: React.FC<Props> = ({
  isHost,
  me,
  players,
  settings,
  isAuthenticated,
  styles: availableStyles,
  aiStyles,
  onName,
  onSettings,
  onStart,
}) => {
  const { t } = useTranslation();
  const [name, setName] = useState(me?.name ?? '');
  const aiCalibrated = aiStyles.includes(settings.style);
  const modes: { key: SketchixMode; label: string }[] = [
    { key: 'ai', label: t('games.sketchix.lobby.mode_ai', 'IA') },
    { key: 'free', label: t('games.sketchix.lobby.mode_free', 'Gratuit') },
  ];
  const styleLabels: Record<SketchixStyle, string> = {
    character: t('games.sketchix.lobby.style_character', 'Personnage'),
    manga: t('games.sketchix.lobby.style_manga', 'Mangaka'),
    poster: t('games.sketchix.lobby.style_poster', 'Affiche'),
  };
  // Seuls les styles servis par la config sont proposés (ordre canonique).
  const styles = (Object.keys(styleLabels) as SketchixStyle[])
    .filter((key) => availableStyles.includes(key))
    .map((key) => ({ key, label: styleLabels[key] }));
  const hardcores: { key: boolean; label: string }[] = [
    { key: false, label: t('games.sketchix.lobby.hardcore_off', 'Désactivé') },
    { key: true, label: t('games.sketchix.lobby.hardcore_on', 'Activé') },
  ];
  return (
    <div className="grid md:grid-cols-2 gap-6">
      <section className="rounded-2xl border border-surface-text/10 bg-surface-card p-6 space-y-4">
        <h3 className="text-[11px] font-black uppercase tracking-[0.25em] text-surface-muted">
          {t('games.sketchix.lobby.you', 'Toi')}
        </h3>
        <form
          className="flex gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            if (name.trim()) onName(name.trim());
          }}
        >
          <input
            value={name}
            onChange={(e) => setName(e.target.value.slice(0, 20))}
            placeholder={t('games.sketchix.lobby.name', 'Ton pseudo')}
            aria-label={t('games.sketchix.lobby.name', 'Ton pseudo')}
            className="flex-1 rounded-lg border border-surface-text/15 bg-surface-bg px-3 py-2 text-surface-text"
          />
          <button type="submit" className={chip(true)}>
            {t('games.sketchix.lobby.ok', 'OK')}
          </button>
        </form>
        {/* En gratuit, invités et connectés sont classés par les votes : l'avertissement n'a de sens qu'en mode IA. */}
        {!isAuthenticated && settings.mode === 'ai' && (
          <p className="text-[11px] italic text-warning-ink">
            {t(
              'games.sketchix.lobby.guest_hint',
              'Ton dessin sera exposé mais pas noté — connecte-toi pour être classé.',
            )}
          </p>
        )}
        <h3 className="text-[11px] font-black uppercase tracking-[0.25em] text-surface-muted pt-2">
          {t('games.sketchix.lobby.players', 'Joueurs')}
        </h3>
        <ul className="space-y-1">
          {players.map((p) => (
            <li key={p.id} className="flex items-center gap-2 text-sm text-surface-text">
              {p.is_host && (
                <Crown
                  className="w-4 h-4 text-warning-ink"
                  aria-label={t('games.sketchix.lobby.host', 'Hôte')}
                />
              )}
              {p.is_guest ? (
                <UserX
                  className="w-4 h-4 text-surface-muted"
                  aria-label={t('games.sketchix.lobby.guest', 'Invité')}
                />
              ) : (
                <UserCheck
                  className="w-4 h-4 text-info-ink"
                  aria-label={t('games.sketchix.lobby.member', 'Connecté')}
                />
              )}
              {p.name}
            </li>
          ))}
        </ul>
      </section>
      <section className="rounded-2xl border border-surface-text/10 bg-surface-card p-6 space-y-4">
        <h3 className="text-[11px] font-black uppercase tracking-[0.25em] text-surface-muted">
          {t('games.sketchix.lobby.settings', 'Réglages (hôte)')}
        </h3>
        <div
          className="flex flex-wrap gap-2"
          role="group"
          aria-label={t('games.sketchix.lobby.mode', 'Mode')}
        >
          {modes.map(({ key, label }) => (
            <button
              key={key}
              type="button"
              // « IA » sur un style non calibré : le serveur refuserait la
              // note (spec §5), on ne laisse pas l'hôte y aller.
              disabled={!isHost || (key === 'ai' && !aiCalibrated)}
              className={chip(settings.mode === key)}
              aria-pressed={settings.mode === key}
              onClick={() => onSettings({ mode: key })}
            >
              {label}
            </button>
          ))}
        </div>
        {!aiCalibrated && (
          <p className="text-[11px] italic text-warning-ink">
            {t(
              'games.sketchix.entry.uncalibrated',
              "La note IA n'est pas encore calibrée pour ce style — mode gratuit disponible.",
            )}
          </p>
        )}
        <div
          className="flex flex-wrap gap-2"
          role="group"
          aria-label={t('games.sketchix.lobby.style', 'Style')}
        >
          {styles.map(({ key, label }) => (
            <button
              key={key}
              type="button"
              disabled={!isHost}
              className={chip(settings.style === key)}
              aria-pressed={settings.style === key}
              // Même règle que la page d'avant-partie : un style non calibré
              // ramène le mode IA en gratuit dans le même envoi.
              onClick={() =>
                onSettings({
                  style: key,
                  ...(settings.mode === 'ai' && !aiStyles.includes(key) ? { mode: 'free' } : {}),
                })
              }
            >
              {label}
            </button>
          ))}
        </div>
        <div
          className="flex flex-wrap gap-2"
          role="group"
          aria-label={t('games.sketchix.lobby.hardcore', 'Hardcore')}
        >
          {hardcores.map(({ key, label }) => (
            <button
              key={String(key)}
              type="button"
              disabled={!isHost}
              className={chip(settings.hardcore === key)}
              aria-pressed={settings.hardcore === key}
              onClick={() => onSettings({ hardcore: key })}
            >
              {label}
            </button>
          ))}
        </div>
        <div
          className="flex flex-wrap gap-2"
          role="group"
          aria-label={t('games.sketchix.lobby.difficulty', 'Difficulté')}
        >
          {(['Easy', 'Normal', 'Hard'] as const).map((d) => (
            <button
              key={d}
              type="button"
              disabled={!isHost}
              className={chip(settings.difficulty === d)}
              aria-pressed={settings.difficulty === d}
              onClick={() => onSettings({ difficulty: d })}
            >
              {d}
            </button>
          ))}
        </div>
        <div
          className="flex flex-wrap gap-2"
          role="group"
          aria-label={t('games.sketchix.lobby.seconds', 'Durée')}
        >
          {([30, 60, 90, 120] as const).map((s) => (
            <button
              key={s}
              type="button"
              disabled={!isHost}
              className={chip(settings.round_seconds === s)}
              aria-pressed={settings.round_seconds === s}
              onClick={() => onSettings({ round_seconds: s })}
            >
              {s} s
            </button>
          ))}
        </div>
        <div
          className="flex flex-wrap gap-2"
          role="group"
          aria-label={t('games.sketchix.lobby.rounds', 'Manches')}
        >
          {[1, 2, 3, 4, 5].map((n) => (
            <button
              key={n}
              type="button"
              disabled={!isHost}
              className={chip(settings.rounds === n)}
              aria-pressed={settings.rounds === n}
              onClick={() => onSettings({ rounds: n })}
            >
              {n}
            </button>
          ))}
        </div>
        {isHost && (
          <button
            type="button"
            onClick={onStart}
            className="w-full py-4 rounded-xl bg-shu hover:bg-shu-bright text-on-accent font-manga font-black italic uppercase tracking-widest text-lg flex items-center justify-center gap-2 border-none cursor-pointer"
          >
            <Play className="w-5 h-5" /> {t('games.sketchix.lobby.start', 'Lancer la manche')}
          </button>
        )}
      </section>
    </div>
  );
};
