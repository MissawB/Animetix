import React from 'react';
import { useTranslation } from 'react-i18next';

/** One embedding-drift entry: status pill + KS-test p-value + sample size.
 *  Or = sain (voix données), vermillon = alerte, graphite = indéterminé. */
export const DriftAuditCard: React.FC<{
  name: string;
  info: { status: string; p_value?: number; sample_size?: number };
}> = ({ name, info }) => {
  const { t } = useTranslation();
  const statusClass =
    info.status === 'healthy'
      ? 'border-warning-ink/40 text-warning-ink'
      : info.status === 'alert'
        ? 'border-shu/40 text-accent-ink'
        : 'border-surface-text/15 text-surface-muted';
  return (
    <div className="flex flex-col gap-4 rounded-2xl border border-surface-text/10 bg-surface-card p-6 transition-colors hover:border-[#5D7FD3]/40">
      <div className="flex items-center justify-between">
        <span className="text-xs font-black uppercase italic tracking-widest text-surface-text">
          {name}
        </span>
        <span
          className={`rounded-full border px-2.5 py-0.5 text-[9px] font-black uppercase tracking-widest ${statusClass}`}
        >
          {info.status}
        </span>
      </div>
      <div className="flex items-end justify-between">
        <div>
          <p className="mb-1 text-[8px] font-black uppercase text-surface-muted">
            P-Value (KS Test)
          </p>
          <p
            className={`font-manga text-2xl font-black italic ${
              info.p_value == null
                ? 'text-surface-muted'
                : info.p_value < 0.05
                  ? 'text-accent-ink'
                  : 'text-warning-ink'
            }`}
          >
            {info.p_value != null ? info.p_value.toFixed(4) : 'N/A'}
          </p>
        </div>
        <div className="text-right">
          <p className="mb-1 text-[8px] font-black uppercase text-surface-muted">
            {t('social.transparency.sample', 'Échantillon')}
          </p>
          <p className="text-sm font-bold uppercase tracking-tighter text-surface-text">
            {info.sample_size != null ? `${info.sample_size} items` : '—'}
          </p>
        </div>
      </div>
    </div>
  );
};
