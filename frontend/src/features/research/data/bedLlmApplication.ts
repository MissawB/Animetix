/**
 * Comment BED-LLM est appliqué dans Akinetix — les chiffres, séparés de la mise
 * en page.
 *
 * Le tour détaillé plus bas n'est pas un exemple inventé : c'est le premier tour
 * d'une partie réelle sur le catalogue anime servi en production (500 œuvres,
 * 512 attributs), relevé le 2026-08-10. Les entropies se vérifient à la main —
 * c'est tout l'intérêt d'une forme fermée.
 */

/** Une ligne de la correspondance entre le papier et le moteur. */
export interface ApplicationMapping {
  id: string;
  paper: string;
  engine: string;
  why: string;
}

/** Une question candidate au premier tour, avec ce qui décide de son rang. */
export interface CandidateQuestion {
  id: string;
  question: string;
  namespace: string;
  /** Part du posterior que l'attribut couvre. 50 % = partage parfait. */
  mass: string;
  /** Gain d'information attendu, en bits. */
  bits: number;
  /** Vrai sur la question que le moteur a effectivement posée. */
  chosen?: boolean;
}

/** Un axe de question, avec la formulation qu'en tire le moteur. */
export interface QuestionAxis {
  id: string;
  namespace: string;
  example: string;
  source: string;
}

/** Le catalogue et le budget du tour détaillé. */
export const WORKED_TURN = {
  items: 500,
  attributes: 512,
  /** Entropie initiale, en bits : log2(500). */
  entropyBefore: 8.966,
  /** Entropie si la réponse est oui. */
  entropyIfYes: 8.446,
  /** Entropie si la réponse est non. */
  entropyIfNo: 8.423,
  /** Espérance des deux, pondérée par la vraisemblance de chaque réponse. */
  entropyExpected: 8.435,
  /** La différence : le gain d'information attendu. */
  gain: 0.531,
  maxQuestions: 25,
};

/**
 * Un nombre de bits, à la française : la page est en français, la virgule aussi.
 * Vit avec les données plutôt qu'avec les composants — c'est une règle
 * d'écriture de ces chiffres, pas un détail de rendu.
 */
export const bits = (value: number, decimals = 3): string =>
  value.toFixed(decimals).replace('.', ',');

/** Modèle de bruit des réponses, partagé par la sélection et la mise à jour. */
export const NOISE_MODEL = { truePositive: 0.9, falsePositive: 0.1 };

export const applicationMappings: ApplicationMapping[] = [
  {
    id: 'espace',
    paper: "Un espace d'hypothèses ouvert, décrit en langue naturelle.",
    engine: 'Un catalogue fini : 500 œuvres croisées avec 512 attributs.',
    why: "C'est la différence qui commande toutes les autres. Un espace fini se parcourt en entier ; il n'y a rien à échantillonner.",
  },
  {
    id: 'eig',
    paper:
      "L'espérance du gain d'information est estimée en échantillonnant les distributions prédictives d'un LLM.",
    engine: 'Elle se calcule en forme fermée, sans aucun appel de modèle.',
    why: "L'estimation devient un calcul exact : plus de variance d'échantillonnage, et un coût qui ne dépend plus de la taille d'un modèle.",
  },
  {
    id: 'cout',
    paper: 'Le coût par question croît avec le nombre de tirages et la taille du modèle.',
    engine: "O(1) par attribut, après une passe d'agrégation sur le catalogue.",
    why: "Deux agrégats suffisent par attribut — la masse de ses membres et leur entropie partielle — donc les 512 attributs sont évalués à chaque tour, pas un échantillon d'entre eux.",
  },
  {
    id: 'materiel',
    paper: 'Suppose un LLM disponible à chaque tour.',
    engine: 'CPU seul. Aucun GPU, aucune inférence.',
    why: "C'est ce qui permet au mode de rester ouvert sans authentification : il ne consomme aucune ressource facturée.",
  },
  {
    id: 'bruit',
    paper: 'La vraisemblance des réponses vient du modèle.',
    engine: 'Un modèle de bruit explicite : 0,9 si la cible porte l’attribut, 0,1 sinon.',
    why: 'Le modèle qui choisit la question est exactement celui qui met à jour les probabilités : une seule table de vraisemblance, partagée. Deux auraient divergé au premier changement.',
  },
];

export const candidateQuestions: CandidateQuestion[] = [
  {
    id: 'comedy',
    question: 'Est-ce une œuvre de type Comedy ?',
    namespace: 'genre',
    mass: '51,0 %',
    bits: 0.5308,
    chosen: true,
  },
  {
    id: 'annees-2010',
    question: 'Est-ce sorti dans les années 2010 ?',
    namespace: 'era',
    mass: '52,0 %',
    bits: 0.5303,
  },
  {
    id: 'manga',
    question: "Est-ce adaptée d'un manga ?",
    namespace: 'origin',
    mass: '53,8 %',
    bits: 0.5283,
  },
  {
    id: 'court',
    question: 'Est-ce que ça fait moins de 13 épisodes ?',
    namespace: 'length',
    mass: '54,2 %',
    bits: 0.5277,
  },
  {
    id: 'gaina',
    question: 'Est-ce que le studio Gaina a travaillé dessus ?',
    namespace: 'studio',
    mass: '0,2 %',
    bits: 0.0051,
  },
];

