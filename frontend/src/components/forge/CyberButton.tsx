import React from 'react';
import { motion } from 'framer-motion';
import { useThemeInk } from '../../hooks/useThemeInk';

interface CyberButtonProps {
  onClick: () => void;
  children: React.ReactNode;
  className?: string;
}

/** Le marteau de la Forge : bouton braise (or -> fer chaud) au halo qui
 *  respire. Nom historique conservé pour ne pas toucher les appelants. */
export const CyberButton: React.FC<CyberButtonProps> = ({ onClick, children, className }) => {
  const hostRef = React.useRef<HTMLButtonElement>(null);
  const ink = useThemeInk(hostRef);
  return (
    <motion.button
      ref={hostRef}
      whileHover={{ scale: 1.03 }}
      whileTap={{ scale: 0.96 }}
      animate={{
        boxShadow: [
          `0 0 18px ${ink.a('warningInk', 0.25)}`,
          `0 0 34px ${ink.a('accentInk', 0.4)}`,
          `0 0 18px ${ink.a('warningInk', 0.25)}`,
        ],
      }}
      transition={{
        boxShadow: {
          repeat: Infinity,
          duration: 2,
          ease: 'easeInOut',
        },
      }}
      onClick={onClick}
      className={`font-manga cursor-pointer border-none bg-gradient-to-br from-[#FDB913] to-[#E8442B] uppercase tracking-wide text-on-accent focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-warning-ink ${className ?? ''}`}
    >
      {children}
    </motion.button>
  );
};
