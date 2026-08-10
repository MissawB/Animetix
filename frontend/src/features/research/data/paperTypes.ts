/**
 * Les formes du registre, separees de son contenu.
 *
 * `papers.ts` est une PUBLICATION : il grossit a chaque entree, et melanger
 * ses declarations a ses donnees rendait le fichier illisible autant qu'il le
 * poussait au-dela du plafond de lignes du depot.
 */

export interface PaperBenchmarkRow {
  label: string;
  value: string;
  /** Vrai sur la ligne que l'entrée met en avant : le résultat retenu du moteur. */
  measured?: boolean;
}

/** Mesure chiffrée reliant le papier à ce qu'il change dans le moteur. */
export interface PaperBenchmark {
  /** Protocole de la mesure, formulé pour le lecteur (quoi, combien, quelle graine). */
  protocol: string;
  rows: PaperBenchmarkRow[];
}

/**
 * État de l'entrée dans le moteur.
 *
 * Absent = le concept tourne en production, qui reste la règle d'entrée du
 * registre. `wired` est l'exception explicite : le code est au dépôt et mesuré,
 * mais aucun déploiement ne le porte encore. Sans cet état, une entrée mesurée
 * hors production affirmerait tacitement le contraire — le colophon promet que
 * chaque entrée cite ce qu'elle fait EN PRODUCTION, et c'est cette promesse qui
 * rend la page crédible.
 */
export type PaperStatus = 'wired';

/**
 * Renvoi vers une page qui detaille l'APPLICATION du papier dans le moteur.
 * Reserve aux entrees dont le « comment » ne tient pas en trois lignes.
 */
export interface PaperApplication {
  to: string;
  label: string;
}

export interface ResearchPaper {
  id: string;
  title: string;
  source: string;
  url: string;
  keyConcept: string;
  implementation: string;
  category: 'reasoning' | 'agents' | 'multimodal' | 'rag' | 'mlops' | 'advanced';
  status?: PaperStatus;
  benchmark?: PaperBenchmark;
  application?: PaperApplication;
}
