import type { TFunction } from 'i18next';

/**
 * Les mentors que le backend sait servir (`CompanionService.MENTORS` + `custom`),
 * dans l'ordre d'affichage. Une seule liste pour le widget et la page Nexus
 * Companion : le widget proposait « yandere », que le backend refusait
 * (400 « Unknown mentor ID »). `tests/core/test_companion_service.py` vérifie
 * que les deux listes coïncident.
 */
export const MENTOR_IDS = [
  'sensei',
  'tsundere',
  'kuudere',
  'senpai',
  'rival',
  'genki',
  'ojou',
  'strategist',
  'custom',
] as const;

export type MentorId = (typeof MENTOR_IDS)[number];

export const DEFAULT_MENTOR: MentorId = 'sensei';

/** Libellés de repli (français) quand la traduction manque. */
const FALLBACK: Record<MentorId, { name: string; desc: string }> = {
  sensei: { name: 'Sensei', desc: 'Sagesse et guidance technique.' },
  tsundere: { name: 'Tsundere-chan', desc: 'Émotionnelle et protectrice.' },
  kuudere: { name: 'Kuudere-san', desc: 'Calme et analyse logique.' },
  senpai: { name: 'Senpai', desc: 'Encourageant et un peu taquin.' },
  rival: { name: 'Rival', desc: 'Compétitif, te pousse à fond.' },
  genki: { name: 'Genki', desc: 'Énergie et optimisme débordants.' },
  ojou: { name: 'Ojou-sama', desc: 'Raffinée et un brin hautaine.' },
  strategist: { name: 'Stratège', desc: 'Analytique et calculateur.' },
  custom: { name: 'Personnalisé', desc: 'Définis ta propre personnalité.' },
};

export const isMentorId = (value: unknown): value is MentorId =>
  typeof value === 'string' && (MENTOR_IDS as readonly string[]).includes(value);

export const mentorName = (t: TFunction, id: MentorId): string =>
  t(`companion.mentors.${id}.name`, FALLBACK[id].name);

export const mentorDesc = (t: TFunction, id: MentorId): string =>
  t(`companion.mentors.${id}.desc`, FALLBACK[id].desc);
