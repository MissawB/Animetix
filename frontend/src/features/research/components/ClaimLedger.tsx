import React from 'react';
import type { DossierClaim } from '../data/eigDossier';

/**
 * Le registre des affirmations : ce qui a été publié, et ce qui a tenu.
 *
 * Une affirmation réfutée est **barrée, pas retirée**. C'est le dispositif
 * central de cette page : trois des affirmations listées ici sont des
 * affirmations de ce projet, et les effacer laisserait croire qu'elles n'ont
 * jamais été faites. Le lecteur doit pouvoir vérifier ce qu'on a corrigé —
 * pas seulement ce qu'on affiche aujourd'hui.
 *
 * Le verdict ne se lit JAMAIS à la couleur seule : il est écrit en toutes
 * lettres, et la rature le double sur les lignes réfutées.
 */
const ClaimRow: React.FC<{ claim: DossierClaim; delay: number }> = ({ claim, delay }) => {
  const refuted = claim.verdict === 'refuted';

  return (
    <li
      className="animate-register-rise grid gap-x-10 border-t border-surface-text/10 py-7 lg:grid-cols-[9rem_1fr]"
      style={{ animationDelay: `${delay}ms` }}
    >
      <div className="mb-3 lg:mb-0">
        <p className="font-mono text-[11px] tabular-nums text-[#6B7280] dark:text-[#767C8C]">
          {claim.date}
        </p>
        <p className="mt-0.5 font-mono text-[11px] leading-snug text-[#6B7280]/80 dark:text-[#767C8C]/80">
          {claim.origin}
        </p>
      </div>

      <div>
        <div className="flex flex-wrap items-start gap-x-4 gap-y-2">
          <span
            className={`shrink-0 border px-1.5 py-0.5 font-mono text-[10px] uppercase tracking-[0.18em] ${
              refuted ? 'border-shu/50 text-accent-ink' : 'border-kon/50 text-info-ink'
            }`}
          >
            {refuted ? 'réfuté' : 'confirmé'}
          </span>
          <p
            className={`min-w-0 flex-1 text-lg font-semibold leading-snug tracking-tight ${
              refuted ? 'line-through decoration-shu decoration-2' : ''
            }`}
          >
            {claim.claim}
          </p>
        </div>

        <div
          className={`mt-3 max-w-2xl border-l-2 pl-3.5 ${refuted ? 'border-shu' : 'border-kon'}`}
        >
          <p className="text-sm leading-relaxed text-[#6B7280] dark:text-[#767C8C]">
            <span className="sr-only">
              {refuted ? 'Ce qui la réfute : ' : 'Ce qui la confirme : '}
            </span>
            {claim.evidence}
          </p>
        </div>
      </div>
    </li>
  );
};

export const ClaimLedger: React.FC<{ claims: DossierClaim[] }> = ({ claims }) => (
  <ol>
    {claims.map((claim, index) => (
      <ClaimRow key={claim.id} claim={claim} delay={Math.min(index * 60, 320)} />
    ))}
  </ol>
);

export default ClaimLedger;
