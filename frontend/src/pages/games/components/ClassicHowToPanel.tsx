import React from 'react';
import { useTranslation } from 'react-i18next';
import { Target } from 'lucide-react';
import type { HeatConfig } from './ClassicGuessTrail';

interface Props {
  howTo: { t: string; d: string }[];
  heat: Record<string, HeatConfig>;
  heatLegend: { key: string; range: string }[];
}

export const ClassicHowToPanel: React.FC<Props> = ({ howTo, heat, heatLegend }) => {
  const { t } = useTranslation();
  return (
    <div className="rounded-2xl border border-surface-text/10 bg-surface-card p-6">
      <div className="flex items-center gap-2 text-[11px] font-black uppercase tracking-widest text-surface-muted mb-5">
        <Target className="w-4 h-4 text-accent-ink" />{' '}
        {t('games.classic.game.how_to_title', 'Comment jouer')}
      </div>
      <ol className="space-y-4">
        {howTo.map((s, i) => (
          <li key={s.t} className="flex gap-3.5">
            <span className="shrink-0 w-7 h-7 rounded-lg bg-shu/12 text-accent-ink grid place-items-center font-black text-sm">
              {i + 1}
            </span>
            <div>
              <p className="font-black text-sm leading-tight text-surface-text">{s.t}</p>
              <p className="text-xs font-medium text-surface-muted leading-snug mt-0.5">{s.d}</p>
            </div>
          </li>
        ))}
      </ol>

      <div className="mt-6 pt-5 border-t border-surface-text/10">
        <p className="text-[10px] font-black uppercase tracking-widest text-surface-muted mb-3">
          {t('games.classic.game.heat_scale', 'Échelle de chaleur')}
        </p>
        <div className="grid grid-cols-4 gap-2">
          {heatLegend.map(({ key, range }) => (
            <div key={key} className="text-center">
              <div className={`h-1.5 rounded-full ${heat[key].bar} mb-1.5`} />
              <p className="text-[10px] font-black uppercase leading-none text-surface-text">
                {heat[key].label}
              </p>
              <p className="text-[9px] font-bold text-surface-muted tabular-nums mt-0.5">{range}</p>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};
