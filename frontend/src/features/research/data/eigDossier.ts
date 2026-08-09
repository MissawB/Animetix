/**
 * Dossier EIG — les chiffres, séparés de leur mise en page.
 *
 * Tout ce qui est ici sort de `docs/analysis/2026-08-09-akinetix-eig-prod-benchmark.md`
 * et du JSON qui l'accompagne (46 lignes, n = 300 parties par ligne). Aucun
 * chiffre n'est arrondi vers le haut, et les trois affirmations réfutées sont
 * celles que ce projet a lui-même publiées : elles restent sur la page.
 */

/** Statut d'une affirmation. Jamais rendu par la couleur seule. */
export type ClaimVerdict = 'refuted' | 'confirmed';

export interface DossierClaim {
  id: string;
  /** Date de l'affirmation, pas de sa réfutation. */
  date: string;
  /** D'où elle sortait : un commit, un document. */
  origin: string;
  claim: string;
  verdict: ClaimVerdict;
  /** Ce qui l'a tranchée. Une phrase, avec son chiffre. */
  evidence: string;
}

/**
 * Les paires discordantes d'un test de McNemar : les parties qu'un seul des
 * deux bras gagne. Ce sont les SEULES qui portent de l'information — d'où
 * l'intérêt de les montrer telles quelles plutôt qu'en pourcentages.
 */
export interface DossierDiscordance {
  id: string;
  context: string;
  armA: string;
  armB: string;
  /** Parties gagnées par le seul bras A. */
  onlyA: number;
  /** Parties gagnées par le seul bras B. */
  onlyB: number;
  pValue: string;
  reading: string;
}

export interface DossierMethod {
  id: string;
  label: string;
  detail: string;
}

export interface DossierLimit {
  id: string;
  text: string;
}

export const DOSSIER_GAMES_PER_CELL = 300;
export const DOSSIER_ROWS = 46;
export const DOSSIER_CONTROL_COMPARISONS = 24;

export const dossierClaims: DossierClaim[] = [
  {
    id: 'aout-06',
    date: '6 août 2026',
    origin: 'commit 6d125775',
    claim:
      'La sélection EIG fait passer la réussite de 67,5 % à 69,0 %, et les tours de 18,5 à 18,1.',
    verdict: 'refuted',
    evidence:
      "n = 200, aucun test conduit. L'erreur type d'une proportion voisine de 0,68 vaut 3,3 points, pour un écart annoncé de 1,5. Le catalogue était synthétique, ses attributs tirés indépendamment — aveugle par construction à la corrélation réelle.",
  },
  {
    id: 'aout-09',
    date: '9 août 2026',
    origin: 'première version du rapport',
    claim: "Le gain d'information bat le critère d'équilibre qu'il remplace.",
    verdict: 'refuted',
    evidence:
      "Un troisième bras — le même critère, sans la troncature aux 200 premiers attributs — égale l'EIG sur 24 comparaisons. Aucune n'est significative, 13 p-valeurs valent exactement 1. Le gain venait de la troncature levée.",
  },
  {
    id: 'aout-10',
    date: '10 août 2026',
    origin: 'balayage du seuil',
    claim: 'Abaisser le seuil de décision à 0,5 gagne 1,6 à 2,7 points de réussite.',
    verdict: 'refuted',
    evidence:
      "Mesuré sur une seule graine. Sur trois, l'écart change de signe — 93,7 % contre 94,3 % à la graine 43 — et aucune p-valeur n'atteint le seuil. Seule la vitesse réplique.",
  },
  {
    id: 'troncature',
    date: '10 août 2026',
    origin: 'bras témoin, 4 catalogues',
    claim: "Le gain vient de la troncature levée, pas du critère d'information.",
    verdict: 'confirmed',
    evidence:
      "Sur Movie, dont l'ancienne heuristique ne voyait que 7,5 % des 2672 attributs : 75,0 % → 100 % de réussite et 7,68 tours gagnés (p = 5,3·10⁻²³). Sur le même catalogue, le critère seul vaut +0,01 tour.",
  },
  {
    id: 'poursuite',
    date: '10 août 2026',
    origin: 'bras eig+resume',
    claim: "Une proposition fausse finissait la partie alors qu'il restait vingt tours.",
    verdict: 'confirmed',
    evidence:
      "Refuser un titre l'élimine désormais du posterior et relance le questionnement : 87,0 % → 93,7 % à Normal (p = 1,9·10⁻⁶), sans perdre une seule partie que l'ancien comportement gagnait.",
  },
  {
    id: 'plafond',
    date: '10 août 2026',
    origin: 'plafond exact du catalogue',
    claim: "Sur Game, le moteur n'était pas limité par sa politique mais par ses données.",
    verdict: 'confirmed',
    evidence:
      'Deux œuvres aux attributs identiques sont indistinguables : 238 signatures pour 500 jeux bornent la réussite à 47,6 %. Le banc y mesurait 47,0 % contre un oracle parfait.',
  },
];

