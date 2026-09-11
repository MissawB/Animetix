import React from 'react';
import { useTranslation } from 'react-i18next';
import type { SketchixCharacter } from './sketchixTypes';

export const SketchixReference: React.FC<{
  character: SketchixCharacter;
  roundIndex: number;
  rounds: number;
}> = ({ character, roundIndex, rounds }) => {
  const { t } = useTranslation();
  return (
    <figure className="rounded-2xl border border-surface-text/10 bg-surface-card p-4 flex flex-col gap-3">
      <figcaption className="text-[10px] font-black uppercase tracking-[0.3em] text-surface-muted">
        {t('games.sketchix.reference.round', 'Manche {{i}} / {{n}}', { i: roundIndex, n: rounds })}
      </figcaption>
      <img
        src={character.image}
        alt={character.title}
        className="w-full max-w-[512px] aspect-square object-contain rounded-xl bg-surface-bg"
      />
      <p className="font-manga text-2xl font-black italic uppercase tracking-tight text-surface-text">
        {character.title}
      </p>
    </figure>
  );
};
