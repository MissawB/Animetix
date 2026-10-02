import React from 'react';
import { useTranslation } from 'react-i18next';
import type { TFunction } from 'i18next';
import {
  Sparkles,
  Lock,
  Calendar,
  Globe,
  Tags,
  Shapes,
  Clapperboard,
  CaseSensitive,
  Hash,
  ScrollText,
} from 'lucide-react';
import type { ClassicHint, ClassicHintKey, ClassicHints } from '../../../types';

const ICONS: Record<ClassicHintKey, React.ElementType> = {
  year: Calendar,
  origin: Globe,
  tags: Tags,
  genres: Shapes,
  studio: Clapperboard,
  letter: CaseSensitive,
  words: Hash,
  desc: ScrollText,
};

/** Libellés par CLÉ, traduits : le serveur n'envoie que du français
 *  (« Année de sortie »), lu tel quel par un joueur en anglais. */
const LABELS: Record<ClassicHintKey, string> = {
  year: 'Année',
  origin: 'Origine',
  tags: 'Tags',
  genres: 'Genres',
  studio: 'Studio',
  letter: 'Première lettre',
  words: 'Mots du titre',
  desc: 'Description',
};

const hintLabel = (t: TFunction, key: ClassicHintKey) =>
  t(`games.classic.game.hint_label.${key}`, LABELS[key]);

/** Les ronds numérotés ①…⑧ : l'ordre choisi au lobby. */
const SEALS = ['①', '②', '③', '④', '⑤', '⑥', '⑦', '⑧'];

interface Props {
  hintKeys: ClassicHintKey[];
  hints: ClassicHints | undefined;
  guessCount: number;
  onReveal: (key: ClassicHintKey) => void;
  revealing: boolean;
}

/** La valeur révélée, mise en forme selon sa nature. */
const HintValue: React.FC<{ hintKey: ClassicHintKey; value: string; label: string }> = ({
  hintKey,
  value,
  label,
}) => {
  const { t } = useTranslation();
  // Le serveur rend « Inconnu » quand la fiche n'a pas l'information.
  if (value === 'Inconnu') {
    return (
      <p className="mt-2 text-sm italic text-surface-muted">
        {t('games.classic.game.hint_unknown', 'Inconnu pour cette œuvre')}
      </p>
    );
  }
  if (hintKey === 'tags' || hintKey === 'genres') {
    const chips = value
      .split(',')
      .map((s) => s.trim())
      .filter(Boolean);
    return (
      <ul aria-label={label} className="mt-2 flex flex-wrap gap-1.5">
        {chips.map((chip) => (
          <li
            key={chip}
            className="rounded-full border border-surface-text/20 bg-surface-bg px-2.5 py-1 text-xs font-bold text-surface-text"
          >
            {chip}
          </li>
        ))}
      </ul>
    );
  }
  if (hintKey === 'letter') {
    return (
      <p className="mt-1 font-manga text-4xl font-black italic leading-none text-surface-text">
        {value}
      </p>
    );
  }
  if (hintKey === 'words') {
    const count = Number.parseInt(value, 10);
    return (
      <p className="mt-2 text-base font-black text-surface-text">
        {Number.isFinite(count)
          ? t('games.classic.game.hint_words', {
              defaultValue: '{{count}} mots dans le titre',
              count,
            })
          : value}
      </p>
    );
  }
  if (hintKey === 'desc') {
    return <p className="mt-2 text-sm leading-relaxed text-surface-text">{value}</p>;
  }
  return <p className="mt-1.5 text-base font-black text-surface-text">{value}</p>;
};

/** Jauge en segments : un segment par essai à faire avant l'indice. */
const Segments: React.FC<{ done: number; total: number }> = ({ done, total }) => {
  const shown = Math.max(1, Math.min(total, 12));
  const filled = Math.round((Math.min(done, total) / Math.max(total, 1)) * shown);
  return (
    <div aria-hidden className="mt-2.5 flex gap-1">
      {Array.from({ length: shown }, (_, i) => (
        <span
          key={i}
          className={`h-1.5 flex-1 rounded-full ${i < filled ? 'bg-kin' : 'bg-surface-text/15'}`}
        />
      ))}
    </div>
  );
};

