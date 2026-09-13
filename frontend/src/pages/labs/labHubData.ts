/**
 * Le catalogue des labs, source unique de la page « Les labs » (`/lab/`) et de
 * la recette SEO qui la décrit au robot (`seo/content.py`, mêmes clés).
 *
 * Chaque entrée porte un nom, un sceau (un ou deux kanji) et une phrase en
 * français courant reprise du lede de sa propre page — ce que le lab fait
 * réellement, pas ce qu'il promet. La page relit ces textes par
 * `t('lab_hub.labs.<id>.title|desc', <repli>)`.
 *
 * Il n'y a plus ni badge anglais (« Theoretical AI »), ni état inventé
 * (« Operational », « Neo4j Sync ») : l'état vient de l'API de disponibilité
 * (`/api/v1/labs/availability/`) pour les labs qui exigent un moteur, et de
 * `soon` pour ceux dont la matière n'existe pas encore (index vidéo vide).
 */

/** Rayon de la création : ce que le lab produit ou transforme. */
export type Shelf = 'image' | 'sound';

export interface LabEntry {
  id: string;
  title: string;
  desc: string;
  /** Sceau du lab : un ou deux kanji, rendus en tampon sur la page du lab. */
  glyph: string;
  url: string;
  /** Renseigné sur `creativeLabs` : range l'entrée dans un rayon. */
  shelf?: Shelf;
  /** Un second lien, en mots, sous la ligne (le catalogue du multivers). */
  catalogUrl?: string;
  /** La page dit « bientôt » : sa matière n'existe pas encore. */
  soon?: boolean;
}

/** Recherche : des moteurs à regarder fonctionner. */
export const labs: LabEntry[] = [
  {
    id: 'quantum',
    title: 'Quantum Cognition',
    desc: 'Choisissez un thème : le moteur estime, en pourcentage, vos chances de l’aimer, et tranche oui ou non.',
    glyph: '量子',
    url: '/lab/quantum/',
  },
  {
    id: 'swarm',
    title: 'Swarm Intelligence',
    desc: 'Proposez un fait de lore : plusieurs spécialistes le jugent, et un routeur décide qui fait autorité.',
    glyph: '群',
    url: '/lab/swarm/',
  },
  {
    id: 'plasticity',
    title: 'Synaptic Plasticity',
    desc: 'Une matrice de poids relie les concepts de votre profil ; activez des impulsions et regardez les liens se renforcer.',
    glyph: '塑',
    url: '/lab/synaptic/',
  },
  {
    id: 'multiverse',
    title: 'Le multivers',
    desc: 'Un genre, un nom : le modèle écrit un univers d’anime inédit et le conserve. Le catalogue garde tout.',
    glyph: '多元',
    url: '/lab/multiverse/',
    catalogUrl: '/multiverse/catalog/',
  },
  {
    id: 'compiler',
    title: 'JIT Optimizer',
    desc: 'Trois calculs de similarité compilés à la volée en code machine, puis chronométrés contre Python.',
    glyph: '速',
    url: '/lab/compiler/',
  },
  {
    id: 'liquid',
    title: 'Liquid Neural Networks',
    desc: 'Un réseau à temps continu résout ses états par équation différentielle ; réglez le pas et regardez les activations onduler.',
    glyph: '液',
    url: '/lab/liquid-neural-networks/',
  },
  {
    id: 'diagnostics',
    title: 'Neural Diagnostics',
    desc: 'L’hésitation du modèle, token par token : l’entropie et la trajectoire de ses prédictions pendant l’inférence.',
    glyph: '診',
    url: '/lab/diagnostics/',
  },
  {
    id: 'tot',
    title: 'Tree of Thoughts',
    desc: 'Le raisonnement du modèle en arbre : chaque branche est une piste, explorée ou abandonnée, visible en direct.',
    glyph: '樹',
    url: '/lab/tree-of-thoughts/',
  },
  {
    id: 'cove',
    title: 'CoVe Oracle',
    desc: 'Posez une question de lore : l’oracle rédige, se contre-interroge fait par fait, puis réécrit une réponse corrigée.',
    glyph: '検',
    url: '/lab/cove-oracle/',
  },
];

