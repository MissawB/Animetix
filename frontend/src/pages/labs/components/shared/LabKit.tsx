import React from 'react';
import { useTranslation } from 'react-i18next';
import { AnimatedPage } from '../../../../components/ui/AnimatedPage';

/**
 * LabKit — le système visuel commun des pages Labs, dans la grammaire du
 * magazine : tampon kanji, titre-phrase, prose 17 px, barres d'encre pour
 * les rubriques, champs soulignés, blancs écrits en toutes lettres. Fond
 * `surface-bg`, texte `surface-text`, deux encres d'accent : shu
 * (`accent-ink`, actions et rubriques) et or (`warning-ink`, mesures).
 * Toute page lab se compose de : LabPage > LabHeader + panneaux + LabGuide.
 *
 * Refait le 2026-09-12 : l'ancien kit (eyebrow en capitales espacées,
 * halftone, panneaux-cartes arrondis, pilules, « Guide & Protocole 手順 »)
 * portait à lui seul le vocabulaire « protocole » de 23 pages ; le changer
 * ici les change toutes.
 */

/** Encres de marque INVARIANTES, converties en tokens pour leur usage en
 *  TEXTE (bordure + couleur de sceau dans `AIDebateArenaPage`). */
export const SHU = 'rgb(var(--color-accent-ink))';
export const GOLD = 'rgb(var(--color-warning-ink))';

/** Quatrième encre d'imprimeur (ai/gunjō, l'indigo des estampes) — réservée
 *  aux familles de labs, jamais aux actions. */
export const AI_INDIGO = 'rgb(var(--color-info-ink))';

/** Les trois encres de sceau : shu (protocoles), kin (forge), ai (cognition).
 *  Consommées par `SingularityLabCard` en `style={{ borderColor, color }}` —
 *  rôle TEXTE, donc les tokens qui basculent avec le thème. */
export type SealInk = 'shu' | 'kin' | 'ai';
export const SEAL_INKS: Record<SealInk, string> = {
  shu: SHU,
  kin: GOLD,
  ai: AI_INDIGO,
};

/** Champ de saisie standard (input / textarea / select) : souligné. */
export const LAB_INPUT =
  'w-full rounded-none border-0 border-b-[3px] border-surface-text bg-transparent px-1 py-2 text-[17px] text-surface-text outline-none placeholder:text-surface-muted focus:border-accent-ink';

/** Libellé de champ. */
export const LAB_LABEL = 'block text-[15px] font-semibold text-surface-text';

/** Action principale (lance le protocole). */
export const LAB_CTA =
  'inline-flex w-full items-center justify-center gap-2 rounded-[2px] bg-shu px-5 py-3 font-manga text-base font-black uppercase italic text-on-accent transition-colors hover:bg-shu-bright disabled:cursor-not-allowed disabled:opacity-50 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent-ink border-none cursor-pointer';

/** Action secondaire : bouton calme, bordé d'encre. */
export const LAB_BTN_GHOST =
  'inline-flex items-center gap-2 rounded-[2px] border-2 border-surface-text px-4 py-2 font-manga text-sm font-black uppercase italic text-surface-text transition-colors hover:bg-surface-text hover:text-surface-bg focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent-ink bg-transparent cursor-pointer';

/** Coquille de page : fond, conteneur, animation d'entrée. La barre de nav
 *  est `sticky` et prend sa place dans le flux : pas de marge haute à ajouter. */
export const LabPage: React.FC<{ children: React.ReactNode; wide?: boolean }> = ({
  children,
  wide = false,
}) => (
  <div className="min-h-[calc(100vh-64px)] w-full bg-surface-bg text-surface-text">
    <AnimatedPage>
      <div
        className={`relative mx-auto px-6 py-14 md:py-20 ${wide ? 'max-w-[110rem]' : 'max-w-7xl'}`}
      >
        {children}
      </div>
    </AnimatedPage>
  </div>
);