const HintCard: React.FC<{
  index: number;
  hintKey: ClassicHintKey;
  hint: ClassicHint | undefined;
  guessCount: number;
  onReveal: (key: ClassicHintKey) => void;
  revealing: boolean;
}> = ({ index, hintKey, hint, guessCount, onReveal, revealing }) => {
  const { t } = useTranslation();
  const Icon = ICONS[hintKey];
  const label = hintLabel(t, hintKey);
  const unlockAt = hint?.unlocks_at ?? 0;
  const ready = !!hint?.can_reveal && !hint?.revealed;
  const revealed = !!hint?.revealed;
  const left = Math.max(0, unlockAt - guessCount);

  return (
    <li
      className={`rounded-xl border p-3.5 transition-colors ${
        revealed
          ? 'border-surface-text/15 bg-surface-bg'
          : ready
            ? 'border-shu bg-shu/[0.05]'
            : 'border-surface-text/10 bg-surface-text/[0.02]'
      }`}
    >
      <div className="flex items-center gap-2">
        <span
          aria-hidden
          className={`font-manga text-base font-black ${revealed || ready ? 'text-accent-ink' : 'text-surface-muted'}`}
        >
          {SEALS[index] ?? index + 1}
        </span>
        <Icon
          aria-hidden
          className={`h-4 w-4 ${revealed || ready ? 'text-surface-text' : 'text-surface-muted'}`}
        />
        <span className="text-xs font-black uppercase tracking-wide text-surface-text">
          {label}
        </span>
        {!revealed && !ready && (
          <span className="ml-auto flex items-center gap-1 text-[11px] font-bold text-surface-muted">
            <Lock aria-hidden className="h-3 w-3" />
            {t('games.classic.game.hint_left', {
              defaultValue: 'Encore {{count}} essais',
              count: left,
            })}
          </span>
        )}
      </div>

      {revealed && hint?.value && <HintValue hintKey={hintKey} value={hint.value} label={label} />}

      {ready && (
        <button
          type="button"
          onClick={() => onReveal(hintKey)}
          disabled={revealing}
          aria-label={t('games.classic.game.reveal_named', {
            defaultValue: 'Révéler l’indice : {{label}}',
            label,
          })}
          className="mt-3 w-full rounded-lg bg-shu py-2 text-xs font-black uppercase tracking-widest text-on-accent transition-colors hover:bg-shu-bright disabled:opacity-50 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-warning-ink"
        >
          {t('games.classic.game.reveal', 'Révéler')}
        </button>
      )}

      {!revealed && !ready && <Segments done={guessCount} total={unlockAt} />}
    </li>
  );
};

/**
 * Les indices du mode classique, refaits le 2026-10-02 : fiches numérotées
 * dans l'ordre du lobby, trois états lisibles (verrouillé : « encore N
 * essais » et une jauge en segments ; prêt : un vrai bouton ; révélé : la
 * valeur mise en forme — puces, grande lettre, paragraphe), libellés traduits
 * par clé, et un en-tête qui dit la suite.
 */
export const ClassicHintsPanel: React.FC<Props> = ({
  hintKeys,
  hints,
  guessCount,
  onReveal,
  revealing,
}) => {
  const { t } = useTranslation();
  const revealedCount = hintKeys.filter((k) => hints?.[k]?.revealed).length;
  const anyReady = hintKeys.some((k) => hints?.[k]?.can_reveal && !hints?.[k]?.revealed);
  const nextLocked = hintKeys
    .map((k) => hints?.[k])
    .filter((h): h is ClassicHint => !!h && !h.can_reveal && !h.revealed)
    .map((h) => h.unlocks_at - guessCount)
    .filter((n) => n > 0)
    .sort((a, b) => a - b)[0];

  let status: string | null = null;
  if (hintKeys.length > 0) {
    if (anyReady) status = t('games.classic.game.hint_ready', 'Un indice est prêt');
    else if (nextLocked !== undefined)
      status = t('games.classic.game.hint_next', {
        defaultValue: 'Prochain indice dans {{count}} essais',
        count: nextLocked,
      });
    else if (revealedCount === hintKeys.length)
      status = t('games.classic.game.hint_all', 'Tous les indices sont révélés');
  }

  return (
    <section
      aria-label={t('games.classic.game.hints_title', 'Indices')}
      className="rounded-2xl border border-surface-text/10 bg-surface-card p-6"
    >
      <div className="mb-1 flex items-center gap-2 text-[11px] font-black uppercase tracking-widest text-surface-muted">
        <Sparkles aria-hidden className="h-4 w-4 text-warning-ink" />
        {t('games.classic.game.hints_title', 'Indices')}
        {hintKeys.length > 0 && (
          <span className="ml-auto text-surface-text">
            {revealedCount}/{hintKeys.length}
          </span>
        )}
      </div>
      {status && (
        <p aria-live="polite" className="mb-4 text-sm font-bold text-surface-text">
          {status}
        </p>
      )}

      {hintKeys.length === 0 ? (
        <p className="py-4 text-center text-xs font-bold text-surface-muted">
          {t('games.classic.game.no_hints', 'Aucun indice pour cette partie.')}
        </p>
      ) : (
        <ol className="space-y-2.5" aria-live="polite">
          {hintKeys.map((key, i) => (
            <HintCard
              key={key}
              index={i}
              hintKey={key}
              hint={hints?.[key]}
              guessCount={guessCount}
              onReveal={onReveal}
              revealing={revealing}
            />
          ))}
        </ol>
      )}
    </section>
  );
};
