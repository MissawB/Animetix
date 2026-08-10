import React from 'react';
import {
  WORKED_TURN,
  bits,
  type CandidateQuestion,
  type DeliveredResult,
} from '../data/bedLlmApplication';

/**
 * Un tour réel, avec ses chiffres — l'élément central de la page.
 *
 * Une forme fermée a ceci de particulier qu'elle se vérifie : l'entropie avant,
 * les deux entropies possibles après, leur espérance, et l'écart qui EST le
 * gain annoncé. Le lecteur refait la soustraction. C'est la démonstration la
 * plus courte que le calcul est exact et non estimé, et elle ne demande aucune
 * confiance envers la page.
 */

/**
 * Une cellule chiffrée qui garde son intitulé sous ~700 px, là où les colonnes
 * disparaissent : un nombre sans étiquette ne veut rien dire.
 */
const Figure: React.FC<{
  label: string;
  children: React.ReactNode;
  emphasis?: boolean;
}> = ({ label, children, emphasis }) => (
  <p
    className={`font-mono text-sm tabular-nums ${
      emphasis ? 'font-semibold text-surface-text' : 'text-[#6B7280] dark:text-[#767C8C]'
    }`}
  >
    <span className="mr-1.5 text-[10px] font-normal uppercase tracking-[0.14em] text-[#6B7280] dark:text-[#767C8C] md:hidden">
      {label}
    </span>
    {children}
  </p>
);

/** Barre d'entropie : le budget d'information restant, en bits. */
const EntropyBar: React.FC<{ bits: number; total: number; tone: 'full' | 'left' }> = ({
  bits,
  total,
  tone,
}) => (
  <div className="h-2 w-full overflow-hidden rounded-[2px] bg-surface-text/10" aria-hidden>
    <div
      className={`h-full ${tone === 'full' ? 'bg-surface-text/40' : 'bg-shu'}`}
      style={{ width: `${(bits / total) * 100}%` }}
    />
  </div>
);

const LedgerRow: React.FC<{
  label: string;
  value: number;
  note?: string;
  emphasis?: boolean;
}> = ({ label, value, note, emphasis }) => (
  <div className="grid grid-cols-[1fr_4.5rem] items-baseline gap-x-4 gap-y-1 py-2 md:grid-cols-[13rem_5rem_1fr]">
    <p className={`text-sm ${emphasis ? 'font-semibold' : ''}`}>{label}</p>
    <p
      className={`text-right font-mono text-sm tabular-nums md:text-left ${
        emphasis ? 'font-semibold text-accent-ink' : ''
      }`}
    >
      {bits(value, 3)}
    </p>
    <div className="col-span-2 md:col-span-1 md:pt-1.5">
      <EntropyBar
        bits={value}
        total={WORKED_TURN.entropyBefore}
        tone={emphasis ? 'left' : 'full'}
      />
      {note && (
        <p className="mt-1 font-mono text-[10px] uppercase tracking-[0.14em] text-[#6B7280] dark:text-[#767C8C]">
          {note}
        </p>
      )}
    </div>
  </div>
);

export const EntropyLedger: React.FC = () => (
  <div>
    <LedgerRow
      label="Avant la question"
      value={WORKED_TURN.entropyBefore}
      note={`${WORKED_TURN.items} œuvres également probables`}
    />
    <LedgerRow label="Si la réponse est oui" value={WORKED_TURN.entropyIfYes} />
    <LedgerRow label="Si la réponse est non" value={WORKED_TURN.entropyIfNo} />
    <LedgerRow
      label="Espérance des deux"
      value={WORKED_TURN.entropyExpected}
      note="pondérée par la vraisemblance de chaque réponse"
    />
    <div className="mt-2 border-t border-surface-text/15 pt-3">
      <LedgerRow
        label="Gain d’information attendu"
        value={WORKED_TURN.gain}
        note="la différence — et c’est ce que le moteur maximise"
        emphasis
      />
    </div>
  </div>
);

