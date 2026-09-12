import React, { useState } from 'react';
import { motion } from 'framer-motion';

/**
 * La carte témoin de la page Votre aura : le halo tel que les vraies cartes
 * le reçoivent (mêmes images-clés que `DynamicAuraWrapper`), sur une carte
 * qui ne montre rien d'autre que l'aura. Immobile sous
 * `prefers-reduced-motion`.
 */

/** Le kanji de chaque aura : 火 feu, 雷 foudre, 影 ombre, 星 étoiles, 無 rien. */
const AURA_KANJI: Record<string, string> = {
  fire: '火',
  electric: '雷',
  shadow: '影',
  sparkles: '星',
  none: '無',
};

/**
 * Le halo tel que les vraies cartes le reçoivent (mêmes images-clés que
 * `DynamicAuraWrapper`), sur une carte témoin. La couleur vient de l'API :
 * c'est l'accent de l'archétype, pas un token du thème — l'aura est
 * précisément ce qui sort du thème.
 */
const auraKeyframes = (kind: string, color: string, intensity: number) => {
  const i = Math.max(0.6, intensity);
  switch (kind) {
    case 'fire':
      return {
        boxShadow: [
          `0 0 ${28 * i}px ${6 * i}px ${color}`,
          `0 -10px ${52 * i}px ${12 * i}px ${color}`,
          `0 0 ${28 * i}px ${6 * i}px ${color}`,
        ],
        scale: [1, 1.01, 1],
      };
    case 'electric':
      return {
        boxShadow: [
          `0 0 ${24 * i}px ${6 * i}px ${color}`,
          `0 0 ${40 * i}px ${14 * i}px ${color}`,
          `0 0 ${24 * i}px ${6 * i}px ${color}`,
        ],
        opacity: [1, 0.9, 1],
      };
    case 'shadow':
      return {
        boxShadow: [
          `0 0 ${26 * i}px ${6 * i}px rgba(0,0,0,0.55)`,
          `0 0 ${52 * i}px ${14 * i}px rgba(0,0,0,0.85)`,
          `0 0 ${26 * i}px ${6 * i}px rgba(0,0,0,0.55)`,
        ],
        filter: ['brightness(1)', 'brightness(0.85)', 'brightness(1)'],
      };
    case 'sparkles':
      return {
        boxShadow: [
          `0 0 ${20 * i}px ${4 * i}px ${color}`,
          `0 0 ${36 * i}px ${12 * i}px ${color}`,
          `0 0 ${20 * i}px ${4 * i}px ${color}`,
        ],
      };
    default:
      return { boxShadow: ['none', 'none', 'none'] };
  }
};

export const Specimen: React.FC<{
  name: string;
  kind: string;
  accent: string;
  intensity: number;
  caption: string;
}> = ({ name, kind, accent, intensity, caption }) => {
  const [still] = useState(
    () => window.matchMedia?.('(prefers-reduced-motion: reduce)')?.matches ?? false,
  );
  const frames = auraKeyframes(kind, accent, intensity);
  const live = kind !== 'none' && !still;
  return (
    <figure className="relative flex flex-col items-center gap-3">
      {kind !== 'none' && (
        <span
          aria-hidden
          className="pointer-events-none absolute left-1/2 top-1/2 -z-0 h-[26rem] w-[26rem] -translate-x-1/2 -translate-y-[58%] rounded-full"
          style={{
            background: `radial-gradient(closest-side, ${accent} 0%, transparent 70%)`,
            opacity: 0.35,
          }}
        />
      )}
      <motion.div
        aria-hidden
        animate={live ? frames : undefined}
        transition={
          live
            ? { duration: kind === 'electric' ? 0.25 : 2.2, repeat: Infinity, repeatType: 'mirror' }
            : undefined
        }
        style={
          !live && kind !== 'none'
            ? {
                boxShadow: `0 0 ${32 * Math.max(0.6, intensity)}px ${8 * Math.max(0.6, intensity)}px ${accent}`,
              }
            : undefined
        }
        className="relative z-10 aspect-[3/4] w-52 overflow-hidden rounded-[4px] border-2 border-surface-text bg-surface-card md:w-60"
      >
        <span
          className="absolute inset-0 flex items-center justify-center font-black leading-none"
          style={{ color: accent, fontSize: '9.5rem', opacity: kind === 'none' ? 0.12 : 0.28 }}
        >
          {AURA_KANJI[kind] ?? AURA_KANJI.none}
        </span>
        <span className="explore-stamp absolute -left-2 -top-2 -rotate-3 bg-surface-bg/90">気</span>
        <span className="absolute inset-x-0 bottom-0 border-t-2 border-surface-text bg-surface-bg/90 px-4 py-3 font-manga text-2xl font-black uppercase italic leading-none tracking-tighter text-surface-text">
          {name}
        </span>
      </motion.div>
      <figcaption className="relative z-10 text-center text-[13px] text-surface-muted">
        {caption}
      </figcaption>
    </figure>
  );
};
