import React from 'react';
import { ShieldAlert } from 'lucide-react';
import { LabPanel, LabStat } from './shared/LabKit';

/** Empreinte du débat, telle que `extract_fingerprint` la produit côté back. Il
 *  en renvoie davantage ; on ne déclare que ce qu'on affiche. */
export interface SentinelFingerprint {
  margin?: number;
  minority_size?: number;
  conformity?: number;
  top_dissent_relevance?: number;
}

export interface SentinelBlock {
  /** Un tour de révision a réellement eu lieu (acceptation à marge fine). */
  triggered: boolean;
  /** Le verdict a été renversé pour de bon — jamais vrai en mode `shadow`. */
  flipped: boolean;
  /** Décision du décideur, que le mode l'ait appliquée ou non. Sans elle, le
   *  mode `shadow` est illisible : `flipped` y vaut toujours `false`, donc
   *  « verdict confirmé » et « renversement envisagé mais bloqué par le mode »
   *  sont indiscernables — or c'est ce second cas que `shadow` sert à produire. */
  would_flip?: boolean;
  mode?: string;
  fingerprint?: SentinelFingerprint;
}

type SentinelVerdict = {
  title: string;
  body: string;
  tone: 'gold' | 'paper' | 'shu';
};

/** Trois lectures possibles d'un examen déclenché. L'ordre compte : un
 *  renversement effectif prime sur un renversement seulement envisagé. */
const sentinelVerdict = (sentinel: SentinelBlock): SentinelVerdict => {
  if (sentinel.flipped) {
    return {
      title: 'Verdict renversé',
      body: "Le fait passait de justesse, mais un expert que le routeur juge central a maintenu sa dissidence après avoir vu le décompte. Le sentinel a annulé l'acceptation : le fait n'entre pas au Knowledge Graph.",
      tone: 'shu',
    };
  }
  if (sentinel.would_flip) {
    return {
      title: 'Renversement envisagé — non appliqué (mode observation)',
      body: 'Le sentinel aurait annulé cette acceptation, mais il tourne en mode observation : il calcule et journalise sans jamais toucher au verdict. Le fait est donc bien accepté, malgré la dissidence relevée ci-dessous.',
      tone: 'gold',
    };
  }
  return {
    title: "Verdict d'origine confirmé",
    body: "L'acceptation passait de justesse, le sentinel a donc rouvert le débat pour un second tour — aucun dissident n'a tenu sa position. Le verdict initial tient.",
    tone: 'paper',
  };
};

const asPoints = (value: number | undefined) =>
  value === undefined ? '—' : `${(value * 100).toFixed(1)} pts`;

const asRatio = (value: number | undefined) => (value === undefined ? '—' : value.toFixed(2));

const TONE_CLASS: Record<SentinelVerdict['tone'], string> = {
  shu: 'text-accent-ink',
  gold: 'text-warning-ink',
  paper: 'text-surface-text',
};

/**
 * Rend le contre-pouvoir du consensus : ce que le Minority Sentinel a fait, ou
 * seulement envisagé de faire, sur cette décision.
 *
 * Pourquoi il existe : un renversement change `is_recorded` sans rien changer au
 * score affiché. Sans ce panneau, la page annonçait « Fait rejeté » juste à côté
 * d'un consensus pondéré supérieur au seuil de 70 % affiché dans le même écran —
 * une contradiction inexplicable, sur une action facturée en Bx.
 *
 * L'appelant ne rend ce composant que si `sentinel.triggered` : hors marge fine,
 * aucun second tour n'a lieu et il n'y a rien à raconter.
 */
export const SwarmSentinelPanel: React.FC<{ sentinel: SentinelBlock }> = ({ sentinel }) => {
  const verdict = sentinelVerdict(sentinel);

  return (
    <div data-testid="sentinel-panel">
      <LabPanel
        title="Contre-pouvoir — le dissident a-t-il tenu ?"
        corner={
          <span className="flex items-center gap-1.5" data-testid="sentinel-mode">
            <ShieldAlert className="h-3.5 w-3.5" aria-hidden="true" /> {sentinel.mode ?? '—'}
          </span>
        }
      >
        <p
          data-testid="sentinel-verdict"
          className={`font-manga text-lg font-black uppercase italic leading-tight ${TONE_CLASS[verdict.tone]}`}
        >
          {verdict.title}
        </p>
        <p className="mt-3 text-sm leading-relaxed text-surface-muted">{verdict.body}</p>

        <div className="mt-6 grid grid-cols-1 gap-6 md:grid-cols-3">
          <LabStat
            label="Marge au seuil"
            value={asPoints(sentinel.fingerprint?.margin)}
            tone={verdict.tone}
          />
          <LabStat label="Experts dissidents" value={sentinel.fingerprint?.minority_size ?? '—'} />
          <LabStat
            label="Pertinence du dissident"
            value={asRatio(sentinel.fingerprint?.top_dissent_relevance)}
          />
        </div>

        <p className="mt-6 text-xs leading-relaxed text-surface-muted">
          Une acceptation qui ne dépasse le seuil que d&apos;un cheveu rouvre le débat : les experts
          revotent en connaissant le décompte. Celui qui{' '}
          <span className="font-bold text-surface-text">se rallie n&apos;apporte rien</span> —
          c&apos;est du conformisme. Celui qui{' '}
          <span className="font-bold text-surface-text">tient sa position</span>, et dont le routeur
          juge le domaine central, peut faire tomber le consensus à lui seul.
        </p>
      </LabPanel>
    </div>
  );
};

export default SwarmSentinelPanel;