interface LabHeaderProps {
  /** Code du protocole, ex. "Protocole · Swarm" — factuel, rendu en ligne simple. */
  code: string;
  /** Titre ; `accent` est la suite du titre, dans la même encre. */
  title: string;
  accent?: string;
  /** Une ou deux phrases en français courant — pas de majuscules criées. */
  lede: string;
  /** Sceau du lab (kanji, cf. labHubData.glyph) ; 実験 par défaut. */
  glyph?: string;
}

/** L'en-tête d'un lab : tampon, titre-phrase, ligne de code, lede en prose. */
export const LabHeader: React.FC<LabHeaderProps> = ({
  code,
  title,
  accent,
  lede,
  glyph = '実験',
}) => (
  <header className="mb-12">
    <div className="flex items-start gap-4">
      <span className="explore-stamp -rotate-2 mt-2 shrink-0" aria-hidden>
        {glyph}
      </span>
      <h1 className="font-manga font-black italic uppercase tracking-tighter text-4xl md:text-5xl lg:text-6xl leading-[0.95] max-w-[18ch] text-surface-text">
        {title}
        {accent && <span> {accent}</span>}
        <span aria-hidden>.</span>
      </h1>
    </div>
    <p className="mt-3 text-[13px] text-surface-muted">{code}</p>
    <p className="mt-4 max-w-[62ch] text-[17px] leading-[1.65] text-surface-text">{lede}</p>
  </header>
);

interface LabPanelProps {
  title?: string;
  children: React.ReactNode;
  className?: string;
  /** Coin annoté du panneau (ex. état, compteur) — voix données. */
  corner?: React.ReactNode;
}

/** Rubrique d'instrument : une barre d'encre, un titre, le contenu. */
export const LabPanel: React.FC<LabPanelProps> = ({ title, children, className = '', corner }) => (
  <section className={className}>
    {(title || corner) && (
      <div className="mb-5 flex items-center gap-4">
        {title && (
          <h3 className="flex items-center gap-3 font-manga text-lg font-black uppercase italic tracking-tight text-surface-text">
            <span className="h-5 w-1.5 flex-none bg-shu" aria-hidden />
            {title}
          </h3>
        )}
        <span className="h-px flex-1 bg-surface-text/15" aria-hidden />
        {corner && <span className="text-[13px] text-surface-muted">{corner}</span>}
      </div>
    )}
    {children}
  </section>
);

interface LabStatProps {
  label: string;
  value: React.ReactNode;
  /** gold = mesure clé, paper = neutre, shu = alerte/verdict. */
  tone?: 'gold' | 'paper' | 'shu';
  className?: string;
}

/** Une mesure : le chiffre, son libellé en mots, un filet au-dessus. */
export const LabStat: React.FC<LabStatProps> = ({
  label,
  value,
  tone = 'paper',
  className = '',
}) => {
  const toneClass =
    tone === 'gold' ? 'text-warning-ink' : tone === 'shu' ? 'text-accent-ink' : 'text-surface-text';
  return (
    <div className={`border-t-2 border-surface-text pt-3 ${className}`}>
      <p className={`font-manga text-3xl font-black italic leading-none ${toneClass}`}>{value}</p>
      <p className="mt-1.5 text-[15px] text-surface-muted">{label}</p>
    </div>
  );
};

interface LabEmptyProps {
  /** Conservé pour compatibilité ; un blanc s'écrit en mots, pas en icône. */
  icon?: React.ReactNode;
  title: string;
  /** Dit quoi faire pour démarrer — un écran vide est une invitation à agir. */
  hint: string;
}

/** État vide : une phrase, en mots. */
export const LabEmpty: React.FC<LabEmptyProps> = ({ title, hint }) => (
  <div className="flex h-full min-h-[12rem] flex-col justify-center py-8">
    <p className="text-[17px] font-semibold leading-[1.65] text-surface-text">{title}</p>
    <p className="mt-1 max-w-[62ch] text-[17px] leading-[1.65] text-surface-muted">{hint}</p>
  </div>
);

