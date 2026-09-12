import type { TFunction } from 'i18next';
import type { Tower } from './TokyoSkyline';

/** Une tour par jeu : sa silhouette, sa place, et sa fiche — chaque ligne vient du code (cf. ArchetypeGuidePage). */
export const buildTowers = (t: TFunction): Tower[] => {
  const terms = {
    you: t('guide.games.terms.you', 'Vous'),
    machine: t('guide.games.terms.machine', 'La machine'),
    runs: t('guide.games.terms.runs', 'Tourne sur'),
    costs: t('guide.games.terms.costs', 'Coûte'),
  };
  const catalog = t('guide.games.common.catalog', 'le catalogue, sans IA');
  const free = t('guide.games.common.free', 'rien');
  const freeNoAccount = t('guide.games.common.free_no_account', 'rien, sans compte');
  const berrix = t('guide.games.common.berrix', 'un compte et des Berrix');
  const gpu = t('guide.games.common.gpu', 'le modèle du site, sur son GPU');

  const towers: Tower[] = [
    {
      key: 'expert',
      landmark: 'bridge',
      x: 20,
      w: 300,
      h: 150,
      stamp: '橋',
      name: 'Akinetix Expert',
      to: '/akinetix-expert/',
      lede: t(
        'guide.games.expert.lede',
        'Le même moteur qu’Akinetix. Un agent entraîné par renforcement existe dans le code pour ce mode, mais il n’est relié à rien : aujourd’hui, c’est le moteur classique qui joue.',
      ),
      rows: [
        { term: terms.you, detail: t('guide.games.expert.you', 'répondez, comme dans Akinetix') },
        {
          term: terms.machine,
          detail: t('guide.games.expert.machine', 'le moteur classique, par gain d’information'),
        },
        { term: terms.runs, detail: t('guide.games.expert.runs', 'le processeur du serveur') },
        { term: terms.costs, detail: free },
      ],
    },
    {
      key: 'akinetix',
      landmark: 'skytree',
      x: 130,
      w: 70,
      h: 380,
      stamp: '問',
      name: 'Akinetix',
      to: '/akinetix/',
      lede: t(
        'guide.games.akinetix.lede',
        'Vous pensez à une œuvre ou à un personnage ; la machine pose une question à la fois et finit par le nommer. Pas de modèle de langage : à chaque tour, elle choisit parmi les attributs du catalogue la question qui réduit le plus l’incertitude sur les candidats restants — le gain d’information.',
      ),
      rows: [
        {
          term: terms.you,
          detail: t('guide.games.akinetix.you', 'répondez oui, non ou je ne sais pas'),
        },
        {
          term: terms.machine,
          detail: t(
            'guide.games.akinetix.machine',
            'élimine des candidats et choisit la question qui tranche le mieux',
          ),
        },
        {
          term: terms.runs,
          detail: t(
            'guide.games.akinetix.runs',
            'le processeur du serveur, sans modèle de langage',
          ),
        },
        { term: terms.costs, detail: freeNoAccount },
      ],
    },
    {
      key: 'daily',
      landmark: 'docomo',
      x: 225,
      w: 70,
      h: 250,
      stamp: '日',
      name: t('guide.games.daily.name', 'Défi du jour'),
      to: '/daily-challenge/',
      lede: t(
        'guide.games.daily.lede',
        'Un secret commun à tous les joueurs du jour. À chaque proposition, le jeu vous dit si vous chauffez : année, studio, genres, première lettre…',
      ),
      rows: [
        {
          term: terms.you,
          detail: t('guide.games.daily.you', 'proposez des titres, lisez les indices'),
        },
        {
          term: terms.machine,
          detail: t('guide.games.daily.machine', 'classe le catalogue par proximité au secret'),
        },
        { term: terms.runs, detail: catalog },
        { term: terms.costs, detail: freeNoAccount },
      ],
    },
    {
      key: 'paradox',
      landmark: 'tokyoTower',
      x: 320,
      w: 120,
      h: 330,
      stamp: '証',
      name: t('guide.games.paradox.name', 'Le Paradoxe'),
      to: '/paradox/',
      lede: t(
        'guide.games.paradox.lede',
        'Trois œuvres, un intrus. Le modèle extrait des propriétés vrai / faux pour chacune ; une étape de logique cherche celle qui diffère des deux autres ; le modèle rédige l’explication. Quand Z3 est installé il fait la preuve ; sinon une comparaison simple, qui suffit pour trois œuvres.',
      ),
      rows: [
        {
          term: terms.you,
          detail: t('guide.games.paradox.you', 'désignez l’intrus, puis lisez la preuve'),
        },
        {
          term: terms.machine,
          detail: t(
            'guide.games.paradox.machine',
            'extrait des faits, isole la différence, l’explique',
          ),
        },
        {
          term: terms.runs,
          detail: t('guide.games.paradox.runs', 'le modèle du site sur son GPU, plus la logique'),
        },
        { term: terms.costs, detail: berrix },
      ],
    },
    {
      key: 'duel',
      landmark: 'twin',
      x: 465,
      w: 130,
      h: 260,
      stamp: '対',
      name: 'Duel Arena',
      to: '/game/duel/lobby/',
      lede: t(
        'guide.games.duel.lede',
        'Deux joueurs, un titre secret, un code de salle à partager. Le premier qui le trouve gagne.',
      ),
      rows: [
        {
          term: terms.you,
          detail: t('guide.games.duel.you', 'invitez, puis devinez plus vite que l’autre'),
        },
        {
          term: terms.machine,
          detail: t('guide.games.duel.machine', 'tient la salle et le secret'),
        },
        { term: terms.runs, detail: catalog },
        { term: terms.costs, detail: t('guide.games.duel.costs', 'rien, avec un compte') },
      ],
    },
    {
      key: 'versus',
      landmark: 'mori',
      x: 615,
      w: 110,
      h: 230,
      stamp: '闘',
      name: 'Versus Battle',
      to: '/game/vsbattle/',
      lede: t(
        'guide.games.versus.lede',
        'Deux personnages face à face ; le modèle raconte l’affrontement et désigne un vainqueur. Les combats publics se lisent et s’aiment dans l’arène.',
      ),
      rows: [
        { term: terms.you, detail: t('guide.games.versus.you', 'choisissez deux personnages') },
        { term: terms.machine, detail: t('guide.games.versus.machine', 'raconte le combat') },
        { term: terms.runs, detail: gpu },
        { term: terms.costs, detail: berrix },
      ],
    },
    {
      key: 'forge',
      landmark: 'cocoon',
      x: 745,
      w: 90,
      h: 290,
      stamp: '鍛',
      name: t('guide.games.forge.name', 'La Forge'),
      to: '/forge/',
      lede: t(
        'guide.games.forge.lede',
        'Deux univers, un visual novel. Le modèle écrit le scénario, FLUX.1-schnell dessine les images, XTTS-v2 prête les voix. Les fusions publiées vont dans le Théâtre, visible par tout le monde.',
      ),
      rows: [
        {
          term: terms.you,
          detail: t('guide.games.forge.you', 'choisissez deux œuvres, puis publiez ou non'),
        },
        {
          term: terms.machine,
          detail: t('guide.games.forge.machine', 'écrit, dessine, fait parler'),
        },
        {
          term: terms.runs,
          detail: t('guide.games.forge.runs', 'le GPU du site : langage, image et voix'),
        },
        { term: terms.costs, detail: berrix },
      ],
    },
    {
      key: 'vision',
      landmark: 'scramble',
      x: 855,
      w: 80,
      h: 270,
      stamp: '視',
      name: 'Vision Quest',
      to: '/vision/',
      lede: t(
        'guide.games.vision.lede',
        'Une image du catalogue, un titre à trouver. Un modèle image-texte (CLIP) mesure à quel point votre proposition colle à l’image et vous rend un score : plus il monte, plus vous approchez.',
      ),
      rows: [
        { term: terms.you, detail: t('guide.games.vision.you', 'proposez des titres') },
        {
          term: terms.machine,
          detail: t('guide.games.vision.machine', 'compare votre texte à l’image'),
        },
        { term: terms.runs, detail: t('guide.games.vision.runs', 'CLIP, sur le GPU du site') },
        { term: terms.costs, detail: t('guide.games.vision.costs', 'des Berrix par analyse') },
      ],
    },
    {
      key: 'blindtest',
      landmark: 'sunshine',
      x: 955,
      w: 70,
      h: 300,
      stamp: '音',
      name: 'Anime Blindtest',
      to: '/blindtest/',
      lede: t(
        'guide.games.blindtest.lede',
        'Un extrait, quelques essais — six en facile, un seul en impossible — et la pochette révélée à la fin.',
      ),
      rows: [
        { term: terms.you, detail: t('guide.games.blindtest.you', 'reconnaissez l’extrait') },
        {
          term: terms.machine,
          detail: t('guide.games.blindtest.machine', 'compte les essais, révèle la réponse'),
        },
        { term: terms.runs, detail: catalog },
        { term: terms.costs, detail: freeNoAccount },
      ],
    },
    {
      key: 'codemanga',
      landmark: 'station',
      x: 1045,
      w: 150,
      h: 120,
      stamp: '駅',
      name: 'Code Manga',
      to: '/codemanga/',
      lede: t(
        'guide.games.codemanga.lede',
        'Codenames avec des œuvres et des personnages : neuf cartes contre huit, un maître-mot par équipe. La difficulté règle jusqu’où le jeu va chercher dans le catalogue.',
      ),
      rows: [
        {
          term: terms.you,
          detail: t('guide.games.codemanga.you', 'donnez ou devinez des indices'),
        },
        {
          term: terms.machine,
          detail: t('guide.games.codemanga.machine', 'tire les cartes et arbitre'),
        },
        {
          term: terms.runs,
          detail: t('guide.games.codemanga.runs', 'le catalogue, en temps réel'),
        },
        { term: terms.costs, detail: freeNoAccount },
      ],
    },
    {
      key: 'undercover',
      landmark: 'nakagin',
      x: 1215,
      w: 80,
      h: 200,
      stamp: '偽',
      name: 'Undercover',
      to: '/undercover/',
      lede: t(
        'guide.games.undercover.lede',
        'Un jeu de bluff en salle : chacun reçoit un mot, l’imposteur en reçoit un autre. On décrit, on écoute, on vote.',
      ),
      rows: [
        { term: terms.you, detail: t('guide.games.undercover.you', 'décrivez, écoutez, votez') },
        {
          term: terms.machine,
          detail: t('guide.games.undercover.machine', 'distribue les mots et tient la salle'),
        },
        {
          term: terms.runs,
          detail: t('guide.games.undercover.runs', 'le catalogue, en temps réel'),
        },
        { term: terms.costs, detail: freeNoAccount },
      ],
    },
    {
      key: 'emoji',
      landmark: 'bigSight',
      x: 1300,
      w: 90,
      h: 150,
      stamp: '絵',
      name: 'Emoji Master',
      to: '/emoji/',
      lede: t(
        'guide.games.emoji.lede',
        'Les emojis d’un titre sont calculés à l’avance, hors ligne, à partir de ses mots importants, puis révélés un par un.',
      ),
      rows: [
        { term: terms.you, detail: t('guide.games.emoji.you', 'devinez l’œuvre') },
        {
          term: terms.machine,
          detail: t('guide.games.emoji.machine', 'révèle un emoji à la fois'),
        },
        {
          term: terms.runs,
          detail: t('guide.games.emoji.runs', 'le catalogue ; rien n’est généré pendant la partie'),
        },
        { term: terms.costs, detail: freeNoAccount },
      ],
    },
  ];

  return towers;
};
