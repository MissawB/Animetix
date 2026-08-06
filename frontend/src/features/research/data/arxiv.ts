export interface PaperDate {
  year: number;
  month: number;
  /** Rang absolu en mois, pour trier et positionner sur la bande de corpus. */
  index: number;
}

/**
 * Un identifiant arXiv s'écrit `arXiv:YYMM.NNNNN` : les quatre premiers chiffres
 * encodent l'année et le mois de publication. C'est la seule date que porte le
 * corpus — d'où le classement chronologique du registre et la bande de corpus.
 * Renvoie `null` sur tout identifiant non conforme, qui est alors regroupé à
 * part plutôt que perdu.
 */
export const parseArxivDate = (source: string): PaperDate | null => {
  const match = /^arXiv:(\d{2})(\d{2})\./.exec(source);
  if (!match) return null;
  const month = Number(match[2]);
  if (month < 1 || month > 12) return null;
  const year = 2000 + Number(match[1]);
  return { year, month, index: year * 12 + (month - 1) };
};