interface LabWaitProps {
  /** Vrai tant que l'appel long est en cours. */
  active: boolean;
  className?: string;
}

const formatElapsed = (s: number) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;

/**
 * Le temps qui passe pendant un appel long en flux. Mesuré en prod le
 * 2026-09-19 : un lab lourd rend son résultat après 82 s, 273 s, 357 s ; un
 * modèle jamais chargé peut demander plus de dix minutes. Un sablier muet
 * pendant six minutes fait fermer l'onglet — et le travail continue sans
 * personne pour le recevoir. Le compteur bouge chaque seconde sans annonce
 * vocale ; la phrase d'explication, elle, est annoncée une fois, à la minute.
 */
export const LabWait: React.FC<LabWaitProps> = ({ active, className = '' }) => {
  const { t } = useTranslation();
  const [elapsed, setElapsed] = React.useState(0);
  React.useEffect(() => {
    if (!active) return undefined;
    const startedAt = Date.now();
    const id = window.setInterval(() => {
      setElapsed(Math.floor((Date.now() - startedAt) / 1000));
    }, 1000);
    return () => {
      window.clearInterval(id);
      setElapsed(0);
    };
  }, [active]);
  if (!active) return null;
  return (
    <div className={`mt-4 text-center ${className}`}>
      <p className="text-[15px] tabular-nums text-surface-muted" aria-hidden="true">
        {t('labs.wait.elapsed', 'En cours depuis {{time}}', { time: formatElapsed(elapsed) })}
      </p>
      <p
        role="status"
        className="mx-auto mt-2 max-w-[48ch] text-[15px] leading-[1.6] text-surface-muted"
      >
        {elapsed >= 60
          ? t(
              'labs.wait.long',
              "Le moteur charge peut-être son modèle : jusqu'à plusieurs minutes au premier appel. Rien n'est débité tant que le résultat n'est pas rendu.",
            )
          : ''}
      </p>
    </div>
  );
};

interface LabGuideStep {
  title: string;
  body: string;
}

interface LabGuideProps {
  /** Étapes, dans l'ordre réel d'utilisation du lab. */
  steps: LabGuideStep[];
  /** Note de fin (ce que le système fait des résultats). */
  note?: string;
}

/**
 * Comment ça marche : la section de pied de page commune à tous les labs.
 * La numérotation est une vraie séquence : l'ordre des étapes est l'ordre
 * d'utilisation.
 */
export const LabGuide: React.FC<LabGuideProps> = ({ steps, note }) => {
  const { t } = useTranslation();
  return (
    <section aria-labelledby="lab-guide" className="mt-20">
      <h2
        id="lab-guide"
        className="font-manga text-xl font-black uppercase italic tracking-tight text-surface-text md:text-2xl"
      >
        {t('labs.kit.how_it_works', 'Comment ça marche')}
      </h2>
      <div className="mt-6 grid grid-cols-1 gap-10 md:grid-cols-2">
        <ol className="max-w-[62ch] border-t-2 border-surface-text">
          {steps.map((step, i) => (
            <li
              key={step.title}
              className="grid grid-cols-[2rem_minmax(0,1fr)] gap-3 border-b border-dotted border-surface-text/40 py-3"
            >
              <span
                className="font-manga text-xl font-black italic leading-none text-accent-ink"
                aria-hidden
              >
                {i + 1}
              </span>
              <div>
                <h3 className="text-[15px] font-semibold text-surface-text">{step.title}</h3>
                <p className="mt-0.5 text-[15px] leading-snug text-surface-muted">{step.body}</p>
              </div>
            </li>
          ))}
        </ol>
        {note && (
          <p className="max-w-[62ch] self-start border-l-[3px] border-shu pl-5 text-[15px] leading-[1.65] text-surface-text">
            {note}
          </p>
        )}
      </div>
    </section>
  );
};