/** Création : des moteurs qui produisent une image ou un son à partir des vôtres. */
export const creativeLabs: LabEntry[] = [
  {
    id: 'manga',
    title: 'Manga Lab',
    desc: 'Importez une page : le lab nettoie les bulles ou traduit le texte dans les cases, sans toucher au dessin.',
    glyph: '漫',
    url: '/lab/manga/',
    shelf: 'image',
  },
  {
    id: 'video',
    title: 'Video Lab',
    desc: 'Chargez une séquence : elle est redessinée dans l’esthétique d’un grand studio, image par image.',
    glyph: '映',
    url: '/lab/video/',
    shelf: 'image',
  },
  {
    id: 'spatial',
    title: 'Spatial Lab',
    desc: 'Chargez une image : le lab en tire une carte de profondeur, puis un objet 3D à manipuler dans le navigateur.',
    glyph: '空',
    url: '/lab/spatial/',
    shelf: 'image',
  },
  {
    id: 'cinematic',
    title: 'Cinematic Reconstruction',
    desc: 'Une vidéo 2D échantillonnée, puis reconstruite en nuages de points 3D, image par image.',
    glyph: '幕',
    url: '/lab/cinematic/',
    shelf: 'image',
  },
  {
    id: 'visual-nexus',
    title: 'Visual Nexus',
    desc: 'Décrivez une scène avec vos mots pour retrouver le moment exact dans les vidéos indexées.',
    glyph: '目',
    url: '/lab/visual-nexus/',
    shelf: 'image',
    soon: true,
  },
  {
    id: 'video-rag',
    title: 'Video RAG',
    desc: 'Décrivez un moment avec vos mots pour le retrouver dans les vidéos indexées, par similarité.',
    glyph: '索',
    url: '/lab/video-rag/',
    shelf: 'image',
    soon: true,
  },
  {
    id: 'manga-voice',
    title: 'Manga Voice',
    desc: 'Choisissez un doubleur ou chargez un extrait, écrivez la réplique : la voix la prononce.',
    glyph: '吹',
    url: '/lab/manga-voice/',
    shelf: 'sound',
  },
  {
    id: 'audio',
    title: 'Audio Lab',
    desc: 'Clonez une voix à partir d’un court échantillon et faites-lui dire votre texte.',
    glyph: '音',
    url: '/lab/audio/',
    shelf: 'sound',
  },
  {
    id: 'voice-lab',
    title: 'Voice Lab',
    desc: 'Une voix de référence, un texte : le moteur le prononce avec ce timbre, hauteur réglable.',
    glyph: '話',
    url: '/lab/voice/',
    shelf: 'sound',
  },
  {
    id: 'speech-to-speech',
    title: 'Speech-to-Speech',
    desc: 'Parlez au micro : l’IA répond en audio et en texte, avec le timbre d’un seiyuu si vous le choisissez.',
    glyph: '訳',
    url: '/lab/speech-to-speech/',
    shelf: 'sound',
  },
  {
    id: 'soundscape',
    title: 'Soundscape Lab',
    desc: 'Chargez un clip muet : le lab en déduit une ambiance sonore et la génère.',
    glyph: '響',
    url: '/lab/soundscape/',
    shelf: 'sound',
  },
  {
    id: 'seiyuu',
    title: 'Seiyuu Discovery',
    desc: 'Le catalogue des voix, un échantillon par profil ; ajoutez-en une depuis une vidéo YouTube.',
    glyph: '声優',
    url: '/lab/audio/seiyuu/',
    shelf: 'sound',
  },
];

/** Cognition : ce que le site comprend de vous et des œuvres. Trois de ces
 *  pages vivent hors de `/lab/` ; le lien mène au bon endroit. */
export const cognitionLabs: LabEntry[] = [
  {
    id: 'archetype',
    title: 'Votre aura',
    desc: 'Ce que le site retient de vous : un comptage de mots qui teinte les cartes, et la main dessus.',
    glyph: '気',
    url: '/social/nexus/',
  },
  {
    id: 'latent',
    title: 'Latent Space',
    desc: 'Chaque point est une œuvre ; deux points proches se ressemblent, selon le modèle. Tournez, zoomez, cliquez.',
    glyph: '潜',
    url: '/lab/latent-space/',
  },
  {
    id: 'graph-map',
    title: 'Lore World Map',
    desc: 'Les œuvres qui se ressemblent forment des territoires ; ouvrez-en un pour voir qui l’habite.',
    glyph: '図',
    url: '/graph/map/',
  },
  {
    id: 'simulator',
    title: 'Timeline Sim',
    desc: 'Décrivez une décision alternative : le simulateur projette la timeline correspondante et chiffre le regret.',
    glyph: '時',
    url: '/search/counterfactual/',
  },
  {
    id: 'debate',
    title: 'AI Debate Arena',
    desc: 'Une thèse, une antithèse, un juge : trois agents débattent d’une question sur une œuvre.',
    glyph: '論',
    url: '/social/debate-arena/',
  },
  {
    id: 'strategy',
    title: 'Strategy Lab',
    desc: 'Comme à Akinator : l’IA rejoue des milliers de parties contre elle-même pour trouver la meilleure question.',
    glyph: '策',
    url: '/lab/strategy/',
  },
];

export const allLabs: LabEntry[] = [...labs, ...creativeLabs, ...cognitionLabs];
