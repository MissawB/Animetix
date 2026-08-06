import React, { useEffect, useMemo } from 'react';
import { Modal } from '../../../../components/ui/Modal';
import { FilterControl } from './FilterControl';
import {
  countActiveFilters,
  describeActiveFilters,
  setChildChange,
  setRootChange,
} from './filterService';
import { useFilterSelection, useSourceFilters } from './useSourceFilters';

// Palette et typographie de la page Explorateur, reprises telles quelles : la
// modale doit se lire comme une extension de la barre d'outils, pas comme un
// composant venu d'ailleurs. `#E8442B` est la couleur du bouton « Scanner » —
// « Appliquer » appartient à la même classe de verbe : va chercher à la source.
const LABEL = 'text-[10px] font-black uppercase tracking-[0.2em] text-surface-muted';
const ACTION =
  'inline-flex shrink-0 items-center justify-center whitespace-nowrap rounded-xl px-5 py-3 font-manga text-sm font-black uppercase italic transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-warning-ink';

export interface SourceFiltersModalProps {
  sourceId: string | undefined;
  isOpen: boolean;
  onClose: () => void;
  selection: ReturnType<typeof useFilterSelection>;
  /** Appelé après « Appliquer » : c'est l'appelant qui repart page 1. */
  onApplied: () => void;
}

export const SourceFiltersModal: React.FC<SourceFiltersModalProps> = ({
  sourceId,
  isOpen,
  onClose,
  selection,
  onApplied,
}) => {
  const { nodes, isLoading, isError } = useSourceFilters(sourceId, isOpen);
  const { draft, setDraft, seedDraft, apply, reset, isDirty } = selection;

  // Ouvrir la modale sème le brouillon depuis ce qui est appliqué : on repart
  // de l'état réel, pas d'une composition abandonnée la fois précédente.
  useEffect(() => {
    if (isOpen) seedDraft();
    // `seedDraft` change avec `applied` ; on ne veut semer QU'À l'ouverture.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isOpen]);

  const activeCount = countActiveFilters(draft);

  // La sélection ne porte que des index. Sans ce rail, savoir ce qu'on a coché
  // demande de déplier les neuf groupes d'une source comme MangaDex.
  const chips = useMemo(() => describeActiveFilters(nodes, draft), [nodes, draft]);

  return (
    <Modal isOpen={isOpen} onClose={onClose} title="Filtres de la source" size="md">
      <div className="space-y-4">
        {chips.length > 0 && (
          <div className="rounded-xl border border-warning-ink/25 bg-[#FDB913]/[0.06] p-3">
            <p className={LABEL}>Sélection ({chips.length})</p>
            <div className="mt-2 flex flex-wrap gap-2">
              {chips.map((chip) => (
                <button
                  key={`${chip.position}-${chip.childPosition ?? 'root'}`}
                  type="button"
                  aria-label={`Retirer ${chip.group ? `${chip.group} : ` : ''}${chip.label}`}
                  onClick={() =>
                    setDraft(
                      chip.childPosition === undefined
                        ? setRootChange(draft, chip.position, null)
                        : setChildChange(draft, chip.position, chip.childPosition, null),
                    )
                  }
                  className="group inline-flex items-center gap-1.5 rounded-full border border-warning-ink/40 bg-[#FDB913]/10 py-1 pl-3 pr-2 text-xs font-semibold text-warning-ink transition-colors hover:border-shu hover:bg-shu/15 hover:text-accent-ink focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-warning-ink"
                >
                  <span className={chip.tone === 'exclude' ? 'line-through' : undefined}>
                    {chip.tone === 'exclude' ? '− ' : chip.tone === 'include' ? '+ ' : ''}
                    {chip.label}
                  </span>
                  <span aria-hidden="true" className="text-sm leading-none opacity-60">
                    ×
                  </span>
                </button>
              ))}
            </div>
          </div>
        )}

        {isError ? (
          <p className="text-sm text-accent-ink">
            Source injoignable : impossible de charger ses filtres.
          </p>
        ) : isLoading ? (
          <p className="text-sm text-surface-muted">Lecture des filtres de la source…</p>
        ) : nodes.length === 0 ? (
          <p className="text-xs italic text-surface-muted/70">
            Cette source ne déclare aucun filtre.
          </p>
        ) : (
          <div className="max-h-[55vh] space-y-2 overflow-y-auto pr-1">
            {nodes.map((node) => (
              <FilterControl
                key={`${node.position}-${node.name}`}
                node={node}
                changes={draft}
                onChange={setDraft}
              />
            ))}
          </div>
        )}

        <div className="flex flex-col-reverse items-stretch gap-3 border-t border-surface-text/10 pt-4 sm:flex-row sm:items-center sm:justify-between">
          {/* Une seule phrase : le bouton voisin dit déjà quoi faire, lui
              répéter « valide pour les prendre en compte » est du double emploi
              — et ça débordait sur trois lignes. */}
          <p className="min-w-0 text-xs text-warning-ink" role={isDirty ? 'status' : undefined}>
            {isDirty ? 'Modifications non appliquées.' : ' '}
          </p>
          <div className="flex gap-2">
            <button
              type="button"
              onClick={reset}
              className={`${ACTION} border border-surface-text/15 text-surface-muted hover:border-surface-text/40 hover:text-surface-text`}
            >
              Réinitialiser
            </button>
            <button
              type="button"
              onClick={() => {
                apply();
                onApplied();
                onClose();
              }}
              className={`${ACTION} bg-shu text-on-accent hover:bg-shu-bright`}
            >
              {activeCount > 0 ? `Appliquer (${activeCount})` : 'Appliquer'}
            </button>
          </div>
        </div>
      </div>
    </Modal>
  );
};
