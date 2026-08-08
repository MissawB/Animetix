import React from 'react';
import { AnimatedPage } from '../../../../components/ui/AnimatedPage';

/**
 * LabKit — le système visuel commun des pages Labs (« cahier de protocoles »
 * de l'édition de nuit). Fond `surface-bg`, texte `surface-text`, deux encres
 * d'accent : shu (`accent-ink`, voix éditoriale) et or (`warning-ink`, voix
 * données). Toute page lab se compose de : LabPage > LabHeader + panneaux +
 * LabGuide en pied de page.
 */

/** Encres de marque INVARIANTES, converties en tokens pour leur usage en
 *  TEXTE (bordure + couleur de sceau dans `AIDebateArenaPage`). */
export const SHU = 'rgb(var(--color-accent-ink))';
export const GOLD = 'rgb(var(--color-warning-ink))';

/** Les trois encres de sceau : shu (protocoles), kin (forge), ai (cognition).
 *  Consommées par `SingularityLabCard` en `style={{ borderColor, color }}` —
 *  rôle TEXTE, donc les tokens qui basculent avec le thème. */
export type SealInk = 'shu' | 'kin' | 'ai';
export const SEAL_INKS: Record<SealInk, string> = {
  shu: SHU,
  kin: GOLD,
  ai: 'rgb(var(--color-info-ink))',
};

/** Quatrième encre d'imprimeur (ai/gunjō, l'indigo des estampes) — réservée
 *  aux familles de labs, jamais aux actions. */
export const AI_INDIGO = 'rgb(var(--color-info-ink))';

/** Champ de saisie standard (input / textarea / select). */
export const LAB_INPUT =
  'w-full rounded-xl border border-surface-text/15 bg-surface-card px-5 py-3.5 text-sm font-medium text-surface-text outline-none transition-colors placeholder:text-surface-muted/60 focus:border-warning-ink';

/** Libellé de champ. */
export const LAB_LABEL = 'text-[10px] font-black uppercase tracking-[0.2em] text-surface-muted';

/** Action principale (lance le protocole). */
export const LAB_CTA =
  'inline-flex w-full items-center justify-center gap-2 rounded-xl bg-shu px-6 py-4 font-manga text-base font-black uppercase italic text-on-accent transition-colors hover:bg-shu-bright disabled:cursor-not-allowed disabled:opacity-50 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-warning-ink border-none cursor-pointer';

/** Action secondaire (pill discrète). */
export const LAB_BTN_GHOST =
  'inline-flex items-center gap-2 rounded-full border border-surface-text/15 px-5 py-2.5 text-xs font-black uppercase tracking-widest text-surface-muted transition-colors hover:border-warning-ink hover:text-surface-text focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-warning-ink bg-transparent cursor-pointer';

/** Coquille de page : fond encre, conteneur, animation d'entrée. */
export const LabPage: React.FC<{ children: React.ReactNode; wide?: boolean }> = ({
  children,
  wide = false,
}) => (
  <div className="min-h-screen w-full bg-surface-bg pt-20 text-surface-text">
    <AnimatedPage>
      <div
        className={`relative mx-auto px-4 py-12 sm:px-6 ${wide ? 'max-w-[110rem]' : 'max-w-7xl'}`}
      >
        {children}
      </div>
    </AnimatedPage>
  </div>
);

interface LabHeaderProps {
  /** Code du protocole, ex. "PROTOCOLE · SWARM" — factuel, pas décoratif. */
  code: string;
  /** Titre ; le mot porté par `accent` est encré en vermillon. */
  title: string;
  accent?: string;
  /** Une ou deux phrases en français courant — pas de majuscules criées. */
  lede: string;
  /** Sceau du lab (kanji, cf. labHubData.glyph) ; 実験 par défaut. */
  glyph?: string;
}

/** Plaque de protocole : l'en-tête signature des pages lab. */
export const LabHeader: React.FC<LabHeaderProps> = ({
  code,
  title,
  accent,
  lede,
  glyph = '実験',
}) => (
  <header className="relative mb-14">
    <div
      className="explore-halftone pointer-events-none absolute -inset-x-6 -top-12 h-48"
      aria-hidden
    />
    <div className="relative flex items-center gap-3">
      <span className="explore-stamp -rotate-2" aria-hidden>
        {glyph}
      </span>
      <span className="text-[10px] font-black uppercase tracking-[0.3em] text-accent-ink">
        {code}
      </span>
    </div>
    <h1 className="font-manga relative mt-4 text-4xl font-black uppercase italic leading-none tracking-tighter text-surface-text md:text-6xl">
      {title} {accent && <span className="text-accent-ink">{accent}</span>}
    </h1>
    <p className="relative mt-4 max-w-2xl text-base leading-relaxed text-surface-muted">{lede}</p>
    <span className="relative mt-8 block h-px bg-surface-text/10" aria-hidden />
  </header>
);