export const CandidateTable: React.FC<{ rows: CandidateQuestion[] }> = ({ rows }) => (
  <div>
    <div className="hidden md:grid md:grid-cols-[1fr_6rem_5rem_5rem] md:gap-x-4 md:border-b md:border-surface-text/15 md:pb-2">
      {['Question', 'Axe', 'Couverture', 'Gain'].map((label) => (
        <p
          key={label}
          className="font-mono text-[10px] uppercase tracking-[0.14em] text-[#6B7280] dark:text-[#767C8C]"
        >
          {label}
        </p>
      ))}
    </div>
    {rows.map((row) => (
      <div
        key={row.id}
        className="grid grid-cols-2 gap-x-4 gap-y-1 border-t border-surface-text/10 py-3 md:grid-cols-[1fr_6rem_5rem_5rem] md:items-baseline"
      >
        <p className={`col-span-2 text-sm md:col-span-1 ${row.chosen ? 'font-semibold' : ''}`}>
          {row.question}
          {row.chosen && (
            <span className="ml-2 font-mono text-[10px] uppercase tracking-[0.14em] text-accent-ink">
              posée
            </span>
          )}
        </p>
        <p className="font-mono text-[11px] uppercase tracking-[0.14em] text-[#6B7280] dark:text-[#767C8C]">
          {row.namespace}
        </p>
        {/* Sous ~700 px les colonnes disparaissent : sans ces intitulés, « 51,0 % »
            et « 0,5308 » se retrouvent l'un sous l'autre sans rien qui les
            distingue. Un chiffre sans son étiquette ne veut rien dire. */}
        <p className="font-mono text-sm tabular-nums text-[#6B7280] dark:text-[#767C8C]">
          <span className="mr-1.5 text-[10px] uppercase tracking-[0.14em] md:hidden">
            couverture
          </span>
          {row.mass}
        </p>
        <p
          className={`font-mono text-sm tabular-nums ${
            row.chosen ? 'font-semibold text-accent-ink' : 'text-[#6B7280] dark:text-[#767C8C]'
          }`}
        >
          <span className="mr-1.5 text-[10px] font-normal uppercase tracking-[0.14em] text-[#6B7280] dark:text-[#767C8C] md:hidden">
            gain
          </span>
          {bits(row.bits, 4)}
        </p>
      </div>
    ))}
  </div>
);

/**
 * Ce que le moteur atteint, mesuré contre le plancher théorique.
 *
 * Comparer un moteur à `log2(N)` plutôt qu'à une version antérieure a un
 * avantage : la référence ne bouge pas et n'appartient à personne. L'écart
 * qu'on lit ici ne dépend d'aucune autre implémentation.
 */
export const DeliveredTable: React.FC<{ rows: DeliveredResult[] }> = ({ rows }) => (
  <div>
    <div className="hidden md:grid md:grid-cols-[7rem_6rem_7rem_7rem_6rem_1fr] md:gap-x-4 md:border-b md:border-surface-text/15 md:pb-2">
      {[
        'Difficulté',
        'Candidates',
        'Minimum',
        'Questions',
        'Écart',
        'Réussite (joueur faillible)',
      ].map((label) => (
        <p
          key={label}
          className="font-mono text-[10px] uppercase tracking-[0.14em] text-[#6B7280] dark:text-[#767C8C]"
        >
          {label}
        </p>
      ))}
    </div>
    {rows.map((row) => (
      <div
        key={row.id}
        className="grid grid-cols-2 gap-x-4 gap-y-1 border-t border-surface-text/10 py-3 md:grid-cols-[7rem_6rem_7rem_7rem_6rem_1fr] md:items-baseline"
      >
        <p className="col-span-2 font-semibold md:col-span-1">{row.difficulty}</p>
        <Figure label="candidates">{row.candidates}</Figure>
        <Figure label="minimum théorique">{bits(row.minimum, 2)}</Figure>
        <Figure label="questions posées" emphasis>
          {bits(row.asked, 2)}
        </Figure>
        <Figure label="écart">{row.overhead}</Figure>
        <Figure label="réussite, joueur faillible" emphasis>
          {row.noisyWinRate}
        </Figure>
      </div>
    ))}
  </div>
);
