import React, { useEffect } from 'react';
import { Modal } from '../../../../components/ui/Modal';
import { Button } from '../../../../components/ui/Button';
import { FilterControl } from './FilterControl';
import { countActiveFilters } from './filterService';
import { useFilterSelection, useSourceFilters } from './useSourceFilters';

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

  return (
    <Modal isOpen={isOpen} onClose={onClose} title="Filtres de la source" size="md">
      <div className="space-y-4">
        {isError ? (
          <p className="text-sm text-red-400">
            Source injoignable : impossible de charger ses filtres.
          </p>
        ) : isLoading ? (
          <p className="text-sm text-white/50">Lecture des filtres de la source…</p>
        ) : nodes.length === 0 ? (
          <p className="text-xs italic text-white/40">Cette source ne déclare aucun filtre.</p>
        ) : (
          <div className="max-h-[60vh] space-y-2 overflow-y-auto pr-1">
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

        {isDirty && (
          <p className="text-xs text-yellow-300">
            Modifications non appliquées — valide pour les prendre en compte.
          </p>
        )}

        <div className="flex justify-end gap-2">
          <Button variant="outline" onClick={reset}>
            Réinitialiser
          </Button>
          <Button
            onClick={() => {
              apply();
              onApplied();
              onClose();
            }}
          >
            {activeCount > 0 ? `Appliquer (${activeCount})` : 'Appliquer'}
          </Button>
        </div>
      </div>
    </Modal>
  );
};
