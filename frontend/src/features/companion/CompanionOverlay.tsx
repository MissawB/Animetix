import React from 'react';
import { useTranslation } from 'react-i18next';
import { X } from 'lucide-react';
import { motion, AnimatePresence } from 'framer-motion';
import { useCompanionStore } from './companionStore';
import CompanionDialogue from './CompanionDialogue';
import { mentorName } from './mentors';

/**
 * Le mentor flottant, en bas à droite. Fermé : une pastille au sceau 伴 qui
 * nomme le mentor actif dans la langue de l'interface (« Demander à
 * Tsundere-chan », « Ask Senpai »). L'étiquette était un « Ask Sensei! » en dur,
 * quel que soit le mentor ou la langue.
 */
const CompanionOverlay: React.FC = () => {
  const { t } = useTranslation();
  const { isOpen, toggleOpen, activeMentor } = useCompanionStore();
  const name = mentorName(t, activeMentor);

  return (
    <div className="pointer-events-none fixed bottom-4 right-4 z-[9999] flex flex-col items-end sm:bottom-6 sm:right-6">
      <AnimatePresence>
        {isOpen && (
          <motion.div
            id="companion-panel"
            initial={{ opacity: 0, y: 16 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: 16 }}
            transition={{ duration: 0.18 }}
            style={{ transformOrigin: 'bottom right' }}
            className="pointer-events-auto mb-3 h-[min(560px,calc(100vh-7rem))] w-[min(380px,calc(100vw-2rem))]"
          >
            <CompanionDialogue />
          </motion.div>
        )}
      </AnimatePresence>

      <button
        type="button"
        onClick={toggleOpen}
        aria-expanded={isOpen}
        aria-controls="companion-panel"
        aria-label={
          isOpen
            ? t('companion.close', 'Fermer le mentor')
            : t('companion.ask', 'Demander à {{name}}', { name })
        }
        className="pointer-events-auto group flex items-center gap-3 rounded-full border border-surface-text/15 bg-surface-card py-1.5 pl-1.5 pr-1.5 text-surface-text shadow-xl transition-colors hover:border-shu/60 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-warning-ink sm:pr-5"
      >
        <span
          aria-hidden
          className="flex h-11 w-11 shrink-0 items-center justify-center rounded-full bg-shu font-manga text-lg font-black text-on-accent"
        >
          {isOpen ? <X className="h-5 w-5" /> : '伴'}
        </span>
        <span className="hidden text-xs font-black uppercase tracking-widest sm:inline">
          {isOpen
            ? t('companion.close', 'Fermer le mentor')
            : t('companion.ask', 'Demander à {{name}}', { name })}
        </span>
      </button>
    </div>
  );
};

export default CompanionOverlay;
