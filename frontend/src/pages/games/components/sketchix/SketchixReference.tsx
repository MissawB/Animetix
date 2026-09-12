import React from 'react';
import { useTranslation } from 'react-i18next';
import type { SketchixSubject } from './sketchixTypes';

export const SketchixReference: React.FC<{
  subject: SketchixSubject;
  roundIndex: number;
  rounds: number;
}> = ({ subject, roundIndex, rounds }) => {
  const { t } = useTranslation();
  return (
    <figure className="rounded-2xl border border-surface-text/10 bg-surface-card p-4 flex flex-col gap-3">
      <figcaption className="text-[10px] font-black uppercase tracking-[0.3em] text-surface-muted">
        {t('games.sketchix.reference.round', 'Manche {{i}} / {{n}}', { i: roundIndex, n: rounds })}
      </figcaption>
      <img
        src={subject.image}
        alt={subject.title}
        className="w-full max-w-[512px] aspect-square object-contain rounded-xl bg-surface-bg"
      />
      <p className="font-manga text-2xl font-black italic uppercase tracking-tight text-surface-text">
        {subject.title}
      </p>
      {subject.caption && (
        <p className="text-sm text-surface-muted">
          <span className="font-black uppercase tracking-widest text-[10px] text-accent-ink">
            {t('games.sketchix.reference.hint', 'Indice')}
          </span>{' '}
          {subject.caption}
        </p>
      )}
    </figure>
  );
};
