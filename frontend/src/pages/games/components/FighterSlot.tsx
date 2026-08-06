import React from 'react';
import { useTranslation } from 'react-i18next';
import { Swords, X } from 'lucide-react';
import { ArenaCharacter } from '../../../types';

export type Slot = 'A' | 'B';

/** Les deux camps du kōhaku : A = rouge (shu), B = blanc (papier). */
const slotTheme = (slot: Slot) =>
  slot === 'A'
    ? {
        ring: 'border-shu',
        soft: 'border-shu/25 bg-shu/5',
        text: 'text-accent-ink',
      }
    : {
        ring: 'border-surface-text',
        soft: 'border-surface-text/25 bg-surface-text/5',
        text: 'text-surface-text',
      };

export const FighterSlot: React.FC<{
  slot: Slot;
  char: ArenaCharacter | null;
  active: boolean;
  onActivate: () => void;
  onClear: () => void;
}> = ({ slot, char, active, onActivate, onClear }) => {
  const { t } = useTranslation();
  const theme = slotTheme(slot);
  return (
    <div
      role="button"
      tabIndex={0}
      onClick={onActivate}
      onKeyDown={(e) => {
        if (e.key === 'Enter' || e.key === ' ') {
          e.preventDefault();
          onActivate();
        }
      }}
      className={`relative w-full text-left rounded-2xl border-2 overflow-hidden transition-all aspect-[3/4] cursor-pointer focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-warning-ink ${
        active ? `${theme.ring} shadow-2xl scale-[1.02]` : theme.soft
      }`}
    >
      {char ? (
        <>
          <img
            src={char.image}
            alt={char.name}
            className="absolute inset-0 w-full h-full object-cover"
            loading="lazy"
          />
          <div className="absolute inset-0 bg-gradient-to-t from-black via-black/40 to-transparent" />
          <button
            type="button"
            onClick={(e) => {
              e.stopPropagation();
              onClear();
            }}
            className="absolute top-3 right-3 z-10 w-8 h-8 grid place-items-center rounded-full bg-black/60 text-surface-text hover:bg-shu transition-colors"
            aria-label={t('games.vs_battle.remove_fighter', 'Retirer le combattant')}
          >
            <X className="w-4 h-4" />
          </button>
          <div className="absolute bottom-0 left-0 right-0 p-4 z-10">
            <p className="font-black italic manga-font uppercase text-surface-text leading-tight text-base sm:text-lg break-words">
              {char.name}
            </p>
            <p className="text-[10px] font-black uppercase tracking-widest text-surface-muted leading-snug break-words mt-1">
              {char.franchise}
            </p>
          </div>
        </>
      ) : (
        <div className="absolute inset-0 flex flex-col items-center justify-center gap-3 p-4 text-center">
          <div
            className={`w-14 h-14 rounded-xl grid place-items-center ${theme.soft} border-2 ${active ? theme.ring : ''}`}
          >
            <Swords className={`w-7 h-7 ${theme.text}`} />
          </div>
          <p className={`font-black italic uppercase ${theme.text}`}>
            {t('games.vs_battle.challenger', { defaultValue: 'Challenger {{slot}}', slot })}
          </p>
          <p className="text-[10px] font-bold uppercase tracking-widest text-surface-muted">
            {active
              ? t('games.vs_battle.choose_below', 'Choisis ci-dessous')
              : t('games.vs_battle.tap_to_select', 'Touche pour sélectionner')}
          </p>
        </div>
      )}
    </div>
  );
};
