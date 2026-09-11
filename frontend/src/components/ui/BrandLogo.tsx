import React from 'react';

/** L'unique fichier du logo : encre noire sur fond transparent. La version
 *  claire est obtenue par `invert`, jamais par un second fichier — le
 *  `white_logo.png` historique était en réalité le noir, et cinq écrans le
 *  chargeaient sur le fond de nuit sans le voir. */
const INK_LOGO = '/static/img/logo/logo-ink.png';

type Tone =
  /** Encre en édition du matin, clair en édition de nuit (suit `.dark`). */
  | 'auto'
  /** Toujours clair : pour un fond sombre codé en dur dans les deux éditions. */
  | 'light'
  /** Toujours encre. */
  | 'ink';

interface BrandLogoProps extends Omit<React.ImgHTMLAttributes<HTMLImageElement>, 'src'> {
  tone?: Tone;
}

const TONE_CLASS: Record<Tone, string> = {
  auto: 'dark:invert',
  light: 'invert',
  ink: '',
};

export const BrandLogo: React.FC<BrandLogoProps> = ({
  tone = 'auto',
  className = '',
  alt = '',
  ...rest
}) => (
  <img
    src={INK_LOGO}
    alt={alt}
    className={`${TONE_CLASS[tone]} ${className}`.trim()}
    decoding="async"
    {...rest}
  />
);
