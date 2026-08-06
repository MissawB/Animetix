import React, { useCallback, useMemo, useState } from 'react';

export interface SelectableChapter {
  number: number;
  title: string;
}

export interface ChapterSelectionProps {
  chapters: SelectableChapter[];
  /** `undefined` pour un visiteur anonyme : le raccourci « Non lus » disparaît
   *  alors, car il sélectionnerait tout en prétendant que rien n'est lu. */
  isReadByNumber?: (chapterNumber: number) => boolean;
  onConfirm: (chapterNumbers: number[]) => void;
  /** Action optionnelle rendue à GAUCHE de l'action principale. La hiérarchie
   *  visuelle compte : c'est l'action principale qui donne la lecture hors
   *  ligne, la secondaire ne fait que préparer le serveur. */
  secondaryAction?: {
    label: string;
    onConfirm: (chapterNumbers: number[]) => void;
    disabled?: boolean;
    title?: string;
  };
  children: (helpers: {
    isSelecting: boolean;
    isSelected: (chapterNumber: number) => boolean;
    toggle: (chapterNumber: number, shiftKey: boolean) => void;
  }) => React.ReactNode;
}

const BTN =
  'rounded-xl border border-surface-text/15 px-3 py-2 text-[10px] font-black uppercase tracking-[0.2em] text-surface-muted transition-colors hover:border-warning-ink hover:text-surface-text disabled:cursor-not-allowed disabled:opacity-40';
const ACTION =
  'rounded-xl bg-shu px-5 py-2.5 font-manga text-sm font-black uppercase italic text-on-accent transition-colors hover:bg-shu-bright disabled:cursor-not-allowed disabled:opacity-40';
const SECONDARY =
  'rounded-xl border border-surface-text/25 px-5 py-2.5 font-manga text-sm font-black uppercase italic text-surface-muted transition-colors hover:border-warning-ink hover:text-surface-text disabled:cursor-not-allowed disabled:opacity-40';

/** Rend le mode sélection d'une liste de chapitres, et laisse l'appelant rendre
 *  la liste elle-même (render prop). Ce composant ne connaît PAS la file : il
 *  remonte des numéros. C'est ce qui lui permet de servir la fiche œuvre ET la
 *  popup Tachidesk sans les coupler. */
export const ChapterSelection: React.FC<ChapterSelectionProps> = ({
  chapters,
  isReadByNumber,
  onConfirm,
  secondaryAction,
  children,
}) => {
  const [isSelecting, setIsSelecting] = useState(false);
  const [selected, setSelected] = useState<number[]>([]);
  const [anchor, setAnchor] = useState<number | null>(null);
  // Sélection telle qu'elle était quand l'ancre a été posée. Sans elle, un
  // maj-clic ne peut qu'unionner : se raviser en cliquant plus près de l'ancre
  // n'aurait aucun effet, et il faudrait tout décocher à la main.
  const [base, setBase] = useState<number[]>([]);

  const numbers = useMemo(() => chapters.map((c) => c.number), [chapters]);

  const isSelected = useCallback((n: number) => selected.includes(n), [selected]);

  const toggle = useCallback(
    (n: number, shiftKey: boolean) => {
      if (shiftKey && anchor !== null) {
        // Maj-clic : toute la plage entre l'ancre et le clic, bornes comprises.
        // L'ordre d'affichage fait foi, pas l'ordre numérique — une liste triée
        // décroissant doit sélectionner ce que l'utilisateur voit entre les deux.
        // La plage REMPLACE la précédente au lieu de s'y ajouter, et l'ancre
        // ne bouge pas : c'est ce qui rend le geste réversible.
        const from = numbers.indexOf(anchor);
        const to = numbers.indexOf(n);
        if (from !== -1 && to !== -1) {
          const [lo, hi] = from < to ? [from, to] : [to, from];
          const range = numbers.slice(lo, hi + 1);
          setSelected([...new Set([...base, ...range])]);
        }
      } else {
        // Clic simple : bascule, repose l'ancre, et fige la nouvelle base.
        // Si c'est un maj-clic sans ancre, on replie silencieusement vers le clic
        // simple — c'est le bon choix, mais ça mérite d'être documenté.
        // Les trois `set*` sont posés côte à côte, hors de l'updater de
        // `setSelected` : un updater fonctionnel doit rester pur (StrictMode
        // peut le rejouer), et poser d'autres états depuis son intérieur est
        // un effet de bord — inoffensif ici tant qu'il est idempotent, mais
        // pas quelque chose sur quoi construire.
        const next = selected.includes(n) ? selected.filter((x) => x !== n) : [...selected, n];
        setSelected(next);
        setAnchor(n);
        setBase(next);
      }
    },
    [anchor, base, numbers, selected],
  );

  const stop = () => {
    setIsSelecting(false);
    setSelected([]);
    setAnchor(null);
    setBase([]);
  };

  const ordered = useMemo(() => numbers.filter((n) => selected.includes(n)), [numbers, selected]);

  return (
    <>
      <div className="mb-4 flex flex-wrap items-center gap-2">
        {!isSelecting ? (
          <button type="button" className={BTN} onClick={() => setIsSelecting(true)}>
            Sélectionner
          </button>
        ) : (
          <>
            <button
              type="button"
              className={BTN}
              onClick={() => {
                setSelected(numbers);
                setBase(numbers);
                setAnchor(null);
              }}
            >
              Tous
            </button>
            {isReadByNumber && (
              <button
                type="button"
                className={BTN}
                onClick={() => {
                  const unread = numbers.filter((n) => !isReadByNumber(n));
                  setSelected(unread);
                  setBase(unread);
                  setAnchor(null);
                }}
              >
                Non lus
              </button>
            )}
            <button type="button" className={BTN} onClick={stop}>
              Annuler
            </button>
          </>
        )}
      </div>

      {children({ isSelecting, isSelected, toggle })}

      {isSelecting && (
        <div className="sticky bottom-0 mt-4 flex flex-wrap items-center justify-end gap-2 border-t border-surface-text/10 bg-surface-bg/95 py-3 backdrop-blur">
          {/* Le motif d'indisponibilité doit être LISIBLE, pas seulement dans
              `title` : Chromium ne déclenche pas le tooltip natif sur un
              contrôle désactivé, et un `<button disabled>` n'est ni focusable
              ni annoncé par un lecteur d'écran. Le contrat « deux causes, deux
              messages » était vert en test et invisible en vrai. Le `title`
              reste posé sur le bouton (survol au clavier/souris hors Chromium),
              ce texte le double à l'écran. Conditionné au `disabled` EXPLICITE
              de l'appelant : une simple sélection vide n'a pas de motif à
              expliquer, le compteur « (0) » le dit déjà. */}
          {secondaryAction?.disabled && secondaryAction.title && (
            <p
              role="status"
              className="mr-auto max-w-prose text-[11px] font-bold italic text-warning-ink"
            >
              {secondaryAction.title}
            </p>
          )}
          {secondaryAction && (
            <button
              type="button"
              className={SECONDARY}
              disabled={secondaryAction.disabled || ordered.length === 0}
              title={secondaryAction.title}
              onClick={() => {
                secondaryAction.onConfirm(ordered);
                stop();
              }}
            >
              {secondaryAction.label} ({ordered.length})
            </button>
          )}
          <button
            type="button"
            className={ACTION}
            disabled={ordered.length === 0}
            onClick={() => {
              onConfirm(ordered);
              stop();
            }}
          >
            Télécharger ({ordered.length})
          </button>
        </div>
      )}
    </>
  );
};
