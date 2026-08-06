import React, { useEffect } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { X } from 'lucide-react';
import { ToTNode } from '../../../features/labs/types/totTypes';

interface ToTNodeInspectionModalProps {
  selectedNode: ToTNode | null;
  onClose: () => void;
}

const TYPE_TONES: Record<string, string> = {
  root: 'text-surface-text',
  selected: 'text-warning-ink',
  pruned: 'text-surface-muted',
  final: 'text-accent-ink',
};

export const ToTNodeInspectionModal: React.FC<ToTNodeInspectionModalProps> = ({
  selectedNode,
  onClose,
}) => {
  useEffect(() => {
    if (!selectedNode) return;
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        onClose();
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [selectedNode, onClose]);

  return (
    <AnimatePresence>
      {selectedNode && (
        <motion.div
          role="dialog"
          aria-modal="true"
          aria-label="Inspection de nœud"
          initial={{ opacity: 0, x: 20 }}
          animate={{ opacity: 1, x: 0 }}
          exit={{ opacity: 0, x: 20 }}
          className="absolute right-8 top-8 z-30 max-h-[calc(100vh-128px)] w-96 overflow-y-auto"
        >
          <section className="overflow-hidden rounded-2xl border border-surface-text/15 bg-surface-card">
            <div className="flex items-start justify-between border-b border-surface-text/10 p-6">
              <div>
                <p
                  className={`mb-2 text-[10px] font-black uppercase tracking-widest ${
                    TYPE_TONES[selectedNode.type] ?? 'text-surface-muted'
                  }`}
                >
                  Nœud {selectedNode.type}
                </p>
                <h3 className="font-manga text-xl font-black uppercase italic tracking-tighter text-surface-text">
                  Inspection <span className="text-accent-ink">du nœud</span>
                </h3>
              </div>
              <button
                type="button"
                onClick={onClose}
                className="rounded-full border-none bg-transparent p-2 text-surface-muted transition-colors hover:text-surface-text cursor-pointer"
                aria-label="Fermer l'inspection"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            <div className="space-y-6 p-6">
              <div className="space-y-3">
                <div className="flex items-center justify-between">
                  <span className="text-[10px] font-black uppercase tracking-widest text-surface-muted">
                    Score de confiance
                  </span>
                  <span className="font-manga text-2xl font-black italic text-warning-ink">
                    {(selectedNode.score * 100).toFixed(1)}%
                  </span>
                </div>
                <div className="h-1.5 w-full overflow-hidden rounded-full bg-surface-text/10">
                  <motion.div
                    initial={{ width: 0 }}
                    animate={{ width: `${selectedNode.score * 100}%` }}
                    className={`h-full ${
                      selectedNode.type === 'pruned' ? 'bg-surface-muted' : 'bg-[#FDB913]'
                    }`}
                  />
                </div>
              </div>

              <div className="space-y-3">
                <span className="text-[10px] font-black uppercase tracking-widest text-surface-muted">
                  Trace de pensée
                </span>
                <div className="rounded-xl border border-surface-text/10 bg-surface-bg p-5 text-sm italic leading-relaxed text-surface-text/80">
                  "{selectedNode.full_text}"
                </div>
              </div>

              <div className="flex gap-4 pt-2">
                <div className="flex-1 rounded-xl border border-surface-text/10 bg-surface-bg p-4 text-center">
                  <p className="mb-1 text-[9px] font-black uppercase tracking-widest text-surface-muted">
                    ID
                  </p>
                  <p className="truncate font-mono text-[10px] text-surface-text/70">
                    {selectedNode.id}
                  </p>
                </div>
                <div className="flex-1 rounded-xl border border-surface-text/10 bg-surface-bg p-4 text-center">
                  <p className="mb-1 text-[9px] font-black uppercase tracking-widest text-surface-muted">
                    Statut
                  </p>
                  <p
                    className={`text-[10px] font-black uppercase tracking-widest ${
                      selectedNode.type === 'pruned' ? 'text-surface-muted' : 'text-warning-ink'
                    }`}
                  >
                    {selectedNode.type === 'pruned' ? 'Élagué' : 'Actif'}
                  </p>
                </div>
              </div>
            </div>
          </section>
        </motion.div>
      )}
    </AnimatePresence>
  );
};