interface LabPanelProps {
  title?: string;
  children: React.ReactNode;
  className?: string;
  /** Coin annoté du panneau (ex. état, compteur) — voix données, en or. */
  corner?: React.ReactNode;
}

/** Panneau papier : le conteneur standard des instruments d'un lab. */
export const LabPanel: React.FC<LabPanelProps> = ({ title, children, className = '', corner }) => (
  <section
    className={`rounded-2xl border border-surface-text/10 bg-surface-card p-6 sm:p-8 ${className}`}
  >
    {(title || corner) && (
      <div className="mb-6 flex items-center gap-3">
        {title && (
          <>
            <span className="h-4 w-1 flex-none bg-shu" aria-hidden />
            <h3 className="font-manga text-sm font-black uppercase italic tracking-wide text-surface-text">
              {title}
            </h3>
          </>
        )}
        <span className="h-px flex-1 bg-surface-text/10" aria-hidden />
        {corner && (
          <span className="text-[10px] font-black uppercase tracking-widest text-warning-ink">
            {corner}
          </span>
        )}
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

/** Tuile de mesure : un chiffre, son étiquette, rien d'autre. */
export const LabStat: React.FC<LabStatProps> = ({
  label,
  value,
  tone = 'paper',
  className = '',
}) => {
  const toneClass =
    tone === 'gold' ? 'text-warning-ink' : tone === 'shu' ? 'text-accent-ink' : 'text-surface-text';
  return (
    <div
      className={`rounded-2xl border border-surface-text/10 bg-surface-card px-6 py-5 ${className}`}
    >
      <p className="text-[9px] font-black uppercase tracking-[0.25em] text-surface-muted">
        {label}
      </p>
      <p className={`font-manga mt-2 text-3xl font-black italic leading-none ${toneClass}`}>
        {value}
      </p>
    </div>
  );
};

interface LabEmptyProps {
  icon?: React.ReactNode;
  title: string;
  /** Dit quoi faire pour démarrer — un écran vide est une invitation à agir. */
  hint: string;
}

/** État vide : sobre, directif. */
export const LabEmpty: React.FC<LabEmptyProps> = ({ icon, title, hint }) => (
  <div className="flex h-full min-h-[320px] flex-col items-center justify-center rounded-2xl border border-dashed border-surface-text/15 px-8 py-16 text-center">
    {icon && <div className="mb-6 text-surface-muted/40">{icon}</div>}
    <h3 className="font-manga text-2xl font-black uppercase italic text-surface-muted">{title}</h3>
    <p className="mt-3 max-w-md text-sm leading-relaxed text-surface-muted">{hint}</p>
  </div>
);

interface LabGuideStep {
  title: string;
  body: string;
}

interface LabGuideProps {
  /** Étapes du protocole, dans l'ordre réel d'utilisation du lab. */
  steps: LabGuideStep[];
  /** Note de bas de protocole (ce que le système fait des résultats). */
  note?: string;
}

/**
 * Guide & Protocole : la section de pied de page commune à tous les labs
 * (pattern SwarmLab). La numérotation est une vraie séquence : l'ordre des
 * étapes est l'ordre d'utilisation.
 */
export const LabGuide: React.FC<LabGuideProps> = ({ steps, note }) => (
  <div className="mt-24">
    <div className="mb-8 flex items-center gap-4">
      <span className="h-6 w-1.5 flex-none bg-shu" aria-hidden />
      <h2 className="font-manga text-xl font-black uppercase italic tracking-wide text-surface-text md:text-2xl">
        Guide &amp; Protocole
      </h2>
      <span
        className="text-[10px] font-black uppercase tracking-[0.3em] text-accent-ink/60"
        aria-hidden
      >
        手順
      </span>
      <span className="h-px flex-1 bg-surface-text/10" aria-hidden />
    </div>
    <div className="grid grid-cols-1 gap-8 md:grid-cols-2">
      <ol className="space-y-6">
        {steps.map((step, i) => (
          <li key={step.title} className="flex gap-5">
            <span
              className="font-manga flex-none text-2xl font-black italic leading-none text-accent-ink"
              aria-hidden
            >
              {String(i + 1).padStart(2, '0')}
            </span>
            <div>
              <h3 className="text-xs font-black uppercase tracking-widest text-surface-text">
                {step.title}
              </h3>
              <p className="mt-1.5 text-sm leading-relaxed text-surface-muted">{step.body}</p>
            </div>
          </li>
        ))}
      </ol>
      {note && (
        <div className="flex items-center rounded-2xl border border-shu/25 bg-shu/[0.05] p-8">
          <p className="text-sm leading-relaxed text-surface-text/80">{note}</p>
        </div>
      )}
    </div>
  </div>
);