export const dossierDiscordances: DossierDiscordance[] = [
  {
    id: 'legacy-eig-impossible',
    context: 'Anime · Impossible · oracle bruité',
    armA: 'heuristique tronquée',
    armB: 'pool entier',
    onlyA: 32,
    onlyB: 86,
    pValue: '6,9·10⁻⁷',
    reading:
      "Le cas ordinaire : la discordance tombe des deux côtés. Le nouveau bras perd 32 parties que l'ancien gagnait, et en gagne 86. C'est ce déséquilibre-là que McNemar pèse — et c'est ce qui rend remarquables les trois comparaisons suivantes, où la gauche reste vide.",
  },
  {
    id: 'legacy-eig',
    context: 'Movie · oracle véridique',
    armA: 'heuristique tronquée',
    armB: 'pool entier',
    onlyA: 0,
    onlyB: 75,
    pValue: '5,3·10⁻²³',
    reading:
      "75 parties basculent d'un seul côté et aucune de l'autre. C'est la troncature, et elle coûte cher.",
  },
  {
    id: 'full-eig',
    context: 'Movie · oracle véridique',
    armA: 'équilibre du partage',
    armB: "gain d'information",
    onlyA: 0,
    onlyB: 0,
    pValue: '1',
    reading:
      'Aucune paire discordante : à pool égal, les deux critères gagnent et perdent exactement les mêmes parties. Ce vide est le résultat.',
  },
  {
    id: 'resume',
    context: 'Anime · Normal · oracle bruité',
    armA: 'la devinette finit la partie',
    armB: 'la partie continue',
    onlyA: 0,
    onlyB: 20,
    pValue: '1,9·10⁻⁶',
    reading:
      '20 parties gagnées en plus, aucune perdue. Le mode « nom faux » disparaît entièrement.',
  },
];

export const dossierMethods: DossierMethod[] = [
  {
    id: 'substrat',
    label: 'Substrat',
    detail:
      "Le catalogue que le endpoint sert vraiment, par le chemin SQL de production. Le JSON de repli n'est pas équivalent — `micro_tags` y est plein, il est vide en base — donc chaque ligne enregistre sa provenance, et six lignes retombées sur le repli sont signalées comme telles.",
  },
  {
    id: 'appariement',
    label: 'Appariement',
    detail:
      "Chaque partie est jouée par tous les bras, sur la même cible et la même graine d'oracle, dans une seule boucle. L'appariement est une propriété du code, pas une coïncidence de consommation du générateur aléatoire.",
  },
  {
    id: 'tests',
    label: 'Tests',
    detail:
      'McNemar exact sur les réussites appariées — exact et non approché, les discordances se comptant en dizaines. Wilcoxon signé sur les tours, dont la distribution est tronquée à 25 donc ni normale ni symétrique. Intervalle de confiance à 95 % sur la différence appariée.',
  },
  {
    id: 'oracles',
    label: 'Oracles',
    detail:
      "Un joueur véridique, qui répond selon le catalogue sans aucun paramètre inventé. Un joueur bruité, qui applique exactement le modèle d'erreur que le moteur suppose — le moteur y corrige sa propre copie, c'est une borne haute. Et une grille d'ignorance déclarée d'avance, plutôt qu'un taux deviné.",
  },
  {
    id: 'replication',
    label: 'Réplication',
    detail:
      '3 graines, 4 catalogues, 4 difficultés, 300 parties par cellule. Toute conclusion qui change de signe d’une graine à l’autre est rapportée comme telle — c’est ce qui a réfuté la troisième affirmation.',
  },
];

export const dossierLimits: DossierLimit[] = [
  {
    id: 'parties-reelles',
    text: "Aucun chiffre ne vient de parties réelles. La base en compte deux, toutes deux antérieures au changement. Rien n'a été calibré dessus.",
  },
  {
    id: 'couverture',
    text: "Le bruit de couverture du catalogue n'est reproduit par aucun régime : quand un joueur répond oui à un tag qu'AniList n'a pas saisi, le moteur pénalise la bonne cible. Ce bruit est asymétrique, les régimes testés ne le sont pas.",
  },
  {
    id: 'ignorance',
    text: "Les taux d'ignorance sont une grille déclarée, pas une mesure. L'ignorance réelle dépend de l'espace de noms — on connaît le genre de son œuvre, rarement son studio.",
  },
  {
    id: 'puissance',
    text: "Absence de preuve n'est pas preuve d'absence : un écart de l'ordre de 0,2 tour entre les deux critères resterait sous le seuil de détection à 300 parties.",
  },
];

/** Un critère de sélection de question, avec sa formule et ce qu'il vise. */
export interface DossierCriterion {
  id: string;
  name: string;
  formula: string;
  detail: string;
  /** Nombre d'attributs que ce bras examine réellement. */
  scope: string;
}

/** Un terme de l'appareil statistique, défini là où le lecteur en a besoin. */
export interface DossierTerm {
  id: string;
  term: string;
  definition: string;
}

/** Une ligne du tableau principal : un catalogue, ses trois bras. */
export interface DossierResultRow {
  id: string;
  catalogue: string;
  attributes: number;
  /** Part du pool que l'ancienne heuristique examinait, plafonnée à 200. */
  seenByLegacy: string;
  legacy: string;
  full: string;
  eig: string;
  legacyVsEig: string;
  fullVsEig: string;
  /** Vrai là où l'écart est significatif : la ligne à lire en premier. */
  decisive?: boolean;
}

