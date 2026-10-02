import React from 'react';

export const StatusPill: React.FC<{ icon: React.ElementType; label: string; value: string }> = ({
  icon: Icon,
  label,
  value,
}) => (
  <div className="flex items-center gap-2.5 rounded-2xl border border-surface-text/5 bg-surface-card px-4 py-2.5 shadow-sm">
    <Icon aria-hidden className="w-4 h-4 text-surface-muted" />
    <div className="leading-none">
      {/* 9 px à 40 % d'opacité : contraste 2,5 (matin) et 3,5 (nuit), sous les
          4,5 exigés — relevé par axe le 2026-10-02. */}
      <p className="text-[10px] font-black uppercase tracking-widest text-surface-muted">{label}</p>
      <p className="text-sm font-black mt-0.5">{value}</p>
    </div>
  </div>
);
