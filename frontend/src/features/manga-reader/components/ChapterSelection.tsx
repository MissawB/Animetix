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
  children: (helpers: {
    isSelecting: boolean;
    isSelected: (chapterNumber: number) => boolean;
    toggle: (chapterNumber: number, shiftKey: boolean) => void;
  }) => React.ReactNode;
}

const BTN =
  'rounded-xl border border-[#F4F1E8]/15 px-3 py-2 text-[10px] font-black uppercase tracking-[0.2em] text-[#8F94A5] transition-colors hover:border-[#FDB913] hover:text-[#F4F1E8] disabled:cursor-not-allowed disabled:opacity-40';
const ACTION =
  'rounded-xl bg-[#E8442B] px-5 py-2.5 font-manga text-sm font-black uppercase italic text-[#F4F1E8] transition-colors hover:bg-[#c93a24] disabled:cursor-not-allowed disabled:opacity-40';

/** Rend le mode sélection d'une liste de chapitres, et laisse l'appelant rendre
 *  la liste elle-même (render prop). Ce composant ne connaît PAS la file : il
 *  remonte des numéros. C'est ce qui lui permet de servir la fiche œuvre ET la
 *  popup Tachidesk sans les coupler. */
export const ChapterSelection: React.FC<ChapterSelectionProps> = ({
  chapters,
  isReadByNumber,
  onConfirm,
  children,
}) => {
  const [isSelecting, setIsSelecting] = useState(false);
  const [selected, setSelected] = useState<number[]>([]);
  const [anchor, setAnchor] = useState<number | null>(null);

  const numbers = useMemo(() => chapters.map((c) => c.number), [chapters]);

  const isSelected = useCallback((n: number) => selected.includes(n), [selected]);

  const toggle = useCallback(
    (n: number, shiftKey: boolean) => {
      setSelected((prev) => {
        // Maj-clic : toute la plage entre l'ancre et le clic, bornes comprises.
        // L'ordre d'affichage fait foi, pas l'ordre numérique — une liste triée
        // décroissant doit sélectionner ce que l'utilisateur voit entre les deux.
        if (shiftKey && anchor !== null) {
          const from = numbers.indexOf(anchor);
          const to = numbers.indexOf(n);
          if (from !== -1 && to !== -1) {
            const [lo, hi] = from < to ? [from, to] : [to, from];
            const range = numbers.slice(lo, hi + 1);
            return [...new Set([...prev, ...range])];
          }
        }
        return prev.includes(n) ? prev.filter((x) => x !== n) : [...prev, n];
      });
      setAnchor(n);
    },
    [anchor, numbers],
  );

  const stop = () => {
    setIsSelecting(false);
    setSelected([]);
    setAnchor(null);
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
            <button type="button" className={BTN} onClick={() => setSelected(numbers)}>
              Tous
            </button>
            {isReadByNumber && (
              <button
                type="button"
                className={BTN}
                onClick={() => setSelected(numbers.filter((n) => !isReadByNumber(n)))}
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
        <div className="sticky bottom-0 mt-4 flex justify-end border-t border-[#F4F1E8]/10 bg-[#0B0C10]/95 py-3 backdrop-blur">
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
