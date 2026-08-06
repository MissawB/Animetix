import React from 'react';
import { AlertCircle, X } from 'lucide-react';

interface ErrorPanelProps {
  error: string;
  onDismiss: () => void;
}

const ErrorPanelComponent: React.FC<ErrorPanelProps> = ({ error, onDismiss }) => {
  return (
    <div className="mx-6 mt-6 flex items-center gap-3 rounded-2xl border border-shu/30 bg-shu/[0.08] p-4 text-sm font-semibold text-accent-ink sm:mx-8">
      <AlertCircle className="h-5 w-5 flex-shrink-0" />
      <div className="flex-1">{error}</div>
      <button
        type="button"
        onClick={onDismiss}
        aria-label="Fermer"
        className="text-accent-ink/70 transition-colors hover:text-surface-text"
      >
        <X className="h-4 w-4" />
      </button>
    </div>
  );
};

export const ErrorPanel = React.memo(ErrorPanelComponent);