export const questionAxes: QuestionAxis[] = [
  {
    id: 'genre',
    namespace: 'genre',
    example: 'Est-ce une œuvre de type Action ?',
    source: 'catalogue',
  },
  {
    id: 'tag',
    namespace: 'tag',
    example: 'Y a-t-il une notion de « ninja » ?',
    source: 'tags AniList',
  },
  { id: 'studio', namespace: 'studio', example: 'C’est signé MAPPA ?', source: 'catalogue' },
  {
    id: 'theme',
    namespace: 'theme',
    example: 'Le thème « Open world » est-il central ?',
    source: 'catalogue',
  },
  {
    id: 'origin',
    namespace: 'origin',
    example: 'Est-ce une création originale ?',
    source: 'source d’adaptation',
  },
  {
    id: 'format',
    namespace: 'format',
    example: 'Est-ce une série télévisée ?',
    source: 'format de la fiche',
  },
  {
    id: 'length',
    namespace: 'length',
    example: 'L’œuvre compte-t-elle plus de 26 épisodes ?',
    source: 'nombre d’épisodes',
  },
  {
    id: 'platform',
    namespace: 'platform',
    example: 'Est-ce sorti sur Nintendo ?',
    source: 'plateformes',
  },
  {
    id: 'era',
    namespace: 'era',
    example: 'Est-ce sorti avant 1990 ?',
    source: 'année de parution',
  },
  {
    id: 'fine',
    namespace: 'fine',
    example: 'Ton personnage porte une épée ?',
    source: 'attributs fins',
  },
];

/** Les décisions que le papier laissait ouvertes et qu'il a fallu trancher. */
export const openDecisions = [
  {
    id: 'variete',
    title: 'Le meilleur choix, répété, devient le pire',
    body: "Maximiser le gain d'information à chaque tour donne une politique déterministe : à catalogue constant, la première question serait identique dans toutes les parties. Le moteur tire donc au hasard parmi les attributs à moins de 10 % du meilleur score. C'est un ajout au papier, qui optimise l'information sans avoir à divertir.",
  },
  {
    id: 'reponses',
    title: 'Le joueur ne répond pas par oui ou par non',
    body: "L'interface propose cinq réponses — oui, non, probablement, probablement pas, je ne sais pas. La mise à jour des probabilités les distingue toutes ; le calcul du gain, lui, raisonne sur une question binaire. Un « je ne sais pas » laisse le posterior intact, donc ne rapporte rien : c'est exactement ce que la forme fermée prédit.",
  },
  {
    id: 'arret',
    title: 'Quand cesser de poser des questions',
    body: "Le papier choisit la prochaine question ; il ne dit pas quand s'arrêter. Le moteur propose un titre dès qu'un candidat dépasse 60 % de confiance, après cinq questions au minimum, et dispose de 25 questions et de trois propositions par partie. Refuser une proposition élimine ce titre et relance le questionnement.",
  },
];

/**
 * Ce que le moteur livré atteint, par difficulté.
 *
 * `minimum` est le plancher théorique : log2(nombre de candidates), soit le
 * nombre de questions parfaites qu'il faudrait au mieux, avec des réponses
 * sûres. `asked` est ce que le moteur pose réellement contre un joueur qui ne
 * se trompe jamais. L'écart entre les deux est la seule mesure de qualité qui
 * ne dépende d'aucune autre implémentation.
 */
export interface DeliveredResult {
  id: string;
  difficulty: string;
  candidates: number;
  minimum: number;
  asked: number;
  overhead: string;
  noisyWinRate: string;
}

export const deliveredResults: DeliveredResult[] = [
  {
    id: 'facile',
    difficulty: 'Facile',
    candidates: 150,
    minimum: 7.23,
    asked: 8.42,
    overhead: '+16,5 %',
    noisyWinRate: '97,0 %',
  },
  {
    id: 'normal',
    difficulty: 'Normal',
    candidates: 500,
    minimum: 8.97,
    asked: 10.44,
    overhead: '+16,4 %',
    noisyWinRate: '94,7 %',
  },
  {
    id: 'difficile',
    difficulty: 'Difficile',
    candidates: 1200,
    minimum: 10.23,
    asked: 11.75,
    overhead: '+14,9 %',
    noisyWinRate: '92,3 %',
  },
  {
    id: 'impossible',
    difficulty: 'Impossible',
    candidates: 2000,
    minimum: 10.97,
    asked: 12.72,
    overhead: '+16,0 %',
    noisyWinRate: '87,3 %',
  },
];

/** Coût d'une sélection, mesuré sur le catalogue servi. */
export const SELECTION_COST = {
  normalAttributes: 512,
  normalMs: 8.5,
  impossibleAttributes: 696,
  impossibleMs: 14.9,
  modelCalls: 0,
};