/** Le plafond exact d'un catalogue, calculé sur ses signatures d'attributs. */
export interface DossierCeilingRow {
  id: string;
  catalogue: string;
  items: number;
  attributes: number;
  signatures: number;
  ceiling: string;
  /** Ce que le moteur atteint réellement, quand la comparaison est parlante. */
  measured?: string;
}

export const dossierCriteria: DossierCriterion[] = [
  {
    id: 'balance',
    name: 'Équilibre du partage',
    formula: '1 − |p(oui) − 0,5| × 2',
    detail:
      'Vaut 1 quand la question coupe les candidats restants en deux moitiés égales, 0 quand tout le monde répond pareil. Une heuristique raisonnable, mais sans justification : elle ignore à quel point le posterior est déjà concentré.',
    scope: '200 premiers attributs de la liste',
  },
  {
    id: 'eig',
    name: "Gain d'information attendu",
    formula: 'H(avant) − E[H(après)]',
    detail:
      "La réduction d'entropie que la question doit rapporter en moyenne, sous le même modèle de bruit que le moteur utilise déjà pour mettre à jour ses probabilités. L'espace des œuvres étant fini, l'espérance se calcule en forme fermée — sans LLM, en temps constant par attribut.",
    scope: 'tout le pool',
  },
];

export const dossierTerms: DossierTerm[] = [
  {
    id: 'bras',
    term: 'bras',
    definition:
      "Une variante du moteur qu'on met en concurrence. Les trois bras de ce dossier ne diffèrent que par la façon de choisir la question suivante ; tout le reste — catalogue, probabilités, conditions d'arrêt — est identique.",
  },
  {
    id: 'oracle',
    term: 'oracle',
    definition:
      "Le joueur simulé qui répond aux questions. Véridique, il répond d'après le catalogue. Bruité, il se trompe une fois sur dix — exactement le taux que le moteur suppose, ce qui en fait un adversaire trop commode : les chiffres sous oracle bruité sont une borne haute.",
  },
  {
    id: 'paire',
    term: 'paire discordante',
    definition:
      "Une partie qu'un seul des deux bras comparés gagne. Comme les deux jouent la même partie, avec la même cible, seules ces paires-là distinguent les bras — les parties gagnées ou perdues des deux côtés n'apprennent rien.",
  },
  {
    id: 'p',
    term: 'p',
    definition:
      "La probabilité d'observer un déséquilibre au moins aussi marqué si les deux bras se valaient. Petit, l'écart est difficile à mettre sur le compte du hasard. Proche de 1, rien ne distingue les deux — ce qui est ici un résultat, pas un échec.",
  },
];

export const dossierResults: DossierResultRow[] = [
  {
    id: 'game',
    catalogue: 'Game',
    attributes: 37,
    seenByLegacy: '100 %',
    legacy: '47,0 % · 23,2 q',
    full: '47,0 % · 23,2 q',
    eig: '47,0 % · 23,2 q',
    legacyVsEig: 'p = 1',
    fullVsEig: 'p = 1',
  },
  {
    id: 'manga',
    catalogue: 'Manga',
    attributes: 328,
    seenByLegacy: '61 %',
    legacy: '99,7 % · 11,3 q',
    full: '100 % · 10,9 q',
    eig: '100 % · 11,0 q',
    legacyVsEig: 'p = 1',
    fullVsEig: 'p = 1',
  },
  {
    id: 'anime',
    catalogue: 'Anime',
    attributes: 504,
    seenByLegacy: '40 %',
    legacy: '99,0 % · 11,6 q',
    full: '100 % · 10,8 q',
    eig: '100 % · 10,9 q',
    legacyVsEig: 'p = 0,25',
    fullVsEig: 'p = 1',
  },
  {
    id: 'movie',
    catalogue: 'Movie',
    attributes: 2672,
    seenByLegacy: '7,5 %',
    legacy: '75,0 % · 19,1 q',
    full: '100 % · 11,4 q',
    eig: '100 % · 11,4 q',
    legacyVsEig: 'p = 5,3·10⁻²³',
    fullVsEig: 'p = 1',
    decisive: true,
  },
];

export const dossierCeilings: DossierCeilingRow[] = [
  {
    id: 'c-anime',
    catalogue: 'Anime',
    items: 2000,
    attributes: 688,
    signatures: 2000,
    ceiling: '100 %',
  },
  {
    id: 'c-movie',
    catalogue: 'Movie',
    items: 1511,
    attributes: 6436,
    signatures: 1510,
    ceiling: '99,9 %',
  },
  {
    id: 'c-manga',
    catalogue: 'Manga',
    items: 1999,
    attributes: 395,
    signatures: 1962,
    ceiling: '98,1 %',
  },
  {
    id: 'c-game',
    catalogue: 'Game',
    items: 500,
    attributes: 37,
    signatures: 238,
    ceiling: '47,6 %',
    measured: '47,0 %',
  },
];
