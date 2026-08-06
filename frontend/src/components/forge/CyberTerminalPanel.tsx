import React from 'react';

/** Panneau d'atelier de la Forge (édition de nuit) : papier d'encre, coins
 *  print. Le nom historique est conservé pour éviter le churn d'imports. */
export const CyberTerminalPanel: React.FC<{ children: React.ReactNode; className?: string }> = ({
  children,
  className,
}) => (
  <div
    className={`rounded-2xl border border-surface-text/10 bg-surface-card p-7 shadow-xl shadow-black/30 md:p-8 ${className ?? ''}`}
  >
    {children}
  </div>
);
